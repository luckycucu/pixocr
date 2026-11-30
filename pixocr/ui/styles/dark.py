# pixocr/ui/styles/dark.py
"""暗色外观主题：全部组件 QSS 汇总。

key = 组件名（供 style.get(style_name, component) 使用）；
COLORS = 主题色板，供运行时动态样式（禁用态/色板按钮等）引用。
"""
import pixocr.resources_rc  # noqa: F401  注册 Qt 资源（QSS 内 url(":/resources/icon/...") 依赖）

# ── 设置面板左侧导航项图标路径（图标名 → 资源路径，便于扩展） ──
NAV_ICONS: dict[str, str] = {
    "nav_system": ":/resources/icon/white/nav_system.svg",
    "nav_hotkey": ":/resources/icon/white/nav_hotkey.svg",
    "nav_save": ":/resources/icon/white/nav_save.svg",
    "nav_capture": ":/resources/icon/white/nav_capture.svg",
    "nav_pin": ":/resources/icon/white/nav_pin.svg",
    "nav_ocr": ":/resources/icon/white/nav_ocr.svg",
    "nav_ocr_model": ":/resources/icon/white/nav_ocr_model.svg",
    "nav_translate": ":/resources/icon/white/ocr_translate.svg",
    "nav_clipboard": ":/resources/icon/white/nav_clipboard.svg",
    "setting_action_close": ":/resources/icon/white/setting_action_close.svg",
}

# 导航选中态图标：深色主题常规态已为白色，选中态同样用白色
NAV_ICONS_SELECTED: dict[str, str] = {
    "nav_system": ":/resources/icon/white/nav_system.svg",
    "nav_hotkey": ":/resources/icon/white/nav_hotkey.svg",
    "nav_save": ":/resources/icon/white/nav_save.svg",
    "nav_capture": ":/resources/icon/white/nav_capture.svg",
    "nav_pin": ":/resources/icon/white/nav_pin.svg",
    "nav_ocr": ":/resources/icon/white/nav_ocr.svg",
    "nav_ocr_model": ":/resources/icon/white/nav_ocr_model.svg",
    "nav_translate": ":/resources/icon/white/ocr_translate.svg",
    "nav_clipboard": ":/resources/icon/white/nav_clipboard.svg",
}

# ── 工具设置栏图标路径（工具 → 样式键 → 资源路径，便于扩展） ──
# 其他多选项（箭头/画笔/马赛克/标记/字体等）后续各自添加一个子 dict 即可
TOOL_ICONS: dict[str, dict[str, str]] = {
    "shape": {
        "rect":     ":/resources/icon/white/tool_shape_rect.svg",
        "circle":   ":/resources/icon/white/tool_shape_circle.svg",
        "triangle": ":/resources/icon/white/tool_shape_triangle.svg",
        "diamond":  ":/resources/icon/white/tool_shape_diamond.svg",
    },
    "pen": {
        "pencil": ":/resources/icon/white/tool_pen_pencil.svg",
        "marker": ":/resources/icon/yellow/tool_pen_marker.svg",
    },
    "arrow": {
        "standard":  ":/resources/icon/white/tool_arrow_standard_arrow.svg",
        "solid":     ":/resources/icon/white/tool_arrow_solid_line.svg",
        "tapered":   ":/resources/icon/white/tool_arrow_tapered_arrow.svg",
        "fish_tail": ":/resources/icon/white/tool_arrow_fish_tail_arrow.svg",
        "v":         ":/resources/icon/white/tool_arrow_v_arrow.svg",
        "diamond":   ":/resources/icon/white/tool_arrow_diamond_arrow.svg",
    },
    "mosaic": {
        "original":  ":/resources/icon/yellow/tool_mosaic_color.svg",
        "grayscale": ":/resources/icon/gray/tool_mosaic_grayscale.svg",
    },
    "marker": {
        "hollow":        ":/resources/icon/blue/marker_1_hollow.svg",
        "filled":        ":/resources/icon/blue/marker_1_filled.svg",
        "semi_fill":     ":/resources/icon/blue/marker_1_semi_fill.svg",
        "double":        ":/resources/icon/blue/marker_1_double.svg",
        "dashed":        ":/resources/icon/blue/marker_1_dashed.svg",
        "dotted":        ":/resources/icon/blue/marker_1_dotted.svg",
        "badge":         ":/resources/icon/blue/marker_1_badge.svg",
        "shadow":        ":/resources/icon/blue/marker_1_shadow.svg",
        "hex_hollow":    ":/resources/icon/blue/marker_1_hex_hollow.svg",
        "hex_filled":    ":/resources/icon/blue/marker_1_hex_filled.svg",
        "dodeca_hollow": ":/resources/icon/blue/marker_1_dodeca_hollow.svg",
        "dodeca_filled": ":/resources/icon/blue/marker_1_dodeca_filled.svg",
        "star10_hollow": ":/resources/icon/blue/marker_1_star10_hollow.svg",
        "star10_filled": ":/resources/icon/blue/marker_1_star10_filled.svg",
    },
}

