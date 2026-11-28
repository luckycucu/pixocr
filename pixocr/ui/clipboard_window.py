# pixocr/ui/clipboard_window.py
"""剪贴板记录窗口 — 卡片式历史列表（检索 + 滚动增量加载）。

骨架仿 OCR 工具窗口（无边框圆角卡片 + 阴影），配色/图标跟随外观
主题（apply_theme 在主题切换时由主控制器刷新）。
窗口为常驻单实例：close 仅隐藏，由主控制器复用。

卡片交互：头部箭头仅折叠/展开；复制/写入经卡片左下角按钮（写入把
内容粘贴到最后聚焦的外部输入框，复制后该条去重置顶属预期行为）。
折叠状态在列表刷新重建后保留。

写入目标跟踪：FocusTracker（WinEventHook）持续记录最后非本程序前台
窗口；本窗口被点击激活前再经 WM_MOUSEACTIVATE 原生事件采样一次，
保证「窗口已开时先切到别处输入框再点写入」场景的焦点精确。
"""
from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import Qt, QRect, QAbstractNativeEventFilter, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QGraphicsDropShadowEffect, QLineEdit, QPushButton,
)

from pixocr.core.focus_paste import FocusTracker, write_text
from pixocr.ui.styles import style
from pixocr.ui.app_icon import app_icon, logo_pixmap
from pixocr.ui.ocr.base import (
    INNER_PADDING, OUTER_MARGIN, LEFT_CONTENT_W, HistoryCard, _scroll_area,
    flash,
)

BATCH_SIZE = 20  # 每批加载卡片数
WIN_W = LEFT_CONTENT_W + (OUTER_MARGIN + INNER_PADDING) * 2
WIN_H = 520

