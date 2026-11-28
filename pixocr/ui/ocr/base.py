# pixocr/ui/ocr/base.py
"""OCR 工具窗口 — 公共组件、符号常量、样式。

包含所有面板共享的基础类、工具函数和样式表。
"""
from __future__ import annotations

import sys

import shiboken6

from PySide6.QtCore import Qt, Signal, QTimer, QPoint
from PySide6.QtGui import QFontMetrics, QImage
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QFrame, QTextEdit
)

from pixocr.core.ocr import LAYOUT_LINE, LAYOUT_LAYOUT, LAYOUT_PARA, LAYOUT_RAW, OcrParams

# ── 符号图标 ───
S_HISTORY = "🕒"
S_OPENAI, S_DEEPL, S_LINGVA = "🟢", "🟦", ""


# ── 版面常量 ───
LEFT_CONTENT_W = 336
RIGHT_CONTENT_W = 336
LINE_COUNT = 19
OUTER_MARGIN = 8        # 给阴影留出均匀空间
INNER_PADDING = 10
SPACING = 8

LAYOUT_OPTIONS = (
    LAYOUT_LINE,
    LAYOUT_LAYOUT,
    LAYOUT_PARA,
    LAYOUT_RAW,
)


# ── 工具函数 ────
def sym_button(symbol: str, tip: str = "", cls: str = "iconBtn") -> QPushButton:
    b = QPushButton(symbol)
    b.setFixedSize(24, 22)
    b.setToolTip(tip)
    b.setProperty("class", cls)
    return b


def _restore_flash_icon_sheet(btn: QPushButton, prev_sheet: str):
    """flash 的样式表恢复回调（SVG 按钮）。

    恢复定时器触发时按钮可能已随列表重建被销毁（剪贴板窗口复制后会
    去重置顶并重建卡片），必须校验 C++ 对象仍有效，否则抛 RuntimeError。
    """
    if not shiboken6.isValid(btn):
        return
    btn.setStyleSheet(prev_sheet)


def _restore_flash_icon_text(btn: QPushButton, old: str):
    """flash 的文本恢复回调（文本按钮），有效性校验同上。"""
    if not shiboken6.isValid(btn):
        return
    btn.setText(old)


def flash(btn: QPushButton, icons: dict | None = None):
    """点击反馈：短暂显示 ✓ 后恢复（文本按钮）或切换到蓝色图标后恢复（SVG 按钮）。

    icons 缺省取当前激活主题的 OCR 图标；跟随主题的窗口直接省略即可。
    SVG 按钮在既有样式表上追加 ✓ 图标（保留 tooltip 等已有规则），
    恢复时还原原样式表。
    """
    from pixocr.ui.styles.style import get_ocr_icons
    icons = icons or get_ocr_icons()
    name = btn.objectName()
    if name in ("ocrCopyBtn", "cardCopyBtn", "cardWriteBtn"):
        check = "ocrWriteCheck" if name == "cardWriteBtn" else "ocrCopyCheck"
        prev_sheet = btn.styleSheet()
        btn.setStyleSheet(f'{prev_sheet}image:url("{icons[check]}");')
        QTimer.singleShot(700, lambda: _restore_flash_icon_sheet(
            btn, prev_sheet))
    else:
        old = btn.text()
        btn.setText("✓")
        QTimer.singleShot(700, lambda: _restore_flash_icon_text(btn, old))


def _title_bar_frame(text: str, right_widget: QWidget | None = None) -> QFrame:
    """标题栏：居中标题 + 可选右侧按钮。

    传入 right_widget 时在左侧放同宽占位，抵消按钮宽度使标题保持居中
    （原图查看/公式预览面板的保存按钮）。
    """
    bar = QFrame()
    bar.setProperty("class", "shotTitleBar")
    bar.setFixedHeight(30)
    tl = QHBoxLayout(bar)
    tl.setContentsMargins(4, 0, 4, 0)
    tl.setSpacing(0)
    if right_widget is not None:
        balance = QWidget()
        balance.setFixedSize(right_widget.width(), 1)
        balance.setAttribute(Qt.WA_TransparentForMouseEvents)
        tl.addWidget(balance)
    tl.addStretch(1)
    stl = QLabel(text)
    stl.setAlignment(Qt.AlignCenter)
    stl.setProperty("class", "shotTitleText")
    tl.addWidget(stl)
    tl.addStretch(1)
    if right_widget is not None:
        tl.addWidget(right_widget)
    return bar


