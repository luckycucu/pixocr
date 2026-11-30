# pixocr/ui/styles/light.py
"""浅色外观主题：全部组件 QSS 汇总。

key = 组件名（供 style.get(style_name, component) 使用）；
COLORS = 主题色板，供运行时动态样式（禁用态/色板按钮等）引用。

设计基调（主流浅色风格）：
    面板 #FFFFFF / 边框 #E5E7EB、#D9D9D9 / 悬停 #F2F3F5 /
    主文字 #1F2329、次文字 #86909C；强调色沿用 #4096FF（选中）、#00A8FF（焦点）。
中性图标使用黑色 #3C3C43（resources/black）；选中态切换白色图标保持蓝底白图标；
撤销/重做等语义色图标（灰/蓝/红/黄）与深色主题共用，不随主题变化。
"""
import pixocr.resources_rc  # noqa: F401  注册 Qt 资源（QSS 内 url(":/resources/icon/...") 依赖）

# ── 设置面板左侧导航项图标路径（图标名 → 资源路径，便于扩展） ──
NAV_ICONS: dict[str, str] = {
    "nav_system": ":/resources/icon/black/nav_system.svg",
    "nav_hotkey": ":/resources/icon/black/nav_hotkey.svg",
    "nav_save": ":/resources/icon/black/nav_save.svg",
    "nav_capture": ":/resources/icon/black/nav_capture.svg",
    "nav_pin": ":/resources/icon/black/nav_pin.svg",
    "nav_ocr": ":/resources/icon/black/nav_ocr.svg",
    "nav_ocr_model": ":/resources/icon/black/nav_ocr_model.svg",
    "nav_translate": ":/resources/icon/black/ocr_translate.svg",
    "nav_clipboard": ":/resources/icon/black/nav_clipboard.svg",
    "setting_action_close": ":/resources/icon/black/setting_action_close.svg",
}