if sys.platform == "win32":

    class _NativeMsg(ctypes.Structure):
        """原生 MSG 结构（nativeEventFilter 只读 message/hwnd 字段）。"""
        _fields_ = [
            ("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
            ("wParam", ctypes.c_void_p), ("lParam", ctypes.c_void_p),
            ("time", ctypes.c_uint), ("pt", ctypes.c_int * 2),
        ]

    WM_MOUSEACTIVATE = 0x0021


class _MouseActivateCapture(QAbstractNativeEventFilter):
    """原生事件过滤器：本窗口被点击激活前采样焦点目标。

    WM_MOUSEACTIVATE 先于窗口激活送达，此时前台仍是用户正在使用的
    外部程序，FocusTracker.capture_now() 可采样到精确的焦点控件
    （覆盖「窗口已开 → 切到别处输入框 → 点回本窗口点写入」场景，
    比 WinEventHook 激活时刻的采样更准确）。
    """

    def __init__(self, window: "ClipboardWindow"):
        super().__init__()
        self._window = window

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and event_type == b"windows_generic_MSG":
            msg = _NativeMsg.from_address(int(message))
            if (msg.message == WM_MOUSEACTIVATE
                    and msg.hwnd == int(self._window.winId())):
                self._window.capture_focus_target()
        return False


class ClipboardCard(HistoryCard):
    """剪贴板历史卡片：头部箭头仅折叠/展开；写入/复制/删除在正文下方。"""

    collapsed_changed = Signal(str, bool)  # (正文文本, 是否折叠)

    def __init__(self, time_str: str, original_text: str):
        super().__init__(time_str, original_text,
                         delete_btn=True, write_btn=True)
        # HistoryCard 把头部按钮接到「折叠 + head_clicked(复制语义)」；
        # 此处解耦为纯折叠：点击收起若触发复制会去重置顶并重建列表，
        # 表现为收起立刻被展开、时间刷新。
        self.ch.clicked.disconnect()
        self.ch.clicked.connect(self.toggle_collapse)
        self._entry_text = original_text  # 删除按原始记录文本定位（正文可编辑）

    def toggle_collapse(self):
        super().toggle_collapse()
        self.collapsed_changed.emit(self.edit.toPlainText(), self.is_collapsed)

    def copy(self):
        QApplication.clipboard().setText(self.edit.toPlainText())
        flash(self.sender(), style.get_ocr_icons())


class ClipboardWindow(QWidget):
    """剪贴板记录窗口：时间倒序卡片列表，支持检索与增量加载。"""

    #: 置顶状态切换（标题栏按钮点击后发射，由主控制器持久化到配置）
    pin_changed = Signal(bool)

    def __init__(self, store=None, parent=None,
                 tracker: FocusTracker | None = None,
                 pinned: bool = True):
        super().__init__(parent)
        # 置顶状态在创建期经窗口标志设置（原生句柄未创建，无重建开销）；
        # 运行期切换走 _toggle_pin 的原生 SetWindowPos（无闪烁）
        self._pinned = bool(pinned)
        flags = Qt.Window | Qt.FramelessWindowHint
        if self._pinned:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setWindowIcon(app_icon())
        self.setAttribute(Qt.WA_TranslucentBackground)
        # 常驻复用：不设 WA_DeleteOnClose，close 仅隐藏
        self.setWindowTitle(self.tr("剪贴板记录"))
        self.setFont(QFont("Microsoft YaHei", 9))
        self.apply_theme()

        self._store = store
        self._tracker = tracker              # 写入目标的焦点跟踪器
        self._all_entries: list[dict] = []   # store 全量记录
        self._entries: list[dict] = []       # 检索过滤后的记录
        self._loaded_count = 0
        self._drag_pos = None
        self._collapsed: set[str] = set()    # 已折叠卡片的正文文本

        self._build_ui()
        self.setFixedSize(WIN_W, WIN_H)
        self._place_on_cursor_screen()
        # 点击激活本窗口前采样焦点目标（原生事件先于激活送达）
        self._native_filter = None
        if sys.platform == "win32":
            self._native_filter = _MouseActivateCapture(self)
            QApplication.instance().installNativeEventFilter(
                self._native_filter)
            self.destroyed.connect(self._uninstall_native_filter)

    # ── 外观主题 ──────────────────────────────
    def apply_theme(self):
        """按当前激活主题重刷样式（常驻实例，主题切换时由主控制器调用）。"""
        self.setStyleSheet(style.get_component("clipboard_dialog"))
        # 卡片按钮的 tooltip 规则挂在按钮自身样式表上（Qt 怪癖见
        # ServiceCard._apply_tooltip），主题切换需同步刷新
        lay = getattr(self, "_hist_list", None)
        if lay is None:  # __init__ 首次调用时界面尚未构建
            return
        tip_qss = style.get_tooltip_qss()
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if isinstance(w, ClipboardCard):
                for b in w.tooltip_btns:
                    b.setStyleSheet(tip_qss)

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

        lay = QVBoxLayout(container)
        lay.setContentsMargins(INNER_PADDING, 8, INNER_PADDING, INNER_PADDING)
        lay.setSpacing(8)

        # ── 标题栏：左 Logo + 标题（同 OCR 窗口顶栏） + 置顶/最小化/关闭 ──
        bar = QHBoxLayout()
        bar.setSpacing(0)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(logo_pixmap(16))
        icon_lbl.setFixedSize(16, 16)
        icon_lbl.setScaledContents(True)
        icon_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)

        title = QLabel(self.tr("剪贴板记录"))
        title.setProperty("class", "panelTitle")
        title.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        title.setAttribute(Qt.WA_TransparentForMouseEvents)

        btn_pin = QPushButton()
        btn_pin.setObjectName("ocrPinBtn")
        btn_pin.setFixedSize(24, 24)
        btn_pin.setCursor(Qt.PointingHandCursor)
        btn_pin.setProperty("pinned", self._pinned)
        btn_pin.clicked.connect(self._toggle_pin)
        btn_min = QPushButton()
        btn_min.setObjectName("ocrMinBtn")
        btn_min.setFixedSize(24, 24)
        btn_min.setCursor(Qt.PointingHandCursor)
        btn_min.clicked.connect(self.showMinimized)
        btn_close = QPushButton()
        btn_close.setObjectName("ocrCloseBtn")
        btn_close.setFixedSize(24, 24)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.close)

        bar.addWidget(icon_lbl)
        bar.addSpacing(6)
        bar.addWidget(title)
        bar.addStretch(1)
        bar.addWidget(btn_pin)
        bar.addSpacing(2)
        bar.addWidget(btn_min)
        bar.addSpacing(2)
        bar.addWidget(btn_close)
        self._pin_btn = btn_pin
        lay.addLayout(bar)

        # ── 检索框 ──
        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("clipboardSearch")
        self.search_edit.setPlaceholderText(self.tr("搜索剪贴板记录"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._on_search_changed)
        lay.addWidget(self.search_edit)

        # ── 历史卡片列表（滚动增量加载） ──
        self._hist_list = QVBoxLayout()
        self._hist_list.setContentsMargins(0, 0, 2, 0)
        self._hist_list.setSpacing(8)
        self._hist_list.addStretch(1)
        self._scroll, _inner = _scroll_area(self._hist_list)
        lay.addWidget(self._scroll, 1)
        self._scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)

    # ── 数据加载 ──────────────────────────────
    def reload(self):
        """从 store 重读全部记录并按当前检索词重建列表（初始只加载第一批）。"""
        self._all_entries = self._store.load() if self._store is not None else []
        self._apply_filter()

    def _on_search_changed(self, _text: str):
        self._apply_filter()

    def _apply_filter(self):
        """按检索词过滤记录并重建卡片列表（重置增量加载进度）。"""
        kw = self.search_edit.text().strip().lower()
        if kw:
            self._entries = [e for e in self._all_entries
                             if kw in (e.get("text") or "").lower()]
        else:
            self._entries = self._all_entries
        self._loaded_count = 0

        # 清空旧卡片
        while self._hist_list.count() > 1:
            item = self._hist_list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        insert_at = self._hist_list.count() - 1
        if not self._entries:
            empty = QLabel(self.tr("暂无剪贴板记录") if not kw
                           else self.tr("没有匹配的记录"))
            empty.setProperty("class", "infoText")
            empty.setAlignment(Qt.AlignCenter)
            self._hist_list.insertWidget(insert_at, empty)
            return
        self._load_batch()

    def _load_batch(self):
        """加载下一批卡片（从底部向上插入，保持时间倒序）。"""
        if self._loaded_count >= len(self._entries):
            return

        insert_at = self._hist_list.count() - 1
        end = min(self._loaded_count + BATCH_SIZE, len(self._entries))
        batch = self._entries[self._loaded_count:end]

        for e in reversed(batch):
            card = ClipboardCard(e.get("time", ""), e.get("text", ""))
            card.collapsed_changed.connect(self._on_card_collapsed)
            card.write_requested.connect(self._on_write_requested)
            card.delete_requested.connect(
                lambda _=False, t=e.get("text", ""): self._delete_entry(t))
            if e.get("text", "") in self._collapsed:
                card.toggle_collapse()   # 重建后恢复折叠状态
            self._hist_list.insertWidget(insert_at, card)

        self._loaded_count = end

    def _on_card_collapsed(self, text: str, collapsed: bool):
        """记录卡片折叠状态，列表刷新重建后恢复。"""
        if collapsed:
            self._collapsed.add(text)
        else:
            self._collapsed.discard(text)

    def _delete_entry(self, text: str):
        """删除该条记录并刷新列表。"""
        if self._store is not None and self._store.remove(text):
            self._collapsed.discard(text)
            self.reload()

    # ── 写入聚焦输入框 ────────────────────────
    def capture_focus_target(self):
        """采样当前聚焦的外部输入框（点击激活本窗口前由原生事件触发）。"""
        if self._tracker is not None:
            self._tracker.capture_now()

    def _uninstall_native_filter(self):
        """窗口销毁时卸载原生事件过滤器（destroyed 信号触发）。"""
        app = QApplication.instance()
        if app is not None and self._native_filter is not None:
            app.removeNativeEventFilter(self._native_filter)

    def _on_write_requested(self, text: str):
        """写入卡片正文到最后聚焦的输入框；失败回退为仅复制。"""
        if self._tracker is None or not write_text(text, self._tracker):
            QApplication.clipboard().setText(text)

    def _on_scroll(self, _value):
        """滚动接近底部时自动加载下一批。"""
        bar = self._scroll.verticalScrollBar()
        if bar.value() + bar.pageStep() >= bar.maximum() - 10:
            self._load_batch()

    # ── 置顶切换（仿 OCR 窗口，无闪烁） ───────
    def _toggle_pin(self):
        self._pinned = not self._pinned
        self._apply_pinned()
        # 持久化：主控制器写配置，下次打开/重启遵循
        self.pin_changed.emit(self._pinned)

    def _apply_pinned(self):
        """置顶状态应用到按钮外观与原生窗口 Z 序。"""
        self._pin_btn.setProperty("pinned", self._pinned)
        st = self._pin_btn.style()
        st.unpolish(self._pin_btn)
        st.polish(self._pin_btn)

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

    # ── 定位与拖拽 ────────────────────────────
    def _place_on_cursor_screen(self):
        """首次显示时摆到鼠标所在屏幕中央。"""
        from PySide6.QtGui import QCursor
        screen = QApplication.screenAt(QCursor.pos())
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo: QRect = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + (geo.height() - self.height()) // 2
        x = max(geo.left(), min(x, geo.right() - self.width() + 1))
        y = max(geo.top(), min(y, geo.bottom() - self.height() + 1))
        self.move(x, y)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() \
                - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_pos:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
