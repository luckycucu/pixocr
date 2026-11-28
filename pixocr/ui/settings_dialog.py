"""
设置面板
- 布局：顶部标题栏 + 左侧菜单 + 右侧内容页
- 各内容页由 ui/settings/ 下独立模块构建；「系统」置顶，OCR 与 OCR模型 页紧随其后
- 所有设置修改即时生效，无保存/取消按钮
"""
from PySide6.QtCore import Qt, Signal, QPoint, QSize, QEventLoop
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QStackedWidget, QFrame,
    QToolButton, QGraphicsDropShadowEffect, QApplication,
)
from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_nav_icons, get_nav_icons_selected
from pixocr.ui.app_icon import logo_pixmap
from pixocr.ui.settings.system_page import SystemPage
from pixocr.ui.settings.hotkey_page import HotkeyPage
from pixocr.ui.settings.save_page import SavePage
from pixocr.ui.settings.capture_page import CapturePage
from pixocr.ui.settings.pin_page import PinPage
from pixocr.ui.settings.ocr_page import OcrPage
from pixocr.ui.settings.ocr_model_page import OcrModelPage
from pixocr.ui.settings.translate_page import TranslatePage
from pixocr.ui.settings.clipboard_page import ClipboardPage


_NAV_WIDTH = 172  # 左侧菜单宽（含 QSS ::item 左右 margin 各 8px）


