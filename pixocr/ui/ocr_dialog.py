# pixocr/ui/ocr_dialog.py
"""
OCR 工具窗口。

无边框圆角卡片 + 阴影，左侧为识别文本编辑区 / 操作按钮 / 状态栏，
右侧为可展开面板（翻译 / 原图查看 / 识别历史）。

交互：
- 框选完成后自动开始后台识别（oxocr 引擎，进程内常驻）；
- 标题栏 ✂ 按钮：关闭当前窗口并触发新一轮截图识别；
- 🕒 历史 / 🖼 原图 / 👤 翻译按钮切换展开右侧面板，再次点击收起；
  公式识别模型（语言清单含 latex）时另有 Σ 公式预览按钮；
- 识别成功后实时写入 <保存目录>/ocr_history/history.json。

"""
from __future__ import annotations

import ctypes
import sys

import shiboken6
from PySide6.QtCore import Qt, Signal, QTimer, QPoint
from PySide6.QtGui import QColor, QFont, QCursor, QPixmap
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QGraphicsDropShadowEffect, QStackedWidget,
)

from oxocr.types import OcrResult
from pixocr.core.ocr import OcrParams
from pixocr.utils.ocr_history import OcrHistoryStore, default_history_dir

# ── 子模块 ─────────────────────────────────────────
from pixocr.ui.ocr.base import (
    OcrWorker,
    FixedTextEdit,
    LEFT_CONTENT_W, RIGHT_CONTENT_W, OUTER_MARGIN, INNER_PADDING, SPACING,
)
from pixocr.ui.ocr.left_panel import LeftPanel
from pixocr.ui.ocr.translation_panel import TranslationPanel
from pixocr.ui.ocr.screenshot_panel import ScreenshotPanel
from pixocr.ui.ocr.latex_panel import LatexPanel
from pixocr.ui.app_icon import app_icon
from pixocr.ui.ocr.history_panel import HistoryPanel
from pixocr.ui.styles import style as _theme_style

# 向后兼容导出（测试文件使用）
from pixocr.ui.ocr.base import HistoryCard  # noqa: F401

# 关闭窗口时仍在运行的识别线程挂到这里，结束后自清理（避免阻塞关闭）
_DETACHED_WORKERS: set = set()

# 上次 OCR 窗口的放置位置 [x, y]（仅当前进程会话内有效，不持久化）
_LAST_WIN_POS: list | None = None


