# pixocr/ui/ocr/left_panel.py
"""OCR 工具窗口 — 左侧面板：标题栏 + 文本编辑区 + 操作按钮 + 信息栏。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QPalette, QActionGroup
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QMenu,
)

from pixocr.core.ocr.model_registry import display_name, installed_names, is_latex_model
from pixocr.ui.app_icon import logo_pixmap
from pixocr.ui.styles import style

from pixocr.ui.ocr.base import (
    FixedTextEdit,
    LEFT_CONTENT_W, LINE_COUNT,
    LAYOUT_OPTIONS, LAYOUT_LINE, LAYOUT_LAYOUT, LAYOUT_PARA, LAYOUT_RAW,
)

# 信息栏模型名最大宽度（px）：超出中段省略，避免挤压右侧耗时/统计
_MODEL_LABEL_MAX_W = 150


class LeftPanel(QWidget):
    """左侧面板：标题栏 + OCR 文本框 + 操作按钮行 + 信息栏。"""

    pin_clicked = Signal()
    scissors_clicked = Signal()
    copy_clicked = Signal()
    retry_clicked = Signal()
    model_selected = Signal(str)  # 选择其他模型时通知主窗口写配置并重新识别
    preview_clicked = Signal()    # 公式预览（仅公式识别模型时可见）
    history_clicked = Signal()
    image_clicked = Signal()
    translate_clicked = Signal()
    layout_mode_changed = Signal(str)  # 排版模式切换时通知主窗口保存配置

    def __init__(self, config=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._layout_mode = self._load_layout()
        self._preview_enabled = False  # 当前模型是否为公式识别模型
        self._result = None  # OcrResult 引用，由主窗口通过 set_result() 注入
        self.setFixedWidth(LEFT_CONTENT_W)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # ── 顶部栏 ──
        self._build_top_bar(lay)

        # ── OCR 文本框 ──
        self.ocr_text = FixedTextEdit("", lines=LINE_COUNT)
        self.ocr_text.setObjectName("ocrEdit")
        self.ocr_text.viewport().setAutoFillBackground(False)
        self.ocr_text.viewport().setPalette(QPalette(Qt.transparent))
        self.ocr_text.setPlaceholderText(self.tr("正在识别，请稍候…"))
        self.ocr_text.setContextMenuPolicy(Qt.CustomContextMenu)
        self.ocr_text.customContextMenuRequested.connect(self._show_layout_menu)
        ocr_box = QFrame()
        ocr_box.setObjectName("ocrBox")
        box_lay = QVBoxLayout(ocr_box)
        box_lay.setContentsMargins(0, 0, 0, 0)
        box_lay.setSpacing(0)
        box_lay.addWidget(self.ocr_text)
        lay.addWidget(ocr_box)

        # ── 操作按钮行 ──
        self._build_action_row(lay)

        # ── 信息栏 ──
        self._build_info_bar(lay)

        lay.addStretch(1)

    def _build_top_bar(self, parent_lay: QVBoxLayout):
        top = QHBoxLayout()
        top.setSpacing(6)

        # ── 左侧：软件 Logo + 软件名称（同剪贴板记录窗口） ──
        icon_lbl = QLabel()
        icon_lbl.setPixmap(logo_pixmap(16))
        icon_lbl.setFixedSize(16, 16)
        icon_lbl.setScaledContents(True)
        icon_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
        top.addWidget(icon_lbl)

        name_label = QLabel("PixOCR")
        name_label.setProperty("class", "panelTitle")
        name_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        name_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        top.addWidget(name_label)

        top.addStretch(1)

        # ── 右侧：置顶 + 截图识别 │ 最小化 + 关闭 ──
        self.pin_btn = QPushButton()
        self.pin_btn.setObjectName("ocrPinBtn")
        self.pin_btn.setFixedSize(24, 22)
        self.pin_btn.setToolTip(self.tr("置顶"))
        self.pin_btn.clicked.connect(self.pin_clicked)
        top.addWidget(self.pin_btn)
        scissors_btn = QPushButton()
        scissors_btn.setObjectName("ocrCutBtn")
        scissors_btn.setFixedSize(24, 22)
        scissors_btn.setToolTip(self.tr("截图识别"))
        scissors_btn.clicked.connect(self.scissors_clicked)
        top.addWidget(scissors_btn)

        top.addSpacing(2)
        sep = QFrame()
        sep.setObjectName("ocrTitleSep")
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Plain)
        sep.setFixedHeight(14)
        top.addWidget(sep)

        minimize_btn = QPushButton()
        minimize_btn.setObjectName("ocrMinBtn")
        minimize_btn.setFixedSize(24, 22)
        minimize_btn.setToolTip(self.tr("最小化"))
        minimize_btn.clicked.connect(lambda: self.window().showMinimized())
        top.addWidget(minimize_btn)
        close_btn = QPushButton()
        close_btn.setObjectName("ocrCloseBtn")
        close_btn.setFixedSize(24, 22)
        close_btn.setToolTip(self.tr("关闭"))
        close_btn.clicked.connect(lambda: self.window().close())
        top.addWidget(close_btn)

        parent_lay.addLayout(top)

    def _build_action_row(self, parent_lay: QVBoxLayout):
        self._action_row = QFrame()
        self._action_row.setObjectName("actionRow")
        row = QHBoxLayout(self._action_row)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(0)
        self.cp_btn = QPushButton()
        self.cp_btn.setObjectName("ocrCopyBtn")
        self.cp_btn.setFixedSize(24, 22)
        self.cp_btn.setToolTip(self.tr("复制"))
        self.cp_btn.clicked.connect(self.copy_clicked)
        row.addWidget(self.cp_btn)
        self.retry_btn = QPushButton()
        self.retry_btn.setObjectName("ocrRetryBtn")
        self.retry_btn.setFixedSize(24, 22)
        self.retry_btn.setToolTip(self.tr("重新识别"))
        self.retry_btn.clicked.connect(self.retry_clicked)
        row.addWidget(self.retry_btn)
        self.model_btn = QPushButton()
        self.model_btn.setObjectName("ocrModelBtn")
        self.model_btn.setFixedSize(24, 22)
        self.model_btn.setToolTip(self.tr("模型选项"))
        self.model_btn.clicked.connect(self._show_model_menu)
        row.addWidget(self.model_btn)
        row.addStretch(1)

        self.preview_btn = QPushButton()
        self.preview_btn.setObjectName("ocrPreviewBtn")
        self.preview_btn.setFixedSize(24, 22)
        self.preview_btn.setToolTip(self.tr("公式预览"))
        self.preview_btn.clicked.connect(self.preview_clicked)
        row.addWidget(self.preview_btn)

        self.hist_btn = QPushButton()
        self.hist_btn.setObjectName("ocrHistoryBtn")
        self.hist_btn.setFixedSize(24, 22)
        self.hist_btn.setToolTip(self.tr("历史"))
        self.hist_btn.clicked.connect(self.history_clicked)
        row.addWidget(self.hist_btn)

        self.img_btn = QPushButton()
        self.img_btn.setObjectName("ocrImageBtn")
        self.img_btn.setFixedSize(24, 22)
        self.img_btn.setToolTip(self.tr("原图"))
        self.img_btn.clicked.connect(self.image_clicked)
        row.addWidget(self.img_btn)

        self.tr_btn = QPushButton()
        self.tr_btn.setObjectName("ocrTranslateBtn")
        self.tr_btn.setFixedSize(24, 22)
        self.tr_btn.setToolTip(self.tr("翻译"))
        self.tr_btn.clicked.connect(self.translate_clicked)
        row.addWidget(self.tr_btn)

        parent_lay.addWidget(self._action_row)

    def _build_info_bar(self, parent_lay: QVBoxLayout):
        info_bar = QHBoxLayout()
        info_bar.setContentsMargins(2, 0, 2, 0)
        info_bar.setSpacing(6)
        # 左侧：当前模型名（原耗时位置）
        self.model_label = QLabel("")
        self.model_label.setProperty("class", "infoText")
        info_bar.addWidget(self.model_label)
        info_bar.addStretch(1)
        # 右侧：耗时 │ 行数/字符数（耗时移到统计左侧，两者以竖线分隔）
        self.time_label = QLabel(self.tr("耗时：--"))
        self.time_label.setProperty("class", "infoText")
        info_bar.addWidget(self.time_label)
        sep = QFrame()
        sep.setObjectName("ocrInfoSep")
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Plain)
        sep.setFixedHeight(12)
        info_bar.addWidget(sep)
        self.stats_label = QLabel("")
        self.stats_label.setProperty("class", "infoText")
        self.stats_label.setAlignment(Qt.AlignRight)
        info_bar.addWidget(self.stats_label)
        parent_lay.addLayout(info_bar)

    # ── 当前模型名（信息栏左侧） ────────────
    def update_model_label(self):
        """按当前配置的识别模型刷新信息栏左侧模型名（超长时中段省略）。"""
        name = self._current_model()
        fm = self.model_label.fontMetrics()
        text = fm.elidedText(name, Qt.ElideMiddle, _MODEL_LABEL_MAX_W)
        self.model_label.setText(text)
        # 悬浮提示补全：显示注册表中文描述名（与 id 不同时才有信息量）
        self.model_label.setToolTip(
            display_name(name) if name and display_name(name) != name else "")

    # ── 排版模式（编辑区右键菜单） ────────────
    def set_result(self, result):
        """主窗口识别完成后调用，注入 OCR 结果引用。"""
        self._result = result

    @property
    def layout_mode(self) -> str:
        return self._layout_mode

    def _load_layout(self) -> str:
        val = ""
        if self._config is not None:
            val = str(self._config.get("ocr/layout") or "")
        valid = set(LAYOUT_OPTIONS)
        return val if val in valid else LAYOUT_PARA

    def _show_layout_menu(self, pos):
        menu = QMenu(self)
        menu.setStyleSheet(style.get_component("ocr_menu"))
        group = QActionGroup(menu)
        group.setExclusive(True)
        labels = {
            LAYOUT_LINE: self.tr("按行排版"),
            LAYOUT_LAYOUT: self.tr("版式排版（多栏）"),
            LAYOUT_PARA: self.tr("段落排版"),
            LAYOUT_RAW: self.tr("原始结果"),
        }
        for key in LAYOUT_OPTIONS:
            act = menu.addAction(labels[key])
            act.setCheckable(True)
            act.setChecked(key == self._layout_mode)
            act.triggered.connect(
                lambda _=False, k=key: self._apply_layout(k))
        menu.exec(self.ocr_text.viewport().mapToGlobal(pos))

    def _apply_layout(self, mode: str):
        if mode == self._layout_mode:
            return
        self._layout_mode = mode
        self.layout_mode_changed.emit(mode)
        if self._result is not None and self._result.items:
            self.ocr_text.setPlainText(self._result.as_text(mode))

    # ── 公式预览按钮显隐（当前模型为公式识别模型时可见） ────────────
    @property
    def preview_enabled(self) -> bool:
        """当前模型是否为公式识别模型（按钮显隐状态）。"""
        return self._preview_enabled

    def update_preview_visibility(self):
        """按当前配置的识别模型刷新「公式预览」按钮显隐。"""
        name = self._current_model()
        self._preview_enabled = bool(name) and is_latex_model(name)
        self.preview_btn.setVisible(self._preview_enabled)

    # ── 模型选项（重新识别按钮右侧） ────────────
    def _current_model(self) -> str:
        """当前使用的模型 id（配置缺失时返回空，菜单中不勾选任何项）。"""
        return getattr(self._config, "ocr_model", "") \
            if self._config is not None else ""

    def _build_model_menu(self) -> QMenu:
        """构建已下载模型选择菜单（当前模型打勾，互斥勾选）。"""
        menu = QMenu(self)
        menu.setStyleSheet(style.get_component("ocr_menu"))
        try:
            installed = sorted(installed_names())
        except Exception:  # noqa: BLE001 注册表异常时按空列表展示
            installed = []
        if not installed:
            hint = menu.addAction(self.tr("暂无已下载模型"))
            hint.setEnabled(False)
            return menu
        current = self._current_model()
        group = QActionGroup(menu)
        group.setExclusive(True)
        for name in installed:
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(name == current)
            act.triggered.connect(
                lambda _=False, n=name: self._apply_model(n))
        return menu

    def _show_model_menu(self):
        menu = self._build_model_menu()
        menu.exec(self.model_btn.mapToGlobal(QPoint(0, self.model_btn.height())))

    def _apply_model(self, name: str):
        if name == self._current_model():
            return
        self.model_selected.emit(name)