def _save_format_menu(btn: QPushButton, options: list[tuple[str, object]]):
    """标题栏保存按钮弹出的格式选择菜单（右侧面板共用）。

    options 为 (菜单项文本, 保存回调) 列表，回调在触发时执行。
    """
    from pixocr.ui.styles import style

    menu = QMenu(btn)
    menu.setStyleSheet(style.get_component("ocr_menu"))
    for text, cb in options:
        act = menu.addAction(text)
        act.triggered.connect(cb)
    menu.exec(btn.mapToGlobal(QPoint(0, btn.height())))


def _scroll_area(inner_layout: QVBoxLayout) -> tuple:
    """创建滚动区域，返回 (QScrollArea, inner_widget)。"""
    from PySide6.QtWidgets import QScrollArea
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    inner.setStyleSheet("background:transparent")
    inner.setLayout(inner_layout)
    scroll.setWidget(inner)
    return scroll, inner


def _combo(items):
    c = QComboBox()
    c.addItems(items)
    c.setFixedHeight(20)
    c.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    w = QWidget()
    wl = QHBoxLayout(w)
    wl.setContentsMargins(0, 0, 0, 0)
    wl.setSpacing(1)
    wl.addWidget(c)
    return w


# ── 公共组件类 ─────
class ClickableLabel(QLabel):
    """支持点击事件的 QLabel，用于折叠按钮。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._clicked_cb = None

    def set_click_callback(self, callback):
        self._clicked_cb = callback

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._clicked_cb:
            self._clicked_cb()
        super().mousePressEvent(event)


class FixedTextEdit(QTextEdit):
    """固定行数的文本框，作为 OCR 结果编辑区。"""

    def __init__(self, text: str = "", read_only: bool = False, lines: int = 17):
        super().__init__()
        self.setReadOnly(read_only)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(8)
        self.setPlainText(text)
        fm = QFontMetrics(self.font())
        line_h = fm.lineSpacing()
        margin = self.document().documentMargin() * 2
        fixed_h = int(line_h * lines + margin + 6)
        self.setFixedHeight(fixed_h)
        self.setMinimumWidth(200)


class AutoTextEdit(QTextEdit):
    """高度随内容自适应的只读/可编辑文本框（译文与历史卡片用），限制最大显示 8 行。"""

    MAX_LINES = 8

    def __init__(self, text: str = "", read_only: bool = False):
        super().__init__()
        self.setReadOnly(read_only)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(8)
        self.setPlainText(text)
        self.document().contentsChanged.connect(self.fit)
        self.fit()

    def fit(self):
        doc = self.document()
        doc.setTextWidth(max(self.viewport().width(), 60))
        fm = QFontMetrics(self.font())
        line_h = fm.lineSpacing()
        margin = self.document().documentMargin() * 2
        max_h = int(line_h * self.MAX_LINES + margin + 6)
        current_h = int(doc.size().height()) + 4
        final_h = max(min(current_h, max_h), 34)
        self.setFixedHeight(final_h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class ServiceCard(QFrame):
    """通用卡片：头部（Logo+名称）+ 可折叠正文 + 复制按钮（可选删除按钮）。"""

    #: 点击删除按钮时发射（是否显示删除按钮由 delete_btn 决定）
    delete_requested = Signal()

    #: 点击写入按钮时发射（携带正文；是否显示由 write_btn 决定）
    write_requested = Signal(str)

    def __init__(self, logo: str, name: str, result: str, dual: bool = True,
                 logo_widget: QWidget | None = None,
                 delete_btn: bool = False, write_btn: bool = False):
        super().__init__()
        self.is_collapsed = False
        self.setProperty("class", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QFrame()
        head.setProperty("class", "cardHead")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(8, 4, 8, 4)
        hl.setSpacing(6)
        hl.addWidget(logo_widget or QLabel(logo))
        nm = QLabel(name)
        nm.setProperty("class", "cardName")
        hl.addWidget(nm)
        self.name_label = nm  # 供外部更新卡片标题（如切换翻译服务后）
        hl.addStretch(1)
        self.ch = QPushButton()
        self.ch.setFixedSize(24, 24)
        self.ch.setObjectName("ocrChevronUp" if dual else "ocrChevronDown")
        self.ch.setCursor(Qt.PointingHandCursor)
        self.ch.clicked.connect(self.toggle_collapse)
        hl.addWidget(self.ch)
        lay.addWidget(head)

        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(4, 4, 4, 2)
        bl.setSpacing(0)
        self.edit = AutoTextEdit(result, read_only=False)
        bl.addWidget(self.edit)

        fl = QHBoxLayout()
        fl.setSpacing(0)
        # 带 tooltip 的图标按钮（主题切换时需同步刷新按钮级 tooltip 规则）
        self.tooltip_btns: list[QPushButton] = []
        self.write_btn: QPushButton | None = None
        if write_btn:
            wb = QPushButton()
            wb.setObjectName("cardWriteBtn")
            wb.setFixedSize(24, 22)
            wb.setCursor(Qt.PointingHandCursor)
            self._apply_tooltip(wb, self.tr("写入到聚焦的输入框"))
            wb.clicked.connect(self._on_write_click)
            fl.addWidget(wb)
            self.write_btn = wb
        cp = QPushButton()
        cp.setObjectName("cardCopyBtn")
        cp.setFixedSize(24, 22)
        self._apply_tooltip(cp, self.tr("复制"))
        cp.clicked.connect(self.copy)
        fl.addWidget(cp)
        self.delete_btn: QPushButton | None = None
        if delete_btn:
            db = QPushButton()
            db.setObjectName("cardDeleteBtn")
            db.setFixedSize(24, 22)
            db.setCursor(Qt.PointingHandCursor)
            self._apply_tooltip(db, self.tr("删除"))
            db.clicked.connect(self.delete_requested.emit)
            fl.addWidget(db)
            self.delete_btn = db
        fl.addStretch(1)
        bl.addLayout(fl)
        lay.addWidget(self.body)

    def toggle_collapse(self):
        """切换卡片展开/折叠状态。"""
        self.is_collapsed = not self.is_collapsed
        if self.is_collapsed:
            self.body.hide()
            self.ch.setObjectName("ocrChevronDown")
        else:
            self.body.show()
            self.ch.setObjectName("ocrChevronUp")
        self.ch.style().unpolish(self.ch)
        self.ch.style().polish(self.ch)

    def copy(self):
        QApplication.clipboard().setText(self.edit.toPlainText())
        flash(self.sender())

    def _apply_tooltip(self, btn: QPushButton, tip: str):
        """给图标按钮设置 tooltip 并挂主题化按钮级规则。

        Qt 怪癖：样式化窗口子树内的 QToolTip 规则不生效，规则须挂在
        tooltip 上下文组件（按钮）自身样式表上（flash 会保留既有样式表，
        主题切换时由常驻窗口 apply_theme 刷新）。
        """
        btn.setToolTip(tip)
        from pixocr.ui.styles.style import get_tooltip_qss
        btn.setStyleSheet(get_tooltip_qss())
        self.tooltip_btns.append(btn)

    def _on_write_click(self):
        """写入按钮：发射写入请求（连接槽内同步执行写入），随后打 ✓ 反馈。"""
        self.write_requested.emit(self.edit.toPlainText())
        flash(self.sender())


class HistoryCard(ServiceCard):
    """历史记录卡片：头部为时间，可折叠正文。"""

    head_clicked = Signal(str)  # 点击头部时携带正文内容

    def __init__(self, time_str: str, original_text: str,
                 delete_btn: bool = False, write_btn: bool = False):
        logo_btn = QPushButton()
        logo_btn.setObjectName("ocrTimeBtn")
        logo_btn.setFixedSize(24, 24)
        super().__init__(S_HISTORY, time_str, original_text, dual=False,
                         logo_widget=logo_btn, delete_btn=delete_btn,
                         write_btn=write_btn)
        # 覆盖头部点击回调：折叠/展开 + 发射信号
        self.ch.clicked.disconnect()
        self.ch.clicked.connect(self._on_head_click)

    def _on_head_click(self):
        """头部点击：切换折叠并发射 head_clicked 信号。"""
        self.toggle_collapse()
        self.head_clicked.emit(self.edit.toPlainText())


# ═══════════════════════════════════════════════════
# 后台识别线程
# ═══════════════════════════════════════════════════
from PySide6.QtCore import QThread as _QThread


class OcrWorker(_QThread):
    """对一张图像执行后台识别。"""

    ok = Signal(object)   # OcrResult
    err = Signal(str)

    def __init__(self, image: QImage, params: OcrParams | None = None,
                 force_pad: bool = False, parent=None):
        super().__init__(parent)
        self._image = QImage(image)  # 深拷贝，脱离来源缓冲区
        self._params = params        # 识别参数（模型/阈值/深色转换等）
        self._force_pad = force_pad  # 重试时强制随机填充空白边

    def run(self):
        from pixocr.core.ocr import recognize
        try:
            self.ok.emit(recognize(self._image, self._params,
                                   force_pad=self._force_pad))
        except Exception as e:  # noqa: BLE001 模型缺失/下载失败等均透传展示
            self.err.emit(str(e) or type(e).__name__)