# 导航选中态图标（蓝底选中行用白色，与白字/白图标惯例一致）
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
# 中性形状图标用黑色；带语义色的图标（黄色画笔马克笔/彩色马赛克/蓝色标记）不随主题变化
TOOL_ICONS: dict[str, dict[str, str]] = {
    "shape": {
        "rect":     ":/resources/icon/black/tool_shape_rect.svg",
        "circle":   ":/resources/icon/black/tool_shape_circle.svg",
        "triangle": ":/resources/icon/black/tool_shape_triangle.svg",
        "diamond":  ":/resources/icon/black/tool_shape_diamond.svg",
    },
    "pen": {
        "pencil": ":/resources/icon/black/tool_pen_pencil.svg",
        "marker": ":/resources/icon/yellow/tool_pen_marker.svg",
    },
    "arrow": {
        "standard":  ":/resources/icon/black/tool_arrow_standard_arrow.svg",
        "solid":     ":/resources/icon/black/tool_arrow_solid_line.svg",
        "tapered":   ":/resources/icon/black/tool_arrow_tapered_arrow.svg",
        "fish_tail": ":/resources/icon/black/tool_arrow_fish_tail_arrow.svg",
        "v":         ":/resources/icon/black/tool_arrow_v_arrow.svg",
        "diamond":   ":/resources/icon/black/tool_arrow_diamond_arrow.svg",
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
# 中性图标用黑色；选中/激活态图标在 QSS 中切换
OCR_ICONS: dict[str, str] = {
    "ocrPinBtn":          ":/resources/icon/black/ocr_pin.svg",
    "ocrPinBtn_off":      ":/resources/icon/black/ocr_pin-off.svg",
    "ocrCutBtn":          ":/resources/icon/black/ocr_cut.svg",
    "ocrMinBtn":          ":/resources/icon/black/ocr_min.svg",
    "ocrCloseBtn":        ":/resources/icon/black/ocr_close.svg",
    "ocrCopyBtn":         ":/resources/icon/black/ocr_copy.svg",
    "ocrRetryBtn":        ":/resources/icon/black/ocr_retry.svg",
    "ocrHistoryBtn":      ":/resources/icon/black/ocr_history.svg",
    "ocrImageBtn":        ":/resources/icon/black/ocr_image.svg",
    "ocrPreviewBtn":      ":/resources/icon/black/ocr_preview.svg",
    "panelSaveBtn":       ":/resources/icon/black/ocr_save.svg",
    "ocrTranslateBtn":    ":/resources/icon/black/ocr_translate.svg",
    "ocrTransToBtn":      ":/resources/icon/black/ocr_trans_to.svg",
    "ocrChevronUp":       ":/resources/icon/black/ocr_chevron-up.svg",
    "ocrChevronDown":     ":/resources/icon/black/ocr_chevron-down.svg",
    "ocrTimeBtn":         ":/resources/icon/black/ocr_time.svg",
    "cardCopyBtn":        ":/resources/icon/black/ocr_copy.svg",
    "cardWriteBtn":       ":/resources/icon/black/ocr_write.svg",
    "ocrCopyCheck":       ":/resources/icon/blue/ocr_copy_check.svg",
    "ocrWriteCheck":      ":/resources/icon/blue/ocr_write_check.svg",
    "ocrPanelLeftClose":  ":/resources/icon/black/ocr_panel-left-close.svg",
}

# 按钮级 tooltip 规则（get_tooltip_qss）：Qt 怪癖——窗口/组件样式表内的
# QToolTip 规则不生效，须由带 tooltip 的组件自身 setStyleSheet 挂载
TOOLTIP_QSS = ("QToolTip{background-color:#FFFFFF;color:#1D2129;"
               "border:1px solid #E5E7EB;font-size:12px;}")

STYLES: dict[str, str] = {
    # ── 编辑工具栏（截图态/贴图编辑态共用） ──────────────
    # 常规态黑色图标；选中态(:checked)切回白图标 → 蓝底白图标
    "edit_bar": """
    QWidget#editbarPanel {
        background-color: #F2F2F2;
        border: 1px solid #E5E7EB;
        border-radius: 0px;
    }
    QPushButton {
        background-color: transparent;
        color: #1F2329;
        border: none;
        border-radius: 4px;
        font-size: 15px;
    }
    QPushButton:hover {
        background-color: #F2F3F5;
    }
    QPushButton:checked {
        background-color: #4096FF;
    }
    QPushButton:checked:hover {
        background-color: #69B4FF;
    }
    QPushButton[tool="shape"] {
        border-image: url(":/resources/icon/black/tool_shape.svg");
    }
    QPushButton[tool="shape"]:checked {
        border-image: url(":/resources/icon/white/tool_shape.svg");
    }
    QPushButton[tool="arrow"] {
        border-image: url(":/resources/icon/black/tool_arrow.svg");
    }
    QPushButton[tool="arrow"]:checked {
        border-image: url(":/resources/icon/white/tool_arrow.svg");
    }
    QPushButton[tool="pen"] {
        border-image: url(":/resources/icon/black/tool_pen.svg");
    }
    QPushButton[tool="pen"]:checked {
        border-image: url(":/resources/icon/white/tool_pen.svg");
    }
    QPushButton[tool="text"] {
        border-image: url(":/resources/icon/black/tool_text.svg");
    }
    QPushButton[tool="text"]:checked {
        border-image: url(":/resources/icon/white/tool_text.svg");
    }
    QPushButton[tool="marker"] {
        border-image: url(":/resources/icon/black/tool_marker.svg");
    }
    QPushButton[tool="marker"]:checked {
        border-image: url(":/resources/icon/white/tool_marker.svg");
    }
    QPushButton[tool="mosaic"] {
        border-image: url(":/resources/icon/black/tool_mosaic.svg");
    }
    QPushButton[tool="mosaic"]:checked {
        border-image: url(":/resources/icon/white/tool_mosaic.svg");
    }
    QPushButton[tool="eraser"] {
        border-image: url(":/resources/icon/black/tool_eraser.svg");
    }
    QPushButton[tool="eraser"]:checked {
        border-image: url(":/resources/icon/white/tool_eraser.svg");
    }
    QPushButton[action="magnifier"] {
        border-image: url(":/resources/icon/black/action_eyedropper.svg");
    }
    QPushButton[action="magnifier"]:checked {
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
        border-image: url(":/resources/icon/black/action_save.svg");
    }
    QPushButton[action="save"][done="true"] {
        border-image: url(":/resources/icon/blue/action_save_done.svg");
    }
    QPushButton[action="copy"] {
        border-image: url(":/resources/icon/black/action_copy.svg");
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
        border-image: url(":/resources/icon/black/tool_ocr.svg");
    }
    QPushButton[action="exit"] {
        border-image: url(":/resources/icon/black/action_exit.svg");
    }
    QPushButton[action="exit"]:hover {
        border-image: url(":/resources/icon/red/action_exit.svg");
    }
""",

    # ── 编辑栏内分割线（QFrame VLine，用 color 绘制） ─────
    "editbar_separator": """
    color: #D9D9D9;
""",

    # ── 工具设置栏 ──────────────────────────────────────
    "tool_settings": """
    QWidget#toolSettingsPanel {
        background-color: #F2F2F2;
        border: 1px solid #E5E7EB;
        border-radius: 0px;
    }
    QPushButton {
        background-color: transparent;
        color: #1F2329;
        border: none;
        border-radius: 4px;
        font-size: 15px;
    }
    QPushButton:hover {
        background-color: #F2F3F5;
    }
    QPushButton:checked {
        background-color: #4096FF;
    }
    QPushButton:checked:hover {
        background-color: #69B4FF;
    }
    QPushButton#dropdownBtn {
        background-color: #F5F6F8;
        font-size: 12px;
        text-align: left;
        padding-left: 6px;
    }
    QPushButton#dropdownBtn:hover {
        background-color: #EDEFF2;
    }
    QPushButton[attr="bold"] {
        border-image: url(":/resources/icon/black/tool_bold.svg");
    }
    QPushButton[attr="bold"]:checked {
        border-image: url(":/resources/icon/white/tool_bold.svg");
    }
    QPushButton[attr="italic"] {
        border-image: url(":/resources/icon/black/tool_italic.svg");
    }
    QPushButton[attr="italic"]:checked {
        border-image: url(":/resources/icon/white/tool_italic.svg");
    }
    QPushButton[attr="fill"] {
        border-image: url(":/resources/icon/black/tool_fill.svg");
    }
    QPushButton[attr="fill"]:checked {
        border-image: url(":/resources/icon/white/tool_fill.svg");
    }
    QPushButton[attr="screen"] {
        border-image: url(":/resources/icon/black/action_fullscreen.svg");
    }
    QPushButton[attr="screen"]:checked {
        border-image: url(":/resources/icon/white/action_fullscreen.svg");
    }
    QCheckBox {
        color: #1F2329;
        font-size: 12px;
        spacing: 4px;
    }
    QCheckBox::indicator {
        width: 14px;
        height: 14px;
        border: 1px solid #C9CDD4;
        border-radius: 3px;
        background-color: #FFFFFF;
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
        color: #1F2329;
        font-size: 12px;
    }
""",

    # ── 工具设置下拉列表 ────────────────────────────────
    # 选中项淡蓝底 + 深色内容（图标为语义彩图或黑色，均保持可读）
    "tool_dropdown": """
    QListWidget {
        background-color: #FFFFFF;
        color: #1F2329;
        border: 1px solid #E5E7EB;
        border-radius: 6px;
        font-size: 12px;
        outline: none;
    }
    QListWidget::item {
        height: 24px;
        padding-left: 0px;
    }
    QListWidget::item:hover {
        background-color: #F2F3F5;
    }
    QListWidget::item:selected {
        background-color: #BAE0FF;
        color: #1F2329;
    }
""",

    # 圆圈样式等蓝色图标下拉使用；浅色主题下与 tool_dropdown 一致
    # （选中底色本就是浅蓝 #BAE0FF）
    "tool_dropdown_light_selected": """
    QListWidget {
        background-color: #FFFFFF;
        color: #1F2329;
        border: 1px solid #E5E7EB;
        border-radius: 6px;
        font-size: 12px;
        outline: none;
    }
    QListWidget::item {
        height: 24px;
        padding-left: 0px;
    }
    QListWidget::item:hover {
        background-color: #F2F3F5;
    }
    QListWidget::item:selected {
        background-color: #BAE0FF;
        color: #1F2329;
    }
""",

    # ── 工具设置栏内分隔线（QWidget 竖条） ────────────────
    "separator": """
    background-color: #D9D9D9;
""",

    # ── 橡皮擦「清空」按钮 ───────────────────────────────
    "clear_all_button": """
    QPushButton {
        border: none;
        border-radius: 4px;
        background-image: url(":/resources/icon/black/tool_trash.svg");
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
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QLabel {
    color: #4E5969;
    font-size: 14px;
}

/* ===== 顶部标题栏 ===== */
QFrame#headerBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E5E7EB;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
}
QLabel#headerIcon {
    font-size: 14px;
    color: #00A8FF;
}
QLabel#headerTitle {
    color: #1D2129;
    font-size: 13px;
    font-weight: 600;
}
QToolButton#btnClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #86909C;
    padding: 0px;
    margin: 2px;
}
QToolButton#btnClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}

/* ===== 分区标题 ===== */
QLabel#sectionTitle {
    color: #1D2129;
    font-size: 16px;
    font-weight: 600;
    background-color: #F2F3F5;
    border-radius: 6px;
    padding: 7px 12px;
}
QFrame#sectionLine {
    background-color: #E5E7EB;
    border: none;
}

/* ===== 单位标签 ===== */
QLabel#unitLabel {
    color: #86909C;
    font-size: 14px;
}

/* ===== 系统页「关于」分组 ===== */
QLabel#aboutSectionTitle {
    color: #1D2129;
    font-size: 14px;
    font-weight: 600;
}
QFrame#aboutCard {
    background-color: #F7F8FA;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
}
QLabel#aboutName {
    color: #1D2129;
    font-size: 15px;
    font-weight: 600;
}
QLabel#aboutSummary {
    color: #86909C;
    font-size: 12px;
}
QLabel#aboutKey {
    color: #86909C;
    font-size: 13px;
}
QLabel#aboutValue {
    color: #1D2129;
    font-size: 13px;
}
QLabel#aboutLicense {
    color: #4096FF;
    background-color: #E8F3FF;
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
    color: #4096FF;
    font-size: 13px;
    text-align: left;
}
QPushButton#aboutLink:hover {
    background-color: transparent;
    color: #00A8FF;
}
QPushButton#aboutLink:pressed {
    background-color: transparent;
    color: #1D7BE0;
}

/* 反馈引导行：平时弱调，悬停变强调色 */
QPushButton#aboutTip {
    background-color: transparent;
    border: none;
    border-radius: 0;
    padding: 0;
    margin: 0;
    color: #86909C;
    font-size: 12px;
    text-align: left;
}
QPushButton#aboutTip:hover {
    background-color: transparent;
    color: #00A8FF;
}
QPushButton#aboutTip:pressed {
    background-color: transparent;
    color: #1D7BE0;
}

/* ===== 右侧内容区 ===== */
QStackedWidget {
    background-color: #FFFFFF;
    border-bottom-right-radius: 10px;
}

/* ===== 左侧导航 ===== */
QListWidget#navList {
    background-color: #FFFFFF;
    border: none;
    border-right: 1px solid #E5E7EB;
    border-bottom-left-radius: 10px;
    outline: 0;
    padding: 10px 0;
}
QListWidget#navList::item {
    color: #4E5969;
    border-radius: 6px;
    padding: 4px 10px;
    margin: 2px 8px;
    font-size: 14px;
}
QListWidget#navList::item:hover {
    background-color: #F2F3F5;
    color: #1D2129;
}
QListWidget#navList::item:selected {
    background-color: #5897FB;
    color: #FFFFFF;
}

/* ===== 输入控件 ===== */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #FFFFFF;
    border: 1px solid #D9D9D9;
    border-radius: 6px;
    padding: 6px 10px;
    color: #1D2129;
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
    border-color: #A9AEB8;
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
    image: url(":/resources/icon/black/arrow_down.svg");
    width: 12px;
    height: 8px;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 6px;
    color: #1D2129;
    selection-background-color: #00A8FF;
    selection-color: #FFFFFF;
    outline: 0;
    padding: 4px;
}
QComboBox QAbstractItemView::item:hover {
    background-color: #F2F3F5;
    color: #1D2129;
}

QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {
    background-color: transparent;
    border: none;
    color: #1D2129;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background-color: #F2F3F5;
    border: none;
    width: 22px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    border-left: 1px solid #E5E7EB;
    border-top-right-radius: 6px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    border-left: 1px solid #E5E7EB;
    border-bottom-right-radius: 6px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #E5E6EB;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url(":/resources/icon/black/arrow_up.svg");
    width: 12px;
    height: 8px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url(":/resources/icon/black/arrow_down.svg");
    width: 12px;
    height: 8px;
}

/* ===== 复选框 ===== */
QCheckBox {
    color: #1D2129;
    spacing: 8px;
    font-size: 14px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #C9CDD4;
    border-radius: 3px;
    background-color: #FFFFFF;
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
    color: #B0B6BF;
}

/* ===== 按钮 ===== */
QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #D9D9D9;
    border-radius: 6px;
    padding: 6px 18px;
    color: #1D2129;
    font-size: 14px;
}
QPushButton:hover {
    background-color: #F7F8FA;
}
QPushButton:pressed {
    background-color: #F2F3F5;
}

QPushButton#btnResetPage {
    padding: 5px 22px;
    background-color: #F7F8FA;
    border: 1px solid #D9D9D9;
    border-radius: 6px;
    color: #4E5969;
    font-size: 13px;
}
QPushButton#btnResetPage:hover {
    background-color: #F2F3F5;
    color: #1D2129;
}
QPushButton#btnResetPage:pressed {
    background-color: #EFF0F2;
}

QToolButton#btnClearHotkey {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #86909C;
    padding: 0 10px;
    font-size: 15px;
}
QToolButton#btnClearHotkey:hover {
    background-color: #E81123;
    color: #FFFFFF;
}


QFrame[class="providerRow"] {
    background-color: #F7F8FA;
    border: 1px solid #E5E7EB;
    border-radius: 6px;
}
QFrame[class="providerRow"] QLabel#providerName {
    color: #1F2329;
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
    background-color: #EEF1F5;
    color: #86909C;
}
QFrame[class="providerRow"] QLabel#modelBadge[state="installed"] {
    background-color: #E6F7EF;
    color: #1FB26D;
}
QFrame[class="providerRow"] QLabel#modelBadge[state="current"] {
    background-color: #E8F3FF;
    color: #00A8FF;
}
QFrame[class="providerRow"] QLabel#modelBadge[state="downloading"] {
    background-color: #FFF3E5;
    color: #FF8800;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"] {
    color: #F53F3F;
    border-color: #FDCDCD;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"]:hover {
    background-color: #FFECE8;
    border-color: #F53F3F;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"]:pressed {
    background-color: #FFD9D4;
}
QFrame[class="providerRow"] QPushButton#modelBtn[kind="danger"]:disabled {
    color: #C9CDD4;
    border-color: #E5E7EB;
}

QLineEdit[recording="true"] {
    border-color: #00A8FF;
    background-color: #E8F3FF;
}

QToolTip {
    background-color: #FFFFFF;
    color: #1D2129;
    border: 1px solid #E5E7EB;
    padding: 4px 8px;
    font-size: 14px;
}
""",

    # ── OCR模型页：模型信息弹窗（浅色） ─────────────────
    "model_info_dialog": """
QDialog#modelInfoDialog { background: transparent; }
QFrame#infoRoot {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QLabel#infoTitle {
    color: #1D2129;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#infoClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #86909C;
    padding: 0px;
    margin: 2px;
}
QToolButton#infoClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QFrame#infoHeader {
    background-color: #F5F8FF;
    border: 1px solid #DCE8FF;
    border-radius: 8px;
}
QLabel#infoName {
    color: #1D2129;
    font-size: 16px;
    font-weight: 600;
}
QLabel#infoNameZh { color: #86909C; font-size: 12px; }
QLabel#infoStatus {
    font-size: 12px;
    padding: 2px 10px;
    border-radius: 9px;
    background-color: #EEF1F5;
    color: #86909C;
}
QLabel#infoStatus[state="installed"] {
    background-color: #E6F7EF;
    color: #1FB26D;
}
QLabel#infoStatus[state="current"] {
    background-color: #E8F3FF;
    color: #00A8FF;
}
QLabel#infoStatus[state="missing"] {
    background-color: #F2F3F5;
    color: #86909C;
}
QFrame#infoCard {
    background-color: #F7F8FA;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
}
QLabel#infoSection {
    color: #1D2129;
    font-size: 13px;
    font-weight: 600;
}
QLabel#infoKey { color: #86909C; font-size: 12px; }
QLabel#infoValue { color: #1F2329; font-size: 12px; }
QLabel#infoChip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 8px;
    background-color: #EEF1F5;
    color: #86909C;
}
QLabel#infoChip[on="true"] {
    background-color: #E6F7EF;
    color: #1FB26D;
}
QLabel#infoChip[on="false"] {
    background-color: #EEF1F5;
    color: #A9AEB8;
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
QScrollBar::handle:vertical { background: #D9D9D9; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #BFBFBF; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 通用弹窗：确认 / 通知 / 错误（浅色） ─────────────
    "message_dialog": """
QDialog#messageDialog { background: transparent; }
QFrame#msgRoot {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QLabel#msgTitle {
    color: #1D2129;
    font-size: 14px;
    font-weight: 600;
}
QLabel#msgTitle[state="error"] {
    color: #F53F3F;
}
QToolButton#msgClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #86909C;
    padding: 0px;
    margin: 2px;
}
QToolButton#msgClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QLabel#msgText {
    color: #1F2329;
    font-size: 13px;
}
QPlainTextEdit#msgErrorText {
    background-color: #F7F8FA;
    border: 1px solid #E5E7EB;
    border-radius: 6px;
    padding: 6px;
    color: #1F2329;
    font-size: 12px;
    selection-background-color: #B8DFFF;
    selection-color: #1D2129;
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
    background-color: #FFFFFF;
    color: #1D2129;
    border: 1px solid #D9D9D9;
    border-radius: 6px;
    padding: 6px 18px;
    font-size: 13px;
}
QPushButton#msgSecondary:hover, QPushButton#msgCopy:hover {
    background-color: #F2F3F5;
    border-color: #C9CDD4;
}
QPushButton#msgSecondary:pressed, QPushButton#msgCopy:pressed {
    background-color: #E5E6EB;
}
QPushButton#msgCopy:disabled {
    color: #86909C;
    background-color: #F7F8FA;
    border-color: #E5E7EB;
}
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #D9D9D9; border-radius: 4px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #BFBFBF; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 翻译页：添加/编辑服务弹窗（浅色） ───────────────
    # 布局与「模型信息」弹窗一致：标题栏 + 头部卡片 + 分组信息卡；
    # 输入控件沿用 settings_dialog 级联样式，此处仅补充弹窗专属规则
    "translate_provider_dialog": """
QDialog#translateProviderDialog { background: transparent; }
QFrame#infoRoot {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QLabel#infoTitle {
    color: #1D2129;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#infoClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #86909C;
    padding: 0px;
    margin: 2px;
}
QToolButton#infoClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QFrame#infoHeader {
    background-color: #F5F8FF;
    border: 1px solid #DCE8FF;
    border-radius: 8px;
}
QLabel#infoHeaderIcon {
    background-color: #FFFFFF;
    border: 1px solid #DCE8FF;
    border-radius: 8px;
}
QFrame#infoCard {
    background-color: #F7F8FA;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
}
QLabel#infoSection {
    color: #1D2129;
    font-size: 13px;
    font-weight: 600;
}
QLabel#infoKey { color: #86909C; font-size: 12px; }
QLabel#infoError { color: #F53F3F; font-size: 12px; }
QLineEdit[invalid="true"], QComboBox[invalid="true"], QSpinBox[invalid="true"] {
    border-color: #F53F3F;
}
QLineEdit[invalid="true"]:focus, QSpinBox[invalid="true"]:focus {
    border-color: #F53F3F;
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
QScrollBar::handle:vertical { background: #D9D9D9; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #BFBFBF; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 设置页滚动区 ────────────────────────────────────
    "scroll_area": """
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #D9D9D9; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #BFBFBF; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""",

    # ── 文件名变量规则弹窗（保存页） ────────────────────
    "save_rules_dialog": """
QDialog#saveRulesDialog { background: transparent; }
QFrame#infoRoot {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QLabel#infoTitle {
    color: #1D2129;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#infoClose {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #86909C;
    padding: 0px;
    margin: 2px;
}
QToolButton#infoClose:hover {
    background-color: #E81123;
    color: #FFFFFF;
}
QFrame#infoCard {
    background-color: #F7F8FA;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
}
QLabel#infoIntro { color: #1D2129; font-size: 13px; font-weight: 600; }
QLabel#infoVarName { color: #00A8FF; font-size: 12px; font-weight: 600; }
QLabel#infoVarDesc { color: #4E5969; font-size: 12px; }
QFrame#infoExampleBox {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 6px;
}
QLabel#infoExampleText { color: #1F2329; font-size: 12px; }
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
    background-color: #FFFFFF;
    color: #1F2329;
    border: 1px solid #E5E7EB;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 5px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #00A8FF;
    color: #FFFFFF;
}
QMenu::separator {
    height: 1px;
    background: #E5E7EB;
    margin: 4px 8px;
}
""",

    # ── 贴图右键菜单 ────────────────────────────────────
    "pin_menu": """
QMenu {
    background-color: #FFFFFF;
    color: #1F2329;
    border: 1px solid #E5E7EB;
    padding: 4px;
}
QMenu::item {
    padding: 6px 20px 6px 10px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #00A8FF;
    color: #FFFFFF;
}
QMenu::item:disabled {
    color: #B0B6BF;
}
QMenu::separator {
    height: 1px;
    background: #E5E7EB;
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
    color: #1F2329; font-size: 12px;
""",
    "widget_value": """
    color: #1F2329; font-size: 12px; background: #F2F3F5;
    border: 1px solid #D9D9D9; border-radius: 3px; padding: 2px 6px;
""",

    # ── OCR 工具窗口（浅色主题） ────────────────────────
    "ocr_dialog": """
QWidget{color:#333;font-family:"PingFang SC","Microsoft YaHei","Segoe UI Emoji",sans-serif;}
QFrame#mainCard{background:#f4f4f4;border-radius:10px;}
QFrame#actionRow{background:#e6e6ee;border-radius:6px;}
QFrame#ocrTitleSep{color:#d0d0d0;margin:4px 0;}
QFrame#ocrInfoSep{color:#d0d0d0;margin:3px 0;}
QPushButton{background:transparent;border:none;}
QPushButton[class="iconBtn"]{border-radius:4px;font-size:13px;}
QPushButton[class="iconBtn"]:hover{background:#e0e0e0;}
QPushButton[class="iconBtn"][pinned="true"]{background:#4096FF;}
QPushButton#ocrPinBtn{image:url(":/resources/icon/black/ocr_pin.svg"); padding:4px;border-radius:4px;}
QPushButton#ocrPinBtn:hover{background:#e0e0e0;}
QPushButton#ocrPinBtn[pinned="true"]{image:url(":/resources/icon/white/ocr_pin.svg");background:#4096FF;}
QPushButton#ocrPinBtn[pinned="false"]{image:url(":/resources/icon/black/ocr_pin-off.svg");}
QPushButton#ocrCutBtn{image:url(":/resources/icon/black/ocr_cut.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCutBtn:hover{background:#e0e0e0;}
QPushButton#ocrMinBtn{image:url(":/resources/icon/black/ocr_min.svg");padding:4px;border-radius:4px;}
QPushButton#ocrMinBtn:hover{background:#e0e0e0;}
QPushButton#ocrCloseBtn{image:url(":/resources/icon/black/ocr_close.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCloseBtn:hover{image:url(":/resources/icon/white/ocr_close.svg");background:#e81123;}
QPushButton#ocrCopyBtn{image:url(":/resources/icon/black/ocr_copy.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCopyBtn:hover{background:#e0e0e0;}
QPushButton#ocrRetryBtn{image:url(":/resources/icon/black/ocr_retry.svg");padding:4px;border-radius:4px;}
QPushButton#ocrRetryBtn:hover{background:#e0e0e0;}
QPushButton#ocrModelBtn{image:url(":/resources/icon/black/nav_ocr_model.svg");padding:4px;border-radius:4px;}
QPushButton#ocrModelBtn:hover{background:#e0e0e0;}
QPushButton#ocrHistoryBtn{image:url(":/resources/icon/black/ocr_history.svg");padding:4px;border-radius:4px;}
QPushButton#ocrHistoryBtn:hover{background:#e0e0e0;}
QPushButton#ocrHistoryBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#ocrImageBtn{image:url(":/resources/icon/black/ocr_image.svg");padding:4px;border-radius:4px;}
QPushButton#ocrImageBtn:hover{background:#e0e0e0;}
QPushButton#ocrImageBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#ocrPreviewBtn{image:url(":/resources/icon/black/ocr_preview.svg");padding:4px;border-radius:4px;}
QPushButton#ocrPreviewBtn:hover{background:#e0e0e0;}
QPushButton#ocrPreviewBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#ocrTranslateBtn{image:url(":/resources/icon/black/ocr_translate.svg");padding:4px;border-radius:4px;}
QPushButton#ocrTranslateBtn:hover{background:#e0e0e0;}
QPushButton#ocrTranslateBtn[active="true"]{image:url(":/resources/icon/white/ocr_panel-left-close.svg");background:#4096FF;}
QPushButton#cardWriteBtn{image:url(":/resources/icon/black/ocr_write.svg");padding:4px;border-radius:4px;}
QPushButton#cardWriteBtn:hover{background:#d0d0d0;}
QPushButton#cardCopyBtn{image:url(":/resources/icon/black/ocr_copy.svg");padding:4px;border-radius:4px;}
QPushButton#cardCopyBtn:hover{background:#d0d0d0;}
QPushButton#cardDeleteBtn{image:url(":/resources/icon/black/ocr_delete.svg");padding:4px;border-radius:4px;}
QPushButton#cardDeleteBtn:hover{image:url(":/resources/icon/red/ocr_delete.svg");background:#fdecea;}
QPushButton#ocrChevronUp{image:url(":/resources/icon/black/ocr_chevron-up.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronUp:hover{background:#e0e0e0;}
QPushButton#ocrChevronDown{image:url(":/resources/icon/black/ocr_chevron-down.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronDown:hover{background:#e0e0e0;}
QPushButton#ocrTimeBtn{image:url(":/resources/icon/black/ocr_time.svg");padding:4px;border-radius:4px;}
QPushButton#ocrTimeBtn:hover{background:#e0e0e0;}
QPushButton[class="closeBtn"]{border-radius:4px;font-size:13px;color:#333;}
QPushButton[class="closeBtn"]:hover{background:#e81123;color:#fff;}
QPushButton#ocrTransToBtn{image:url(":/resources/icon/black/ocr_trans_to.svg");padding:4px;border-radius:4px;}
QPushButton[class="transBtn"]{background:#4096FF;color:#FFFFFF;border-radius:4px;padding:2px 12px;font-size:12px;}
QPushButton[class="transBtn"]:hover{background:#2f7fe8;}
QPushButton[class="transBtn"]:disabled{background:#a8c8f0;color:#f0f4fa;}
QTextEdit{background:#ffffff;border:none;border-radius:6px;font-size:13px;}
QFrame#ocrBox{background:#ffffff;border-radius:6px;}
QTextEdit#ocrEdit{background:transparent;border:none;}
QFrame[class="card"]{background:#ececec;border:1px solid #c6c6c6;border-radius:8px;}
QFrame[class="cardHead"]{background:#e2e2e2;
    border-top-left-radius:7px;border-top-right-radius:7px;}
QLabel[class="cardName"]{font-size:12px;font-weight:600;color:#444;}
QLabel[class="comboChev"]{color:#666;font-size:11px;}
QFrame[class="shotTitleBar"]{background:#e2e2e2;border-radius:6px;margin-bottom:4px;}
QLabel[class="shotTitleText"]{font-size:12px;font-weight:600;color:#444;}
QPushButton#panelSaveBtn{image:url(":/resources/icon/black/ocr_save.svg");padding:4px;border-radius:4px;}
QPushButton#panelSaveBtn:hover{background:#d0d0d0;}
QLabel[class="latexHint"]{color:#888;font-size:12px;}
QLabel[class="panelTitle"]{font-size:13px;font-weight:700;color:#333;}
QLabel[class="infoText"]{font-size:11px;color:#888;font-weight:500;}
QComboBox{border:none;background:transparent;font-size:12px;}
QComboBox::down-arrow{width:0;height:0;}
QComboBox QAbstractItemView{background:#fafafa;border:1px solid #ddd;
    selection-background-color:#2f7fe8;selection-color:#fff;}
QScrollArea{background:transparent;border:none;}
QScrollBar:vertical{width:6px;background:transparent;}
QScrollBar::handle:vertical{background:#cfcfcf;border-radius:3px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QToolTip{background-color:#FFFFFF;color:#1D2129;border:1px solid #E5E7EB;font-size:12px;}
""",

    # ── 剪贴板记录窗口（固定白色底，与主题无关） ─────────
    "clipboard_dialog": """
QWidget{color:#333;font-family:"PingFang SC","Microsoft YaHei","Segoe UI Emoji",sans-serif;}
QFrame#mainCard{background:#ffffff;border-radius:10px;}
QPushButton{background:transparent;border:none;}
QPushButton[class="iconBtn"]{border-radius:4px;font-size:13px;}
QPushButton[class="iconBtn"]:hover{background:#f0f0f0;}
QPushButton#ocrMinBtn{image:url(":/resources/icon/black/ocr_min.svg");padding:4px;border-radius:4px;}
QPushButton#ocrMinBtn:hover{background:#e8eaed;}
QPushButton#ocrCloseBtn{image:url(":/resources/icon/black/ocr_close.svg");padding:4px;border-radius:4px;}
QPushButton#ocrCloseBtn:hover{image:url(":/resources/icon/white/ocr_close.svg");background:#e81123;}
QPushButton#ocrPinBtn{image:url(":/resources/icon/black/ocr_pin.svg");padding:4px;border-radius:4px;}
QPushButton#ocrPinBtn:hover{background:#e8eaed;}
QPushButton#ocrPinBtn[pinned="true"]{image:url(":/resources/icon/white/ocr_pin.svg");background:#4096FF;}
QPushButton#ocrPinBtn[pinned="false"]{image:url(":/resources/icon/black/ocr_pin-off.svg");}
QLineEdit#clipboardSearch{background:#f2f3f5;border:1px solid transparent;border-radius:6px;padding:5px 10px;font-size:12px;color:#333;selection-background-color:#4096FF;}
QLineEdit#clipboardSearch:focus{border:1px solid #4096FF;background:#ffffff;}
QPushButton#cardWriteBtn{image:url(":/resources/icon/black/ocr_write.svg");padding:4px;border-radius:4px;}
QPushButton#cardWriteBtn:hover{background:#d9dde3;}
QPushButton#cardCopyBtn{image:url(":/resources/icon/black/ocr_copy.svg");padding:4px;border-radius:4px;}
QPushButton#cardCopyBtn:hover{background:#d9dde3;}
QPushButton#cardDeleteBtn{image:url(":/resources/icon/black/ocr_delete.svg");padding:4px;border-radius:4px;}
QPushButton#cardDeleteBtn:hover{image:url(":/resources/icon/red/ocr_delete.svg");background:#fdecea;}
QPushButton#ocrChevronUp{image:url(":/resources/icon/black/ocr_chevron-up.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronUp:hover{background:#e8eaed;}
QPushButton#ocrChevronDown{image:url(":/resources/icon/black/ocr_chevron-down.svg");padding:4px;border-radius:4px;}
QPushButton#ocrChevronDown:hover{background:#e8eaed;}
QPushButton#ocrTimeBtn{image:url(":/resources/icon/black/ocr_time.svg");padding:4px;border-radius:4px;}
QPushButton#ocrTimeBtn:hover{background:#e8eaed;}
QFrame[class="card"]{background:#f7f8fa;border:1px solid #e5e7eb;border-radius:8px;}
QFrame[class="cardHead"]{background:#eef0f3;
    border-top-left-radius:7px;border-top-right-radius:7px;}
QLabel[class="cardName"]{font-size:12px;font-weight:600;color:#444;}
QTextEdit{background:transparent;border:none;border-radius:6px;font-size:13px;}
QLabel[class="panelTitle"]{font-size:13px;font-weight:400;color:#333;}
QLabel[class="infoText"]{font-size:11px;color:#888;font-weight:500;}
QScrollArea{background:transparent;border:none;}
QScrollBar:vertical{width:6px;background:transparent;}
QScrollBar::handle:vertical{background:#d0d0d0;border-radius:3px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QToolTip{background-color:#FFFFFF;color:#1D2129;border:1px solid #E5E7EB;font-size:12px;}
""",

    # ── OCR 排版模式右键菜单（浅色主题） ────────────────
    "ocr_menu": """
QMenu {
    background: #ffffff;
    border: 1px solid #dcdfe4;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 16px;
    border-radius: 4px;
    color: #333333;
    font-size: 13px;
}
QMenu::item:selected {
    background: #f0f5ff;
    color: #1f2329;
}
QMenu::item:disabled {
    color: #a8afb9;
}
QMenu::separator {
    height: 1px;
    background: #eceef1;
    margin: 4px 6px;
}
""",
    # ── 选区尺寸徽章（框选完成后左上角可编辑 宽×高） ──
    # 数字框用 QLineEdit：QWindows11Style 下 QSS 修饰的 QSpinBox 在截图
    # 遮罩窗口内不渲染文字字形（详见 widgets/size_badge.py 的 _PixelEdit）
    "size_badge": """
    QWidget#sizeBadge {
        background-color: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: 6px;
    }
    QWidget#sizeBadge QLineEdit {
        background-color: #F2F3F5;
        color: #1F2329;
        border: 1px solid transparent;
        border-radius: 3px;
        font-size: 12px;
    }
    QWidget#sizeBadge QLineEdit:focus {
        border: 1px solid #4096FF;
    }
    QWidget#sizeBadge QLabel {
        color: #86909C;
        font-size: 12px;
    }
""",
}

# ── 主题色板：供运行时动态样式引用（禁用态 / 色板按钮等） ──
COLORS: dict[str, str] = {
    # NumericWidget
    "text_enabled": "#1F2329",
    "text_disabled": "rgba(31, 35, 41, 100)",
    "value_bg": "#F2F3F5",
    "value_border": "#D9D9D9",
    "value_text_disabled": "rgb(201, 205, 212)",
    # ColorSettingWidget
    "swatch_hover_border": "#4E5969",
    "swatch_white_border": "#C9CDD4",
    "color_btn_border": "#4E5969",
    # PenWidthWidget
    "pen_dot": "#1D2129",
    "pen_text": "#4E5969",
}