class _DragHeader(QFrame):
    """可拖动的自定义标题栏"""

    def __init__(self, dialog: QDialog):
        super().__init__(dialog)
        self._dialog = dialog
        self._drag_offset = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint()
                - self._dialog.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self._dialog.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class SettingsDialog(QDialog):
    """设置对话框（修改即时生效，自定义标题栏）

    内容页由 ui/settings/ 独立模块提供，此处仅负责装配与信号桥接。
    """

    settings_changed = Signal()
    recording_changed = Signal(bool)

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle(self.tr("PixOCR - 设置"))
        self.setWindowFlags(
            Qt.Dialog
            | Qt.FramelessWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(680, 640)
        self.setStyleSheet(style.get_component("settings_dialog"))
        self._setup_ui()
        self._bridge_signals()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def reject(self):
        self.hotkey_page.cancel_recording()
        super().reject()

    # ==================== UI 构建 ====================

    def _setup_ui(self):
        # ===== 圆角根容器（带阴影）=====
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(0)

        self.frame_root = QFrame()
        self.frame_root.setObjectName("rootFrame")
        frame_layout = QVBoxLayout(self.frame_root)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(0)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 140))
        self.frame_root.setGraphicsEffect(shadow)

        layout.addWidget(self.frame_root)

        # ===== 自定义标题栏（可拖动）=====
        header = _DragHeader(self)
        header.setObjectName("headerBar")
        header.setFixedHeight(34)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 0, 6, 0)
        header_layout.setSpacing(10)

        lbl_icon = QLabel()
        lbl_icon.setObjectName("headerIcon")
        lbl_icon.setPixmap(logo_pixmap(16))
        lbl_icon.setFixedSize(16, 16)
        lbl_icon.setScaledContents(True)
        lbl_title = QLabel("PixOCR")
        lbl_title.setObjectName("headerTitle")

        btn_close = QToolButton()
        btn_close.setObjectName("btnClose")
        btn_close.setIcon(QIcon(get_nav_icons()["setting_action_close"]))
        btn_close.setIconSize(QSize(16, 16))
        btn_close.setToolTip(self.tr("关闭"))
        btn_close.setFixedSize(QSize(28, 28))
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.reject)

        for w in (lbl_icon, lbl_title):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

        header_layout.addWidget(lbl_icon)
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(btn_close)
        frame_layout.addWidget(header)

        # ===== 主体：左菜单 + 右内容 =====
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.list_nav = QListWidget()
        self.list_nav.setObjectName("navList")
        self.list_nav.setFixedWidth(_NAV_WIDTH)
        self.list_nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_nav.setFocusPolicy(Qt.NoFocus)
        self.list_nav.setUniformItemSizes(True)
        self.list_nav.setIconSize(QSize(18, 18))
        # 选中态字体：字号 14→16 且加粗（白字由 QSS ::item:selected 负责）。
        # 行高统一沿用原实现的自然行高（探针实测，图标 + QSS padding/margin
        # + 字体 metrics 的组合），保持原有行高与行间空隙不变；选中态大字
        # 在同一行高内绘制有富余，切换选中不跳动。
        self._nav_font_normal = QFont()
        self._nav_font_normal.setPixelSize(14)
        self._nav_font_selected = QFont()
        self._nav_font_selected.setPixelSize(16)
        self._nav_font_selected.setBold(True)
        nav_items = (
            ("nav_system", self.tr("系统")),
            ("nav_ocr", self.tr("OCR")),
            ("nav_ocr_model", self.tr("OCR模型")),
            ("nav_translate", self.tr("翻译")),
            ("nav_capture", self.tr("截图")),
            ("nav_pin", self.tr("贴图")),
            ("nav_hotkey", self.tr("快捷键")),
            ("nav_save", self.tr("保存")),
            ("nav_clipboard", self.tr("剪贴板")),
        )
        self._nav_keys = tuple(icon_key for icon_key, _ in nav_items)
        nav_hint = QSize(
            _NAV_WIDTH - 16,  # QSS ::item 左右 margin 各 8px；列表模式行宽实际拉伸占满
            self._measure_nav_row_height(),
        )
        for icon_key, name in nav_items:
            item = QListWidgetItem(name)
            item.setSizeHint(nav_hint)
            self.list_nav.addItem(item)

        self.stack = QStackedWidget()

        body.addWidget(self.list_nav)
        body.addWidget(self.stack, 1)
        frame_layout.addLayout(body, 1)

        # ===== 独立页面模块 =====
        # 系统置顶，OCR 与模型管理页紧随其后
        self.pages = (
            SystemPage(self.config),
            OcrPage(self.config),
            OcrModelPage(self.config),
            TranslatePage(self.config),
            CapturePage(self.config),
            PinPage(self.config),
            HotkeyPage(self.config),
            SavePage(self.config),
            ClipboardPage(self.config),
        )
        for page in self.pages:
            self.stack.addWidget(page)

        (self.system_page, self.ocr_page, self.ocr_model_page,
         self.translate_page, self.capture_page, self.pin_page) = self.pages[:6]
        (self.hotkey_page, self.save_page, self.clipboard_page) = self.pages[6:]

        self.list_nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.list_nav.currentRowChanged.connect(self._update_nav_selection)
        self._update_nav_selection(self.list_nav.currentRow())

    # ==================== 导航选中态 ====================

    def _measure_nav_row_height(self) -> int:
        """探针列表实测导航行高（自然 sizeHint，本机约 46px）。

        行高由「图标 18px + QSS ::item padding/margin + 字体 metrics」经
        delegate/style 组合算出，手算公式不可靠（曾按大字 metrics 手算
        28px 导致行高被压小、间距消失）；故用同配置（objectName/图标尺寸/
        对话框 QSS）的隐藏探针列表让同一套机制自然算出，行高与原始实现
        完全一致。选中态 16px 加粗文本在该行高内仍有富余，统一行高后
        切换选中不跳动。
        """
        probe = QListWidget()
        probe.setObjectName("navList")
        probe.setIconSize(QSize(18, 18))
        probe.setStyleSheet(self.styleSheet())
        probe.setAttribute(Qt.WA_DontShowOnScreen, True)
        probe_item = QListWidgetItem(
            QIcon(get_nav_icons()[self._nav_keys[0]]), "Ag")
        probe_item.setFont(self._nav_font_normal)
        probe.addItem(probe_item)
        probe.show()
        for _ in range(2):  # 触发布局（排除用户输入事件，避免构造期重入）
            QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        height = probe.visualItemRect(probe_item).height()
        probe.hide()
        probe.deleteLater()
        if height <= 0:  # 事件受限未完成布局时回退估算值
            height = QFontMetrics(self._nav_font_selected).height() + 12
        return height

    def _update_nav_selection(self, row: int):
        """选中项：白色图标 + 加粗大字（白字与蓝底由 QSS ::item:selected 负责）。

        图标与字体均程序化切换：QSS 伪态无法驱动 QListWidgetItem 的图标，
        字体侧 item 字体优先于 QSS ::item 字体（实测），sizeHint 已按大字
        统一预留，切换时行高不跳动。
        """
        icons = get_nav_icons()
        icons_sel = get_nav_icons_selected()
        for i in range(self.list_nav.count()):
            item = self.list_nav.item(i)
            if i == row:
                item.setFont(self._nav_font_selected)
                item.setIcon(QIcon(icons_sel[self._nav_keys[i]]))
            else:
                item.setFont(self._nav_font_normal)
                item.setIcon(QIcon(icons[self._nav_keys[i]]))

    # ==================== 信号桥接 ====================

    def _bridge_signals(self):
        for page in self.pages:
            page.changed.connect(self.settings_changed.emit)
        self.hotkey_page.recording_changed.connect(self.recording_changed.emit)

    def refresh_pages(self):
        """从配置刷新全部页面显示（抑制变更广播）。

        实例常驻复用后，每次打开前同步外部对配置的修改
        （如截图/贴图会话写穿的画笔默认值），避免显示过期值。
        """
        for page in self.pages:
            page.load_from_config()