# ═══════════════════════════════════════════════════
# OCR 工具窗口（主入口）
# ═══════════════════════════════════════════════════
class OcrToolWindow(QWidget):
    IDX_TRANSLATE = 0
    IDX_SCREENSHOT = 1
    IDX_HISTORY = 2
    IDX_LATEX = 3

    screenshot_requested = Signal()   # 标题栏「截图识别」→ 主控制器启动新一轮框选

    def __init__(self, pixmap: QPixmap, config=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setWindowIcon(app_icon())
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(self.tr("OCR"))
        self.setFont(QFont("Microsoft YaHei", 9))
        self.setStyleSheet(_theme_style.get_component("ocr_dialog"))

        self._config = config
        self._image = pixmap.toImage()          # 设备像素原图，供识别与原图查看
        self._result: OcrResult | None = None
        self._worker: OcrWorker | None = None
        self._running = False
        self._pinned = True
        if config is not None:
            history_dir = config.ocr_history_dir
            max_entries = config.ocr_history_max_entries
        else:
            history_dir = default_history_dir()
            max_entries = 500
        self._history = OcrHistoryStore(history_dir, max_entries)

        self.is_expanded = False
        self._collapsed_w = LEFT_CONTENT_W + OUTER_MARGIN * 2 + INNER_PADDING * 2
        self._expanded_w = self._collapsed_w + RIGHT_CONTENT_W + SPACING

        self._build_ui()
        self.left_panel.update_preview_visibility()
        self.left_panel.update_model_label()

        self.left_panel.ocr_text.textChanged.connect(self._update_stats)
        self._update_stats()

        self.adjustSize()
        self._place_on_cursor_screen()

        # 默认置顶：刷新置顶按钮外观并应用原生置顶
        self.left_panel.pin_btn.setProperty("pinned", self._pinned)
        self.left_panel.pin_btn.setToolTip(self.tr("取消置顶") if self._pinned else self.tr("置顶"))
        style = self.left_panel.pin_btn.style()
        style.unpolish(self.left_panel.pin_btn)
        style.polish(self.left_panel.pin_btn)
        self._set_topmost(self._pinned)

        self.start_recognition()

    # ── 向后兼容属性（测试文件直接访问） ────────────
    @property
    def ocr_text(self):
        return self.left_panel.ocr_text

    @property
    def time_label(self):
        return self.left_panel.time_label

    @property
    def stats_label(self):
        return self.left_panel.stats_label

    @property
    def model_label(self):
        return self.left_panel.model_label

    @property
    def retry_btn(self):
        return self.left_panel.retry_btn

    @property
    def hist_btn(self):
        return self.left_panel.hist_btn

    @property
    def img_btn(self):
        return self.left_panel.img_btn

    @property
    def tr_btn(self):
        return self.left_panel.tr_btn

    @property
    def preview_btn(self):
        return self.left_panel.preview_btn

    @property
    def pin_btn(self):
        return self.left_panel.pin_btn

    @property
    def _hist_list(self):
        return self.history_panel._hist_list

    # ── 界面构建 ──────────────────────────────
    def _build_ui(self):
        container = QFrame(self)
        container.setObjectName("mainCard")
        sh = QGraphicsDropShadowEffect(self)
        sh.setBlurRadius(16)
        sh.setOffset(0, 0)
        sh.setColor(QColor(0, 0, 0, 60))
        container.setGraphicsEffect(sh)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(OUTER_MARGIN, OUTER_MARGIN,
                                 OUTER_MARGIN, OUTER_MARGIN)
        outer.addWidget(container)

        main_lay = QHBoxLayout(container)
        main_lay.setContentsMargins(INNER_PADDING, 8, INNER_PADDING,
                                    INNER_PADDING)
        main_lay.setSpacing(SPACING)

        # ── 左侧面板 ──
        self.left_panel = LeftPanel(config=self._config)
        self.left_panel.pin_clicked.connect(self._toggle_pin)
        self.left_panel.scissors_clicked.connect(self._on_scissors)
        self.left_panel.copy_clicked.connect(self._copy_text)
        self.left_panel.retry_clicked.connect(self._on_retry)
        self.left_panel.model_selected.connect(self._on_model_selected)
        self.left_panel.preview_clicked.connect(self.show_latex_preview)
        self.left_panel.history_clicked.connect(self.show_history)
        self.left_panel.image_clicked.connect(self.show_screenshot)
        self.left_panel.translate_clicked.connect(self.show_translation)
        self.left_panel.layout_mode_changed.connect(self._on_layout_mode_changed)
        main_lay.addWidget(self.left_panel)

        # ── 右侧面板 ──
        self.right_panel = QWidget()
        right_lay = QVBoxLayout(self.right_panel)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)
        self.right_panel.setFixedWidth(RIGHT_CONTENT_W)
        self.right_panel.hide()

        self.stack = QStackedWidget()
        self.translation_panel = TranslationPanel(config=self._config)
        self.stack.addWidget(self.translation_panel)  # IDX_TRANSLATE
        self.shot_panel = ScreenshotPanel(self._image)
        self.stack.addWidget(self.shot_panel)        # IDX_SCREENSHOT
        self.history_panel = HistoryPanel()
        self.history_panel.card_clicked.connect(self._on_history_card_clicked)
        self.history_panel.card_delete_requested.connect(
            self._on_history_card_delete)
        self.stack.addWidget(self.history_panel)     # IDX_HISTORY
        self.latex_panel = LatexPanel()
        self.stack.addWidget(self.latex_panel)       # IDX_LATEX

        right_lay.addWidget(self.stack)
        main_lay.addWidget(self.right_panel)

        self.setFixedWidth(self._collapsed_w)
        self._drag_pos = None

    # ── 识别流程 ──────────────────────────────
    def is_busy(self) -> bool:
        """是否正在识别（线程结束后 C++ 对象延迟销毁，用标志位判断）。"""
        return self._running

    def start_recognition(self, force_pad: bool = False):
        """启动后台识别；force_pad 为 True 时（重试）强制随机填充空白边。"""
        if self._running:
            return
        self._running = True
        self.left_panel.retry_btn.setEnabled(False)
        self.left_panel.model_btn.setEnabled(False)
        self.left_panel.time_label.setText(self.tr("耗时：--"))
        self.left_panel.ocr_text.clear()
        self.left_panel.ocr_text.setPlaceholderText(self.tr("正在识别，请稍候…"))

        self._worker = OcrWorker(self._image, OcrParams.from_config(self._config),
                                 force_pad=force_pad)
        self._worker.ok.connect(self._on_result)
        self._worker.err.connect(self._on_error)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.start()

    def _on_retry(self):
        """重试：不检查尺寸阈值，强制随机填充空白边后重新识别。"""
        self.start_recognition(force_pad=True)

    def _on_model_selected(self, name: str):
        """切换模型：写入配置并重新识别（识别时现读配置，自动换用新模型）。

        非公式模型下隐藏「公式预览」按钮；若公式预览面板正在展开则收起。
        """
        if self._config is not None and name != self._config.ocr_model:
            self._config.ocr_model = name
        self.left_panel.update_preview_visibility()
        self.left_panel.update_model_label()
        if not self.left_panel.preview_enabled and self.is_expanded \
                and self.stack.currentIndex() == self.IDX_LATEX:
            self._collapse_panel()
        self.start_recognition()

    def load_image(self, pixmap: QPixmap):
        """复用本窗口识别新截图，覆盖上一次的识别结果。

        上一次识别仍在后台进行时断开其回调并挂入 detached 集合，
        让线程自然结束后自清理，不阻塞新识别的启动。
        """
        if not shiboken6.isValid(self):
            return
        self._image = pixmap.toImage()
        self._result = None

        if self._running and self._worker is not None \
                and shiboken6.isValid(self._worker):
            try:
                self._worker.ok.disconnect(self)
                self._worker.err.disconnect(self)
            except (TypeError, RuntimeError):
                pass
            self._worker.finished.connect(
                lambda wk=self._worker: _DETACHED_WORKERS.discard(wk))
            _DETACHED_WORKERS.add(self._worker)
            self._worker = None
            self._running = False

        # 复位界面：收起右侧面板、同步原图查看器、重开识别
        self._collapse_panel()
        self.shot_panel.set_image(self._image)
        self.start_recognition()

    def _on_result(self, result: OcrResult):
        # sender 校验：单窗口复用时旧线程（已脱管）迟到的结果不得覆盖新状态
        if not shiboken6.isValid(self) or self.sender() is not self._worker:
            return
        self._running = False
        self._result = result
        self.left_panel.set_result(result)
        self.left_panel.retry_btn.setEnabled(True)
        self.left_panel.model_btn.setEnabled(True)
        self.left_panel.time_label.setText(
            self.tr("耗时：{0}s").format(f"{result.elapse.total:.2f}"))
        if result.items:
            self.left_panel.ocr_text.setPlaceholderText("")
            text = result.as_text(self.left_panel.layout_mode)
            self.left_panel.ocr_text.setPlainText(text)
            self._save_history(text)
            if self.is_expanded and \
                    self.stack.currentIndex() == self.IDX_HISTORY:
                self._refresh_history()
            if self.is_expanded and \
                    self.stack.currentIndex() == self.IDX_LATEX:
                self.latex_panel.set_latex(text)
        else:
            self.left_panel.ocr_text.clear()
            self.left_panel.ocr_text.setPlaceholderText(self.tr("未识别到文字"))
            if self.is_expanded and \
                    self.stack.currentIndex() == self.IDX_LATEX:
                self.latex_panel.set_latex("")

    def _on_error(self, msg: str):
        if not shiboken6.isValid(self) or self.sender() is not self._worker:
            return
        self._running = False
        self.left_panel.retry_btn.setEnabled(True)
        self.left_panel.model_btn.setEnabled(True)
        self.left_panel.time_label.setText(self.tr("耗时：--"))
        self.left_panel.ocr_text.setPlaceholderText("")
        self.left_panel.ocr_text.setPlainText(self.tr("识别失败：{0}").format(msg))

    def _save_history(self, text: str):
        try:
            self._history.append(text)
        except Exception:  # noqa: BLE001 历史写入失败不影响主流程
            pass

    # ── 排版模式回调（菜单逻辑在 LeftPanel 内部） ────────
    def _on_layout_mode_changed(self, mode: str):
        """排版模式切换时保存配置。"""
        if self._config is not None:
            self._config.set("ocr/layout", mode)

    # ── 右侧面板切换 ──────────────────────────
    def _reset_buttons(self):
        for btn in (self.left_panel.hist_btn,
                    self.left_panel.img_btn,
                    self.left_panel.tr_btn,
                    self.left_panel.preview_btn):
            btn.setProperty("active", False)
            style = btn.style()
            style.unpolish(btn)
            style.polish(btn)

    def _mark_button_active(self, btn):
        """右侧面板切换按钮高亮（属性态需 unpolish/polish 刷新 QSS）。"""
        btn.setProperty("active", True)
        style = btn.style()
        style.unpolish(btn)
        style.polish(btn)

    def _collapse_panel(self):
        self.is_expanded = False
        self.setFixedWidth(self._collapsed_w)
        self.right_panel.hide()
        self._reset_buttons()

    def _expand_to(self, index: int):
        self.is_expanded = True
        self.right_panel.show()
        self.setFixedWidth(self._expanded_w)
        self.stack.setCurrentIndex(index)

    def show_translation(self):
        if self.is_expanded and self.stack.currentIndex() == self.IDX_TRANSLATE:
            self._collapse_panel()
        else:
            self._expand_to(self.IDX_TRANSLATE)
            self._reset_buttons()
            self._mark_button_active(self.left_panel.tr_btn)
            # 注入当前识别文本并自动翻译（同参数已翻译过时面板内部会跳过）
            self.translation_panel.set_source_text(
                self.left_panel.ocr_text.toPlainText())
            self.translation_panel.translate_now()

    def show_screenshot(self):
        if self.is_expanded and self.stack.currentIndex() == self.IDX_SCREENSHOT:
            self._collapse_panel()
        else:
            self._expand_to(self.IDX_SCREENSHOT)
            self._reset_buttons()
            self._mark_button_active(self.left_panel.img_btn)

    def show_history(self):
        if self.is_expanded and self.stack.currentIndex() == self.IDX_HISTORY:
            self._collapse_panel()
        else:
            self._expand_to(self.IDX_HISTORY)
            self._reset_buttons()
            self._mark_button_active(self.left_panel.hist_btn)
            self._refresh_history()

    def show_latex_preview(self):
        """切换公式预览面板；展开时按编辑区当前文本渲染。"""
        if self.is_expanded and self.stack.currentIndex() == self.IDX_LATEX:
            self._collapse_panel()
        else:
            self._expand_to(self.IDX_LATEX)
            self._reset_buttons()
            self._mark_button_active(self.left_panel.preview_btn)
            self.latex_panel.set_latex(self.left_panel.ocr_text.toPlainText())

    def _refresh_history(self):
        """从 history.json 重读并重建历史卡片列表。"""
        entries = self._history.load()
        self.history_panel.refresh(entries)

    def _on_history_card_clicked(self, text: str):
        """历史卡片被点击 → 回填文本到编辑区。"""
        self.left_panel.ocr_text.setPlainText(text)

    def _on_history_card_delete(self, index: int):
        """删除指定 OCR 历史记录（索引对应面板列表位置）并刷新面板。"""
        if self._history.remove_at(index):
            self._refresh_history()

    # ── 动作 ─────────────────────────────────
    def _copy_text(self):
        text = self.left_panel.ocr_text.toPlainText()
        QApplication.clipboard().setText(text)
        icons = _theme_style.get_ocr_icons()
        self.left_panel.cp_btn.setStyleSheet(
            f'image:url("{icons["ocrCopyCheck"]}");')
        QTimer.singleShot(1000, self._restore_copy_icon)
        self.left_panel.stats_label.setText(
            self.tr("已复制") if text.strip() else self.tr("没有可复制的内容"))

    def _restore_copy_icon(self):
        icons = _theme_style.get_ocr_icons()
        self.left_panel.cp_btn.setStyleSheet(
            f'image:url("{icons["ocrCopyBtn"]}");')
        self._update_stats()

    def _update_stats(self):
        text = self.left_panel.ocr_text.toPlainText()
        lines = self.left_panel.ocr_text.document().lineCount()
        chars = len(text)
        self.left_panel.stats_label.setText(self.tr("{0}行 {1}字符").format(lines, chars))

    def _on_scissors(self):
        """标题栏「截图识别」：关闭当前窗口并立即触发新一轮截图识别流程。"""
        self.close()
        self.screenshot_requested.emit()

    # ── ★ 置顶切换（无闪烁） ──
    def _set_topmost(self, top: bool) -> bool:
        """Win32 SetWindowPos 强制同步 Z 序（HWND_TOPMOST / NOTOPMOST）。

        显式声明 argtypes，确保 64 位下 -1/-2 句柄值正确传递；
        返回调用是否成功；非 Windows 返回 False。
        """
        if sys.platform != "win32":
            return False
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = ctypes.c_bool
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        ok = user32.SetWindowPos(
            int(self.winId()),
            ctypes.c_void_p(-1 if top else -2),
            0, 0, 0, 0,
            SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE,
        )
        return bool(ok)

    def _toggle_pin(self):
        self._pinned = not self._pinned
        self.left_panel.pin_btn.setProperty("pinned", self._pinned)
        self.left_panel.pin_btn.setToolTip(self.tr("取消置顶") if self._pinned else self.tr("置顶"))
        style = self.left_panel.pin_btn.style()
        style.unpolish(self.left_panel.pin_btn)
        style.polish(self.left_panel.pin_btn)

        # 仅走原生 SetWindowPos：不重建原生窗口（无闪烁），也不会导致
        # 子部件脱离（QWindow.setFlags 会重建窗口使内容丢失）。
        if not self._set_topmost(self._pinned):
            # 非 Windows 等不可用时的回退：QWidget 层（会重建窗口）
            flags = self.windowFlags()
            if self._pinned:
                flags |= Qt.WindowStaysOnTopHint
            else:
                flags &= ~Qt.WindowStaysOnTopHint
            self.setWindowFlags(flags)
            self.show()
        self.raise_()

    def _place_on_cursor_screen(self):
        """优先恢复本次会话内的上次位置；无记录时显示在光标所在屏幕中央"""
        if _LAST_WIN_POS is not None:
            pos = QPoint(_LAST_WIN_POS[0], _LAST_WIN_POS[1])
            if QApplication.screenAt(pos) is not None:
                self.move(pos)
                return
        scr = QApplication.screenAt(QCursor.pos())
        if scr is None:
            scr = QApplication.primaryScreen()
        geo = scr.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + (geo.height() - self.height()) // 2
        # 窗口比屏幕可用区还大时收拢到区内，避免越界
        x = max(geo.left(), min(x, geo.right() - self.width() + 1))
        y = max(geo.top(), min(y, geo.bottom() - self.height() + 1))
        self.move(x, y)

    def _save_pos(self):
        """记录当前窗口位置（仅会话内存）"""
        global _LAST_WIN_POS
        _LAST_WIN_POS = [self.x(), self.y()]

    # ── 窗口拖拽 ─────────────────────────────
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() \
                - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_pos:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        self._save_pos()

    # ── 关闭清理 ─────────────────────────────
    def closeEvent(self, event):
        w = self._worker
        if self._running and w is not None and shiboken6.isValid(w) \
                and w.isRunning():
            # 不阻塞等待：断开回调后让线程自行结束并清理
            try:
                w.ok.disconnect(self)
                w.err.disconnect(self)
            except (TypeError, RuntimeError):
                pass
            w.finished.connect(lambda wk=w: _DETACHED_WORKERS.discard(wk))
            _DETACHED_WORKERS.add(w)
            self._worker = None
        self.translation_panel.release_worker()
        self._save_pos()
        super().closeEvent(event)