# ── OCR 窗口按钮图标路径（objectName → 资源路径） ────────
OCR_ICONS: dict[str, str] = {
    "ocrPinBtn":          ":/resources/icon/white/ocr_pin.svg",
    "ocrPinBtn_off":      ":/resources/icon/white/ocr_pin-off.svg",
    "ocrCutBtn":          ":/resources/icon/white/ocr_cut.svg",
    "ocrMinBtn":          ":/resources/icon/white/ocr_min.svg",
    "ocrCloseBtn":        ":/resources/icon/white/ocr_close.svg",
    "ocrCopyBtn":         ":/resources/icon/white/ocr_copy.svg",
    "ocrRetryBtn":        ":/resources/icon/white/ocr_retry.svg",
    "ocrHistoryBtn":      ":/resources/icon/white/ocr_history.svg",
    "ocrImageBtn":        ":/resources/icon/white/ocr_image.svg",
    "ocrPreviewBtn":      ":/resources/icon/white/ocr_preview.svg",
    "panelSaveBtn":       ":/resources/icon/white/ocr_save.svg",
    "ocrTranslateBtn":    ":/resources/icon/white/ocr_translate.svg",
    "ocrTransToBtn":      ":/resources/icon/white/ocr_trans_to.svg",
    "ocrChevronUp":       ":/resources/icon/white/ocr_chevron-up.svg",
    "ocrChevronDown":     ":/resources/icon/white/ocr_chevron-down.svg",
    "ocrTimeBtn":         ":/resources/icon/white/ocr_time.svg",
    "cardCopyBtn":        ":/resources/icon/white/ocr_copy.svg",
    "cardWriteBtn":       ":/resources/icon/white/ocr_write.svg",
    "ocrCopyCheck":       ":/resources/icon/blue/ocr_copy_check.svg",
    "ocrWriteCheck":      ":/resources/icon/blue/ocr_write_check.svg",
    "ocrPanelLeftClose":  ":/resources/icon/white/ocr_panel-left-close.svg",
}

# 按钮级 tooltip 规则（get_tooltip_qss）：Qt 怪癖——窗口/组件样式表内的
# QToolTip 规则不生效，须由带 tooltip 的组件自身 setStyleSheet 挂载
TOOLTIP_QSS = ("QToolTip{background-color:#0F0F0F;color:#E8EAED;"
               "border:1px solid #282828;font-size:12px;}")

STYLES: dict[str, str] = {
    # ── 编辑工具栏（截图态/贴图编辑态共用） ──────────────
    "edit_bar": """
    QWidget#editbarPanel {
        background-color: #141414;
        border: 1px solid #282828;
        border-radius: 0px;
    }
    QPushButton {
        background-color: transparent;
        color: white;
        border: none;
        border-radius: 4px;
        font-size: 15px;
    }
    QPushButton:hover {
        background-color: #2D2E2E;
    }
    QPushButton:checked {
        background-color: #4096FF;
    }
    QPushButton:checked:hover {
        background-color: #69B4FF;
    }
    QPushButton[tool="shape"] {
        border-image: url(":/resources/icon/white/tool_shape.svg");
    }
    QPushButton[tool="arrow"] {
        border-image: url(":/resources/icon/white/tool_arrow.svg");
    }
    QPushButton[tool="pen"] {
        border-image: url(":/resources/icon/white/tool_pen.svg");
    }
    QPushButton[tool="text"] {
        border-image: url(":/resources/icon/white/tool_text.svg");
    }
    QPushButton[tool="marker"] {
        border-image: url(":/resources/icon/white/tool_marker.svg");
    }
    QPushButton[tool="mosaic"] {
        border-image: url(":/resources/icon/white/tool_mosaic.svg");
    }
    QPushButton[tool="eraser"] {
        border-image: url(":/resources/icon/white/tool_eraser.svg");
    }
    QPushButton[action="magnifier"] {
        border-image: url(":/resources/icon/white/action_eyedropper.svg");
    }
    QPushButton[action="undo"] {
        border-image: url(":/resources/icon/gray/action_undo.svg");
    }
    QPushButton[action="undo"][available="true"] {
        border-image: url(":/resources/icon/blue/action_undo.svg");
    }
    QPushButton[action="redo"] {
        border-image: url(":/resources/icon/gray/action_redo.svg");
    }
    QPushButton[action="redo"][available="true"] {
        border-image: url(":/resources/icon/blue/action_redo.svg");
    }
    QPushButton[action="save"] {
        border-image: url(":/resources/icon/white/action_save.svg");
    }
    QPushButton[action="save"][done="true"] {
        border-image: url(":/resources/icon/blue/action_save_done.svg");
    }
    QPushButton[action="copy"] {
        border-image: url(":/resources/icon/white/action_copy.svg");
    }
    QPushButton[action="copy"][done="true"] {
        border-image: url(":/resources/icon/blue/action_copy_done.svg");
    }
    QPushButton[action="pin"] {
        border-image: url(":/resources/icon/blue/action_pin.svg");
    }
    QPushButton[action="pin"][mode="check"] {
        border-image: url(":/resources/icon/blue/action_check.svg");
    }
    QPushButton[action="ocr"] {
        border-image: url(":/resources/icon/white/tool_ocr.svg");
    }
    QPushButton[action="exit"] {
        border-image: url(":/resources/icon/white/action_exit.svg");
    }
    QPushButton[action="exit"]:hover {
        border-image: url(":/resources/icon/red/action_exit.svg");
    }
""",

    # ── 编辑栏内分割线（QFrame VLine，用 color 绘制） ─────
    "editbar_separator": """
    color: #666;
""",

    # ── 工具设置栏 ──────────────────────────────────────
    "tool_settings": """
    QWidget#toolSettingsPanel {
        background-color: #141414;
        border: 1px solid #282828;
        border-radius: 0px;
    }
    QPushButton {
        background-color: transparent;
        color: white;
        border: none;
        border-radius: 4px;
        font-size: 15px;
    }
    QPushButton:hover {
        background-color: #2D2E2E;
    }
    QPushButton:checked {
        background-color: #4096FF;
    }
    QPushButton:checked:hover {
        background-color: #69B4FF;
    }
    QPushButton#dropdownBtn {
        background-color: #1E1E1E;
        font-size: 12px;
        text-align: left;
        padding-left: 6px;
    }
    QPushButton#dropdownBtn:hover {
        background-color: #2D2E2E;
    }
    QPushButton[attr="bold"] {
        border-image: url(":/resources/icon/white/tool_bold.svg");
    }
    QPushButton[attr="italic"] {
        border-image: url(":/resources/icon/white/tool_italic.svg");
    }
    QPushButton[attr="fill"] {
        border-image: url(":/resources/icon/white/tool_fill.svg");
    }
    QPushButton[attr="screen"] {
        border-image: url(":/resources/icon/white/action_fullscreen.svg");
    }
    QCheckBox {
        color: white;
        font-size: 12px;
        spacing: 4px;
    }
    QCheckBox::indicator {
        width: 14px;
        height: 14px;
        border: 1px solid #3C3C3C;
        border-radius: 3px;
        background-color: #151515;
    }
    QCheckBox::indicator:hover {
        border-color: #00A8FF;
    }
    QCheckBox::indicator:checked {
        background-color: #00A8FF;
        border-color: #00A8FF;
        image: url(":/resources/icon/white/check.svg");
    }
    QLabel {
        color: white;
        font-size: 12px;
    }
""",

    # ── 工具设置下拉列表 ────────────────────────────────
    "tool_dropdown": """
    QListWidget {
        background-color: #141414;
        color: white;
        border: 1px solid #282828;
        border-radius: 6px;
        font-size: 12px;
        outline: none;
    }
    QListWidget::item {
        height: 24px;
        padding-left: 0px;
    }
    QListWidget::item:hover {
        background-color: #2D2E2E;
    }
    QListWidget::item:selected {
        background-color: #00A8FF;
    }
""",

    # ── 工具设置下拉列表（浅蓝选中底） ──────────────────
    # 供圆圈样式等蓝色图标下拉使用：选中底色用浅蓝 #BAE0FF，
    # 避免默认 #00A8FF 选中底与蓝色图标混色导致图标不可见
    "tool_dropdown_light_selected": """
    QListWidget {
        background-color: #141414;
        color: white;
        border: 1px solid #282828;
        border-radius: 6px;
        font-size: 12px;
        outline: none;
    }
    QListWidget::item {
        height: 24px;
        padding-left: 0px;
    }
    QListWidget::item:hover {
        background-color: #2D2E2E;
    }
    QListWidget::item:selected {
        background-color: #BAE0FF;
        color: #1F2329;
    }
""",

    # ── 工具设置栏内分隔线（QWidget 竖条） ────────────────
    "separator": """
    background-color: #666;
""",

    # ── 橡皮擦「清空」按钮 ───────────────────────────────
    "clear_all_button": """
    QPushButton {
        border: none;
        border-radius: 4px;
        background-image: url(":/resources/icon/white/tool_trash.svg");
        background-repeat: no-repeat;
        background-position: center;
    }
    QPushButton:hover {
        background-image: url(":/resources/icon/red/tool_trash.svg");
    }
""",

    # ── 设置对话框（整窗） ───────────────────────────────
    "settings_dialog": """
QFrame#rootFrame {
    background-color: #0B0B0B;
    border: 1px solid #282828;
    border-radius: 10px;
}
QLabel {
    color: #C9CDD3;
    font-size: 14px;
}

/* ===== 顶部标题栏 ===== */
QFrame#headerBar {
    background-color: #0B0B0B;
    border-bottom: 1px solid #282828;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
}
QLabel#headerIcon {
    font-size: 14px;
    color: #00A8FF;
}
QLabel#headerTitle {
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 600;
}
QToolButton#btnClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #9AA0A8;
    padding: 0px;
    margin: 2px;
}
QToolButton#btnClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}

/* ===== 分区标题 ===== */
QLabel#sectionTitle {
    color: #FFFFFF;
    font-size: 16px;
    font-weight: 600;
    background-color: #1A1A1A;
    border-radius: 6px;
    padding: 7px 12px;
}
QFrame#sectionLine {
    background-color: #282828;
    border: none;
}

/* ===== 单位标签 ===== */
QLabel#unitLabel {
    color: #8A9099;
    font-size: 14px;
}

/* ===== 系统页「关于」分组 ===== */
QLabel#aboutSectionTitle {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
}
QFrame#aboutCard {
    background-color: #1A1A1A;
    border: 1px solid #282828;
    border-radius: 8px;
}
QLabel#aboutName {
    color: #FFFFFF;
    font-size: 15px;
    font-weight: 600;
}
QLabel#aboutSummary {
    color: #8A9099;
    font-size: 12px;
}
QLabel#aboutKey {
    color: #8A9099;
    font-size: 13px;
}
QLabel#aboutValue {
    color: #E8EAED;
    font-size: 13px;
}
QLabel#aboutLicense {
    color: #40A9FF;
    background-color: #1E2C3B;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 12px;
}
QPushButton#aboutLink {
    background-color: transparent;
    border: none;
    border-radius: 0;
    padding: 0;
    margin: 0;
    color: #00A8FF;
    font-size: 13px;
    text-align: left;
}
QPushButton#aboutLink:hover {
    background-color: transparent;
    color: #40A9FF;
}
QPushButton#aboutLink:pressed {
    background-color: transparent;
    color: #66BFFF;
}

/* 反馈引导行：平时弱调，悬停变强调色 */
QPushButton#aboutTip {
    background-color: transparent;
    border: none;
    border-radius: 0;
    padding: 0;
    margin: 0;
    color: #8A9099;
    font-size: 12px;
    text-align: left;
}
QPushButton#aboutTip:hover {
    background-color: transparent;
    color: #40A9FF;
}
QPushButton#aboutTip:pressed {
    background-color: transparent;
    color: #66BFFF;
}

/* ===== 右侧内容区 ===== */
QStackedWidget {
    background-color: #161616;
    border-bottom-right-radius: 10px;
}

/* ===== 左侧导航 ===== */
QListWidget#navList {
    background-color: #0B0B0B;
    border: none;
    border-right: 1px solid #282828;
    border-bottom-left-radius: 10px;
    outline: 0;
    padding: 10px 0;
}
QListWidget#navList::item {
    color: #B9BEC6;
    border-radius: 6px;
    padding: 4px 10px;
    margin: 2px 8px;
    font-size: 14px;
}
QListWidget#navList::item:hover {
    background-color: #2D2E2E;
    color: #FFFFFF;
}
QListWidget#navList::item:selected {
    background-color: #00A8FF;
    color: #FFFFFF;
}

/* ===== 输入控件 ===== */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #151515;
    border: 1px solid #2A2A2A;
    border-radius: 6px;
    padding: 6px 10px;
    color: #E8EAED;
    selection-background-color: #00A8FF;
    min-height: 18px;
}
QComboBox {
    font-size: 10.5pt;
}
QLineEdit, QSpinBox, QDoubleSpinBox {
    font-size: 14px;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: #3C3C3C;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #00A8FF;
}
/* 数值框限高与下拉框同高：QWindows11Style 的 QAbstractSpinBox sizeHint
   自带按钮区基高，内容比同 QSS 的 QComboBox 高 4px。QSS max-height 按内容盒
   语义生效（内容 20 + 上下 padding 12 + 边框 2 = 控件 34，与下拉框实测同高） */
QSpinBox, QDoubleSpinBox {
    max-height: 20px;
}

QComboBox::drop-down {
    border: none;
    width: 30px;
}
QComboBox::down-arrow {
    image: url(":/resources/icon/white/arrow_down.svg");
    width: 12px;
    height: 8px;
}
QComboBox QAbstractItemView {
    background-color: #0B0B0B;
    border: 1px solid #282828;
    border-radius: 6px;
    color: #E8EAED;
    selection-background-color: #00A8FF;
    selection-color: #FFFFFF;
    outline: 0;
    padding: 4px;
}
QComboBox QAbstractItemView::item:hover {
    background-color: #2D2E2E;
    color: #FFFFFF;
}

QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {
    background-color: transparent;
    border: none;
    color: #E8EAED;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background-color: #1E1E1E;
    border: none;
    width: 22px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    border-left: 1px solid #2A2A2A;
    border-top-right-radius: 6px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    border-left: 1px solid #2A2A2A;
    border-bottom-right-radius: 6px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #2D2E2E;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url(":/resources/icon/white/arrow_up.svg");
    width: 12px;
    height: 8px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url(":/resources/icon/white/arrow_down.svg");
    width: 12px;
    height: 8px;
}

/* ===== 复选框 ===== */
QCheckBox {
    color: #E8EAED;
    spacing: 8px;
    font-size: 14px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #3C3C3C;
    border-radius: 3px;
    background-color: #151515;
}
QCheckBox::indicator:hover {
    border-color: #00A8FF;
}
QCheckBox::indicator:checked {
    background-color: #00A8FF;
    border-color: #00A8FF;
    image: url(":/resources/icon/white/check.svg");
}
QCheckBox::indicator:checked:hover {
    background-color: #1FB2FF;
}
QCheckBox:disabled {
    color: #6A6F76;
}

/* ===== 按钮 ===== */
QPushButton {
    background-color: #1E1E1E;
    border: 1px solid #333333;
    border-radius: 6px;
    padding: 6px 18px;
    color: #E8EAED;
    font-size: 14px;
}
QPushButton:hover {
    background-color: #2D2E2E;
}
QPushButton:pressed {
    background-color: #161616;
}

QPushButton#btnResetPage {
    padding: 5px 22px;
    background-color: #161616;
    border: 1px solid #333333;
    border-radius: 6px;
    color: #C9CDD3;
    font-size: 13px;
}
QPushButton#btnResetPage:hover {
    background-color: #2D2E2E;
    color: #FFFFFF;
}
QPushButton#btnResetPage:pressed {
    background-color: #121212;
}

QToolButton#btnClearHotkey {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #8A9099;
    padding: 0 10px;
    font-size: 15px;
}
QToolButton#btnClearHotkey:hover {
    background-color: #E81123;
    color: #FFFFFF;
}


QFrame[class="providerRow"] {
    background-color: #1E1E1E;
    border: 1px solid #333333;
    border-radius: 6px;
}
QFrame[class="providerRow"] QLabel#providerName {
    color: #E8E8E8;
    font-size: 14px;
    font-weight: 600;
    background: transparent;
    border: none;
}
QFrame[class="providerRow"] QLabel#providerSub {
    color: #86909C;
    font-size: 12px;
    background: transparent;
    border: none;
}
QFrame[class="providerRow"] QPushButton {
    padding: 3px 12px;
    font-size: 12px;
}

QFrame[class="providerRow"] QPushButton#modelBtn {
    padding: 3px 8px;
    min-width: 0;
}

/* OCR模型页：状态徽标（未安装/已安装/使用中/下载中） */
QFrame[class="providerRow"] QLabel#modelBadge {
    font-size: 12px;
    padding: 2px 10px;
    border-radius: 9px;
    background-color: #1D2733;
    color: #86909C;
}
QFrame[class="providerRow"] QLabel#modelBadge[state="installed"] {
    background-color: #12301F;
    color: #34C98B;
}
QFrame[class="providerRow"] QLabel#modelBadge[state="current"] {
    background-color: #12314A;
    color: #4DB8FF;
}
QFrame[class="providerRow"] QLabel#modelBadge[state="downloading"] {
    background-color: #3A2A12;
    color: #FFA940;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"] {
    color: #F56C6C;
    border-color: #4A2B2B;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"]:hover {
    background-color: #3A2222;
    border-color: #F56C6C;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"]:pressed {
    background-color: #4A2626;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"]:disabled {
    color: #5A6068;
    border-color: #333333;
}

QLineEdit[recording="true"] {
    border-color: #00A8FF;
    background-color: #1E2A38;
}

QToolTip {
    background-color: #0F0F0F;
    color: #E8EAED;
    border: 1px solid #282828;
    padding: 4px 8px;
    font-size: 14px;
}
""",

    # ── OCR模型页：模型信息弹窗（深色） ─────────────────
    "model_info_dialog": """
QDialog#modelInfoDialog { background: transparent; }
QFrame#infoRoot {
    background-color: #1A1A1A;
    border: 1px solid #282828;
    border-radius: 10px;
}
QLabel#infoTitle {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#infoClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #8A9099;
    padding: 0px;
    margin: 2px;
}
QToolButton#infoClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QFrame#infoHeader {
    background-color: #12202E;
    border: 1px solid #1B3448;
    border-radius: 8px;
}
QLabel#infoName {
    color: #E8E8E8;
    font-size: 16px;
    font-weight: 600;
}
QLabel#infoNameZh { color: #86909C; font-size: 12px; }
QLabel#infoStatus {
    font-size: 12px;
    padding: 2px 10px;
    border-radius: 9px;
    background-color: #1D2733;
    color: #86909C;
}
QLabel#infoStatus[state="installed"] {
    background-color: #12301F;
    color: #34C98B;
}
QLabel#infoStatus[state="current"] {
    background-color: #12314A;
    color: #4DB8FF;
}
QLabel#infoStatus[state="missing"] {
    background-color: #1D2733;
    color: #86909C;
}
QFrame#infoCard {
    background-color: #1E1E1E;
    border: 1px solid #333333;
    border-radius: 8px;
}
QLabel#infoSection {
    color: #E8E8E8;
    font-size: 13px;
    font-weight: 600;
}
QLabel#infoKey { color: #86909C; font-size: 12px; }
QLabel#infoValue { color: #E8EAED; font-size: 12px; }
QLabel#infoChip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 8px;
    background-color: #1D2733;
    color: #86909C;
}
QLabel#infoChip[on="true"] {
    background-color: #12301F;
    color: #34C98B;
}
QLabel#infoChip[on="false"] {
    background-color: #1D2733;
    color: #5A6068;
}
QPushButton#infoBtn {
    background-color: #00A8FF;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 24px;
    font-size: 13px;
}
QPushButton#infoBtn:hover { background-color: #26B4FF; }
QPushButton#infoBtn:pressed { background-color: #0096E6; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #2D2E2E; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3A3A3A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 通用弹窗：确认 / 通知 / 错误（深色） ─────────────
    "message_dialog": """
QDialog#messageDialog { background: transparent; }
QFrame#msgRoot {
    background-color: #1A1A1A;
    border: 1px solid #282828;
    border-radius: 10px;
}
QLabel#msgTitle {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
}
QLabel#msgTitle[state="error"] {
    color: #FF5F57;
}
QToolButton#msgClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #8A9099;
    padding: 0px;
    margin: 2px;
}
QToolButton#msgClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QLabel#msgText {
    color: #E8EAED;
    font-size: 13px;
}
QPlainTextEdit#msgErrorText {
    background-color: #1E1E1E;
    border: 1px solid #333333;
    border-radius: 6px;
    padding: 6px;
    color: #E8EAED;
    font-size: 12px;
    selection-background-color: #12314A;
    selection-color: #FFFFFF;
}
QPushButton#msgPrimary {
    background-color: #00A8FF;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 20px;
    font-size: 13px;
}
QPushButton#msgPrimary:hover { background-color: #26B4FF; }
QPushButton#msgPrimary:pressed { background-color: #0096E6; }
QPushButton#msgPrimary[kind="danger"] {
    background-color: #F53F3F;
}
QPushButton#msgPrimary[kind="danger"]:hover { background-color: #F76560; }
QPushButton#msgPrimary[kind="danger"]:pressed { background-color: #CB2634; }
QPushButton#msgSecondary, QPushButton#msgCopy {
    background-color: #1A1A1A;
    color: #E8E8E8;
    border: 1px solid #3A3A3A;
    border-radius: 6px;
    padding: 6px 18px;
    font-size: 13px;
}
QPushButton#msgSecondary:hover, QPushButton#msgCopy:hover {
    background-color: #242424;
    border-color: #4A4A4A;
}
QPushButton#msgSecondary:pressed, QPushButton#msgCopy:pressed {
    background-color: #101010;
}
QPushButton#msgCopy:disabled {
    color: #8A9099;
    background-color: #1E1E1E;
    border-color: #333333;
}
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #2D2E2E; border-radius: 4px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #3A3A3A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 翻译页：添加/编辑服务弹窗（深色） ───────────────
    # 布局与「模型信息」弹窗一致：标题栏 + 头部卡片 + 分组信息卡；
    # 输入控件沿用 settings_dialog 级联样式，此处仅补充弹窗专属规则
    "translate_provider_dialog": """
QDialog#translateProviderDialog { background: transparent; }
QFrame#infoRoot {
    background-color: #1A1A1A;
    border: 1px solid #282828;
    border-radius: 10px;
}
QLabel#infoTitle {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#infoClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #8A9099;
    padding: 0px;
    margin: 2px;
}
QToolButton#infoClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QFrame#infoHeader {
    background-color: #12202E;
    border: 1px solid #1B3448;
    border-radius: 8px;
}
QLabel#infoHeaderIcon {
    background-color: #1A1A1A;
    border: 1px solid #1B3448;
    border-radius: 8px;
}
QFrame#infoCard {
    background-color: #1E1E1E;
    border: 1px solid #333333;
    border-radius: 8px;
}
QLabel#infoSection {
    color: #E8E8E8;
    font-size: 13px;
    font-weight: 600;
}
QLabel#infoKey { color: #86909C; font-size: 12px; }
QLabel#infoError { color: #FF5F57; font-size: 12px; }
QLineEdit[invalid="true"], QComboBox[invalid="true"], QSpinBox[invalid="true"] {
    border-color: #E5484D;
}
QLineEdit[invalid="true"]:focus, QSpinBox[invalid="true"]:focus {
    border-color: #E5484D;
}
QPushButton#infoBtn {
    background-color: #00A8FF;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 24px;
    font-size: 13px;
}
QPushButton#infoBtn:hover { background-color: #26B4FF; }
QPushButton#infoBtn:pressed { background-color: #0096E6; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #2D2E2E; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3A3A3A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 设置页滚动区 ────────────────────────────────────
    "scroll_area": """
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #2D2E2E; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3A3A3A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 文件名变量规则弹窗（保存页） ────────────────────
    "save_rules_dialog": """
QDialog#saveRulesDialog { background: transparent; }
QFrame#infoRoot {
    background-color: #1A1A1A;
    border: 1px solid #282828;
    border-radius: 10px;
}
QLabel#infoTitle {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#infoClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #8A9099;
    padding: 0px;
    margin: 2px;
}
QToolButton#infoClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QFrame#infoCard {
    background-color: #1E1E1E;
    border: 1px solid #333333;
    border-radius: 8px;
}
QLabel#infoIntro { color: #E8E8E8; font-size: 13px; font-weight: 600; }
QLabel#infoVarName { color: #4DB8FF; font-size: 12px; font-weight: 600; }
QLabel#infoVarDesc { color: #A9AEB8; font-size: 12px; }
QFrame#infoExampleBox {
    background-color: #141414;
    border: 1px solid #333333;
    border-radius: 6px;
}
QLabel#infoExampleText { color: #86909C; font-size: 12px; }
QPushButton#infoBtn {
    background-color: #00A8FF;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 6px 24px;
    font-size: 13px;
}
QPushButton#infoBtn:hover { background-color: #26B4FF; }
QPushButton#infoBtn:pressed { background-color: #0096E6; }
""",

    # ── 快捷键页小节标题 ─────────────────────────────────
    "hotkey_section": """
    font-size: 13px; padding: 3px 8px;
""",

    # ── 托盘菜单 ────────────────────────────────────────
    "tray_menu": """
QMenu {
    background-color: #0B0B0B;
    color: white;
    border: 1px solid #282828;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 5px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #00A8FF;
}
QMenu::separator {
    height: 1px;
    background: #282828;
    margin: 4px 8px;
}
""",

    # ── 贴图右键菜单 ────────────────────────────────────
    "pin_menu": """
QMenu {
    background-color: #141414;
    color: white;
    border: 1px solid #282828;
    padding: 4px;
}
QMenu::item {
    padding: 6px 20px 6px 10px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #00A8FF;
}
QMenu::item:disabled {
    color: #999;
}
QMenu::separator {
    height: 1px;
    background: #282828;
    margin: 4px 8px;
}
""",

    # ── QColorDialog 窄条样式 ───────────────────────────
    "color_dialog": """
QColorDialog QSpinBox {
    padding: 1px 0px;
}
QColorDialog QSpinBox::up-button,
QColorDialog QSpinBox::down-button {
    width: 0px;
    height: 0px;
    border: none;
    background: transparent;
}
QColorDialog QSpinBox::up-arrow,
QColorDialog QSpinBox::down-arrow {
    width: 0px;
    height: 0px;
}
""",

    # ── NumericWidget 标签 ──────────────────────────────
    "widget_label": """
    color: white; font-size: 12px;
""",
    "widget_value": """
    color: white; font-size: 12px; background: #1E1E1E;
    border: 1px solid #3C3C3C; border-radius: 3px; padding: 2px 6px;
""",

    # ── OCR 工具窗口（深色主题） ────────────────────────
    "ocr_dialog": """
QWidget{color:#FFFFFF;font-family:"PingFang SC","Microsoft YaHei","Segoe UI Emoji",sans-serif;}
QFrame#mainCard{background:#1A1A1A;border-radius:10px;}
QFrame#actionRow{background:#141414;border-radius:6px;}
QFrame#ocrTitleSep{color:#3a3a3a;margin:4px 0;}
QFrame#ocrInfoSep{color:#3a3a3a;margin:3px 0;}
QPushButton{background:transparent;border:none;}
QPushButton[class="iconBtn"]{border-radius:4px;font-size:13px;}
QPushButton[class="iconBtn"]:hover{background:#2D2E2E;}
QPushButton[class="iconBtn"][pinned="true"]{background:#4096FF;}
QPushButton#ocrPinBtn{image:url(":/resources/icon/white/ocr_pin.svg"); padding:4px;border-radius:4px;}
QPushButton#ocrPinBtn:hover{background:#2D2E2E;}
QPushButton#ocrPinBtn[pinned="true"]{background:#4096FF;}
QPushButton#ocrPinBtn[pinned="false"]{image:url(":/resources/icon/white/ocr_pin-off.svg");}
QPushButton#ocrCutBtn{image:url(":/resources/icon/white/ocr_cut.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCutBtn:hover{background:#2D2E2E;}
QPushButton#ocrMinBtn{image:url(":/resources/icon/white/ocr_min.svg");padding:4px;border-radius:4px;}
QPushButton#ocrMinBtn:hover{background:#2D2E2E;}
QPushButton#ocrCloseBtn{image:url(":/resources/icon/white/ocr_close.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCloseBtn:hover{background:#e81123;}
QPushButton#ocrCopyBtn{image:url(":/resources/icon/white/ocr_copy.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCopyBtn:hover{background:#2D2E2E;}
QPushButton#ocrRetryBtn{image:url(":/resources/icon/white/ocr_retry.svg");padding:4px;border-radius:4px;}
QPushButton#ocrRetryBtn:hover{background:#2D2E2E;}
QPushButton#ocrModelBtn{image:url(":/resources/icon/white/nav_ocr_model.svg");padding:4px;border-radius:4px;}
QPushButton#ocrModelBtn:hover{background:#2D2E2E;}
QPushButton#ocrHistoryBtn{image:url(":/resources/icon/white/ocr_history.svg");padding:4px;border-radius:4px;}
QPushButton#ocrHistoryBtn:hover{background:#2D2E2E;}
QPushButton#ocrHistoryBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#ocrImageBtn{image:url(":/resources/icon/white/ocr_image.svg");padding:4px;border-radius:4px;}
QPushButton#ocrImageBtn:hover{background:#2D2E2E;}
QPushButton#ocrImageBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#ocrPreviewBtn{image:url(":/resources/icon/white/ocr_preview.svg");padding:4px;border-radius:4px;}
QPushButton#ocrPreviewBtn:hover{background:#2D2E2E;}
QPushButton#ocrPreviewBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#ocrTranslateBtn{image:url(":/resources/icon/white/ocr_translate.svg");padding:4px;border-radius:4px;}
QPushButton#ocrTranslateBtn:hover{background:#2D2E2E;}
QPushButton#ocrTranslateBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#cardWriteBtn{image:url(":/resources/icon/white/ocr_write.svg");padding:4px;border-radius:4px;}
QPushButton#cardWriteBtn:hover{background:#2D2E2E;}
QPushButton#cardCopyBtn{image:url(":/resources/icon/white/ocr_copy.svg");padding:4px;border-radius:4px;}
QPushButton#cardCopyBtn:hover{background:#2D2E2E;}
QPushButton#cardDeleteBtn{image:url(":/resources/icon/white/ocr_delete.svg");padding:4px;border-radius:4px;}
QPushButton#cardDeleteBtn:hover{image:url(":/resources/icon/red/ocr_delete.svg");background:#2D2E2E;}
QPushButton#ocrChevronUp{image:url(":/resources/icon/white/ocr_chevron-up.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronUp:hover{background:#2D2E2E;}
QPushButton#ocrChevronDown{image:url(":/resources/icon/white/ocr_chevron-down.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronDown:hover{background:#2D2E2E;}
QPushButton#ocrTimeBtn{image:url(":/resources/icon/white/ocr_time.svg");padding:4px;border-radius:4px;}
QPushButton#ocrTimeBtn:hover{background:#2D2E2E;}
QPushButton[class="closeBtn"]{border-radius:4px;font-size:13px;color:#FFFFFF;}
QPushButton[class="closeBtn"]:hover{background:#e81123;color:#fff;}
QPushButton#ocrTransToBtn{image:url(":/resources/icon/white/ocr_trans_to.svg");padding:4px;border-radius:4px;}
QPushButton[class="transBtn"]{background:#4096FF;color:#FFFFFF;border-radius:4px;padding:2px 12px;font-size:12px;}
QPushButton[class="transBtn"]:hover{background:#2f7fe8;}
QPushButton[class="transBtn"]:disabled{background:#a8c8f0;color:#f0f4fa;}
QTextEdit{background:#141414;border:none;border-radius:6px;font-size:13px;color:#FFFFFF;}
QFrame#ocrBox{background:#141414;border-radius:6px;}
QTextEdit#ocrEdit{background:transparent;border:none;}
QFrame[class="card"]{background:#222222;border:1px solid #282828;border-radius:8px;}
QFrame[class="cardHead"]{background:#2A2A2A;
    border-top-left-radius:7px;border-top-right-radius:7px;}
QLabel[class="cardName"]{font-size:12px;font-weight:600;color:#FFFFFF;}
QLabel[class="comboChev"]{color:#888888;font-size:11px;}
QFrame[class="shotTitleBar"]{background:#2A2A2A;border-radius:6px;margin-bottom:4px;}
QLabel[class="shotTitleText"]{font-size:12px;font-weight:600;color:#FFFFFF;}
QPushButton#panelSaveBtn{image:url(":/resources/icon/white/ocr_save.svg");padding:4px;border-radius:4px;}
QPushButton#panelSaveBtn:hover{background:#3B3B3B;}
QLabel[class="latexHint"]{color:#888;font-size:12px;}
QLabel[class="panelTitle"]{font-size:13px;font-weight:700;color:#FFFFFF;}
QLabel[class="infoText"]{font-size:11px;color:#888888;font-weight:500;}
QComboBox{border:none;background:transparent;font-size:12px;}
QComboBox::down-arrow{width:0;height:0;}
QComboBox QAbstractItemView{background:#141414;border:1px solid #282828;
    selection-background-color:#00A8FF;selection-color:#fff;}
QScrollArea{background:transparent;border:none;}
QScrollBar:vertical{width:6px;background:transparent;}
QScrollBar::handle:vertical{background:#2D2E2E;border-radius:3px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QToolTip{background-color:#0F0F0F;color:#E8EAED;border:1px solid #282828;font-size:12px;}
""",

    # ── 剪贴板记录窗口（固定白色底，与主题无关） ─────────
    "clipboard_dialog": """
QWidget{color:#DCDCDC;font-family:"PingFang SC","Microsoft YaHei","Segoe UI Emoji",sans-serif;}
QFrame#mainCard{background:#1A1A1A;border-radius:10px;}
QPushButton{background:transparent;border:none;}
QPushButton[class="iconBtn"]{border-radius:4px;font-size:13px;}
QPushButton[class="iconBtn"]:hover{background:#2D2E2E;}
QPushButton#ocrMinBtn{image:url(":/resources/icon/white/ocr_min.svg");padding:4px;border-radius:4px;}
QPushButton#ocrMinBtn:hover{background:#2D2E2E;}
QPushButton#ocrCloseBtn{image:url(":/resources/icon/white/ocr_close.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCloseBtn:hover{background:#e81123;}
QPushButton#ocrPinBtn{image:url(":/resources/icon/white/ocr_pin.svg");padding:4px;border-radius:4px;}
QPushButton#ocrPinBtn:hover{background:#2D2E2E;}
QPushButton#ocrPinBtn[pinned="true"]{image:url(":/resources/icon/white/ocr_pin.svg");background:#4096FF;}
QPushButton#ocrPinBtn[pinned="false"]{image:url(":/resources/icon/white/ocr_pin-off.svg");}
QLineEdit#clipboardSearch{background:#141414;border:1px solid transparent;border-radius:6px;padding:5px 10px;font-size:12px;color:#DCDCDC;selection-background-color:#4096FF;}
QLineEdit#clipboardSearch:focus{border:1px solid #4096FF;background:#141414;}
QPushButton#cardWriteBtn{image:url(":/resources/icon/white/ocr_write.svg");padding:4px;border-radius:4px;}
QPushButton#cardWriteBtn:hover{background:#2D2E2E;}
QPushButton#cardCopyBtn{image:url(":/resources/icon/white/ocr_copy.svg");padding:4px;border-radius:4px;}
QPushButton#cardCopyBtn:hover{background:#2D2E2E;}
QPushButton#cardDeleteBtn{image:url(":/resources/icon/white/ocr_delete.svg");padding:4px;border-radius:4px;}
QPushButton#cardDeleteBtn:hover{image:url(":/resources/icon/red/ocr_delete.svg");background:#2D2E2E;}
QPushButton#ocrChevronUp{image:url(":/resources/icon/white/ocr_chevron-up.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronUp:hover{background:#2D2E2E;}
QPushButton#ocrChevronDown{image:url(":/resources/icon/white/ocr_chevron-down.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronDown:hover{background:#2D2E2E;}
QPushButton#ocrTimeBtn{image:url(":/resources/icon/white/ocr_time.svg");padding:4px;border-radius:4px;}
QPushButton#ocrTimeBtn:hover{background:#2D2E2E;}
QFrame[class="card"]{background:#222222;border:1px solid #282828;border-radius:8px;}
QFrame[class="cardHead"]{background:#2A2A2A;
    border-top-left-radius:7px;border-top-right-radius:7px;}
QLabel[class="cardName"]{font-size:12px;font-weight:600;color:#FFFFFF;}
QTextEdit{background:transparent;border:none;border-radius:6px;font-size:13px;color:#DCDCDC;}
QLabel[class="panelTitle"]{font-size:13px;font-weight:400;color:#FFFFFF;}
QLabel[class="infoText"]{font-size:11px;color:#888888;font-weight:500;}
QScrollArea{background:transparent;border:none;}
QScrollBar:vertical{width:6px;background:transparent;}
QScrollBar::handle:vertical{background:#2D2E2E;border-radius:3px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QToolTip{background-color:#0F0F0F;color:#E8EAED;border:1px solid #282828;font-size:12px;}
""",

    # ── OCR 排版模式右键菜单（深色主题） ────────────────
    "ocr_menu": """
QMenu {
    background: #141414;
    border: 1px solid #282828;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 16px;
    border-radius: 4px;
    color: #FFFFFF;
    font-size: 13px;
}
QMenu::item:selected {
    background: #00A8FF;
    color: #FFFFFF;
}
QMenu::item:disabled {
    color: #666666;
}
QMenu::separator {
    height: 1px;
    background: #282828;
    margin: 4px 6px;
}
""",
    # ── 选区尺寸徽章（框选完成后左上角可编辑 宽×高） ──
    # 数字框用 QLineEdit：QWindows11Style 下 QSS 修饰的 QSpinBox 在截图
    # 遮罩窗口内不渲染文字字形（详见 widgets/size_badge.py 的 _PixelEdit）
    "size_badge": """
    QWidget#sizeBadge {
        background-color: rgba(20, 20, 20, 240);
        border: 1px solid #282828;
        border-radius: 6px;
    }
    QWidget#sizeBadge QLineEdit {
        background-color: #1E1E1E;
        color: #FFFFFF;
        border: 1px solid transparent;
        border-radius: 3px;
        font-size: 12px;
    }
    QWidget#sizeBadge QLineEdit:focus {
        border: 1px solid #4096FF;
    }
    QWidget#sizeBadge QLabel {
        color: #DCDCDC;
        font-size: 12px;
    }
""",
}

# ── 主题色板：供运行时动态样式引用（禁用态 / 色板按钮） ──
COLORS: dict[str, str] = {
    # NumericWidget
    "text_enabled": "#FFFFFF",
    "text_disabled": "rgba(255, 255, 255, 120)",
    "value_bg": "#1E1E1E",
    "value_border": "#3C3C3C",
    "value_text_disabled": "rgb(100, 100, 100)",
    # ColorSettingWidget
    "swatch_hover_border": "white",
    "swatch_white_border": "#888888",
    "color_btn_border": "white",
    # PenWidthWidget
    "pen_dot": "#FFFFFF",
    "pen_text": "#DCDCDC",
}
