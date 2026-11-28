# pixocr/ui/widgets/edit_tool_settings_bar.py
"""
工具独立设置栏。
根据当前选中的绘制工具，显示对应的设置项。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel,
    QListWidget, QListWidgetItem,
)
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtCore import Qt, QPoint, QSize, QTimer, Signal, QCoreApplication

from pixocr.core.editing.tools.editor import DrawTool
from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_tool_icons
from pixocr.ui.widgets.pen_width_widget import PenWidthWidget
from pixocr.ui.widgets.numeric_widget import NumericWidget
from pixocr.ui.widgets.color_setting_widget import ColorSettingWidget
from pixocr.ui.widgets.color_block_button import ColorBlockButton
from pixocr.core.editing.tools.arrow import ArrowStyle, ArrowDrawer
from pixocr.core.editing.tools.shape import ShapeStyle
from pixocr.core.editing.tools.mosaic import MosaicStyle
from pixocr.core.editing.tools.marker import CircleType, NumberType, MarkerDrawer
from pixocr.core.editing.tools.pen import PenStyle
from pixocr.core.editing.edit_controller import (
    MARKER_RADIUS_MIN, MARKER_RADIUS_MAX,
    MARKER_STROKE_MIN, MARKER_STROKE_MAX,
    MARKER_PADDING_MIN, MARKER_PADDING_MAX,
    MARKER_START_MIN, MARKER_START_MAX,
)

if TYPE_CHECKING:
    from pixocr.core.editing.edit_host import EditHost

# ── 常量 ──────────────────────────────────────────
_BTN_SIZE   = 30
_BAR_HEIGHT = 40
_MARKER_BAR_HEIGHT = 78   # 标记设置栏两行面板高度
_OFFSET_Y   = 5

# 箭头样式常量 → 图标资源 key（英文，与 dark.TOOL_ICONS["arrow"] 对应）
_ARROW_ICON_KEYS: dict[str, str] = {
    ArrowDrawer.Style.STANDARD_ARROW:  "standard",
    ArrowDrawer.Style.SOLID_LINE:      "solid",
    ArrowDrawer.Style.TAPERED_ARROW:   "tapered",
    ArrowDrawer.Style.FISH_TAIL_ARROW: "fish_tail",
    ArrowDrawer.Style.V_ARROW:         "v",
    ArrowDrawer.Style.DIAMOND_ARROW:   "diamond",
}


def _create_bar_window(host: "EditHost", parent_to_host: bool) -> QWidget:
    """创建设置栏/下拉弹窗共用的根窗口。

    parent_to_host=True 时挂靠宿主（与其同 z 序组），否则独立置顶窗口。
    显示时不抢激活（避免贴图/遮罩失去活动状态导致快捷键失效）。
    """
    root = QWidget(host.host_widget() if parent_to_host else None)
    flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
    if not parent_to_host:
        flags |= Qt.WindowStaysOnTopHint
    root.setWindowFlags(flags)
    root.setAttribute(Qt.WA_TranslucentBackground)
    root.setAttribute(Qt.WA_ShowWithoutActivating)
    return root


def _place_bar(
    host: "EditHost", panel: QWidget,
    anchor: QWidget | None, anchor_btn: QPushButton | None,
) -> None:
    """将设置栏定位到锚点控件下方，越界时翻转/夹取到可视区域内。"""
    if getattr(host, "is_child_bars_local", False):
        screen_geo = host.canvas_rect_in_view()
    else:
        screen_geo = host.placement_bounds()
    panel.adjustSize()

    local = getattr(host, "is_child_bars_local", False)
    if anchor_btn is not None and anchor_btn.isVisible():
        if local:
            btn_x = anchor_btn.mapTo(host.host_widget(), QPoint(0, 0)).x()
        else:
            btn_x = anchor_btn.mapToGlobal(QPoint(0, 0)).x()
        x = max(btn_x, screen_geo.left())
        if x + panel.width() > screen_geo.right():
            x = screen_geo.right() - panel.width()
    elif anchor is not None:
        x = max(anchor.x(), screen_geo.left())
    else:
        x = screen_geo.left()

    if anchor is not None:
        y = anchor.y() + anchor.height() + _OFFSET_Y
        if y + panel.height() > screen_geo.bottom():
            y = anchor.y() - panel.height() - _OFFSET_Y
    else:
        y = screen_geo.top()

    panel.move(QPoint(x, y))


# ═══════════════════════════════════════════════════
#  EditToolSettingsBar
# ═══════════════════════════════════════════════════
class EditToolSettingsBar:
    """工具独立设置栏。"""

    def __init__(
        self,
        host: "EditHost",
        tool: DrawTool,
        *,
        attach_to_host: bool = True,
        parent_to_host: bool | None = None,
        anchor_widget: QWidget | None = None,
        anchor_btn: QPushButton | None = None,
        default_style=None,
        default_marker_size: int | None = None,
        default_text_bold: bool | None = None,
        default_text_italic: bool | None = None,
        default_font_family: str | None = None,
        default_font_size: int | None = None,
        default_pen_width: int | None = None,
        default_color: QColor | None = None,
    ) -> None:
        self._host = host
        self._attach_to_host = attach_to_host
        # 窗口挂靠：True=宿主 owned 窗口（与颜色对话框同 z 序组）；默认跟随 attach_to_host
        self._parent_to_host = (
            attach_to_host if parent_to_host is None else parent_to_host
        )
        self._tool = tool
        self._anchor: QWidget | None = anchor_widget
        self._anchor_btn: QPushButton | None = anchor_btn

        self._apply_defaults(
            default_style=default_style,
            default_marker_size=default_marker_size,
            default_text_bold=default_text_bold,
            default_text_italic=default_text_italic,
            default_font_family=default_font_family,
            default_font_size=default_font_size,
            default_pen_width=default_pen_width,
            default_color=default_color,
        )

        self._panel: QWidget | None = None
        self._dropdown: QWidget | None = None
        self._dropdown_owner: QPushButton | None = None

        # 控件引用
        self.btn_style: QPushButton | None = None
        self.btn_fill: QPushButton | None = None
        self.radius_widget: NumericWidget | None = None
        self.mosaic_size_widget: NumericWidget | None = None
        self.btn_text_bold: QPushButton | None = None
        self.btn_text_italic: QPushButton | None = None
        self.btn_font_family: QPushButton | None = None
        self.btn_font_size: QPushButton | None = None
        self.width_widget: PenWidthWidget | None = None
        self.color_widget: ColorSettingWidget | None = None
        self.btn_clear_all: QPushButton | None = None

        # 标记设置栏（独立控件引用）
        self.btn_circle_style: QPushButton | None = None
        self.btn_number_type: QPushButton | None = None
        self.btn_marker_font: QPushButton | None = None
        self.start_widget: NumericWidget | None = None
        self.current_label: QLabel | None = None
        self.marker_radius_widget: NumericWidget | None = None
        self.marker_stroke_widget: NumericWidget | None = None
        self.marker_padding_widget: NumericWidget | None = None
        self.marker_fill_color_btn: ColorBlockButton | None = None
        self.marker_border_color_btn: ColorBlockButton | None = None
        self.marker_text_color_btn: ColorBlockButton | None = None
        self.btn_marker_bold: QPushButton | None = None
        self.btn_marker_italic: QPushButton | None = None

    # ─────────────────────────────────────────────
    def _apply_defaults(self, **kwargs) -> None:
        ctrl = self._host.edit_ctrl
        text_mgr = ctrl.text_mgr
        tool = self._tool

        style = kwargs.get("default_style")
        if style is not None:
            if tool == DrawTool.SHAPE:
                ctrl.shape_style = style
            elif tool == DrawTool.ARROW:
                ctrl.arrow_style = style
            elif tool == DrawTool.PEN:
                ctrl.pen_style = style
            elif tool == DrawTool.MOSAIC:
                ctrl.mosaic_style = style
            elif tool == DrawTool.MARKER:
                ctrl.marker_circle_type = style

        if kwargs.get("default_marker_size") is not None and tool == DrawTool.MARKER:
            ctrl.marker_radius = kwargs["default_marker_size"]

        if kwargs.get("default_text_bold") is not None and tool == DrawTool.TEXT:
            text_mgr.set_bold(kwargs["default_text_bold"])

        if kwargs.get("default_text_italic") is not None and tool == DrawTool.TEXT:
            text_mgr.set_italic(kwargs["default_text_italic"])

        if kwargs.get("default_font_family") is not None and tool == DrawTool.TEXT:
            text_mgr.set_font_family(kwargs["default_font_family"])

        if kwargs.get("default_font_size") is not None and tool == DrawTool.TEXT:
            text_mgr.set_font_size(kwargs["default_font_size"])

        if kwargs.get("default_pen_width") is not None and tool in (
            DrawTool.SHAPE, DrawTool.ARROW, DrawTool.PEN
        ):
            ctrl.pen_width = kwargs["default_pen_width"]

        if kwargs.get("default_color") is not None and tool in (
            DrawTool.SHAPE, DrawTool.ARROW, DrawTool.PEN, DrawTool.TEXT, DrawTool.MARKER
        ):
            ctrl.current_color = kwargs["default_color"]

    # ─────────────────────────────────────────────
    @property
    def panel(self) -> QWidget | None:
        return self._panel

    @property
    def dropdown(self) -> QWidget | None:
        return self._dropdown

    @property
    def tool(self) -> DrawTool:
        return self._tool

    # ═════════════════════════════════════════════
    #  显示 / 隐藏 / 定位
    # ═════════════════════════════════════════════
    def show(self) -> None:
        if self._panel is not None:
            self.close_dropdown()
            self._panel.close()

        self._panel = self._build_panel()
        self._panel.show()
        self._position()
        self._panel.raise_()

    def hide(self) -> None:
        self.close_dropdown()
        if self._panel:
            self._panel.close()
            self._panel = None

    def set_anchor(self, widget: QWidget | None) -> None:
        self._anchor = widget

    def set_anchor_btn(self, btn: QPushButton | None) -> None:
        self._anchor_btn = btn

    def _position(self) -> None:
        if self._panel is None:
            return
        _place_bar(self._host, self._panel, self._anchor, self._anchor_btn)

    # ═══════════════════════════════════════════
    #  构建面板
    # ═══════════════════════════════════════════
    def _build_panel(self) -> QWidget:
        host = self._host
        tool = self._tool

        root = _create_bar_window(host, self._parent_to_host)
        root.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        root.setFixedHeight(_BAR_HEIGHT)

        outer_layout = QHBoxLayout(root)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        panel = QWidget(root)
        panel.setObjectName("toolSettingsPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        panel.setStyleSheet(style.get_component("tool_settings"))
        outer_layout.addWidget(panel)

        layout = QHBoxLayout(panel)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)

        if tool == DrawTool.SHAPE:
            self._build_shape_settings(panel, layout)
        elif tool == DrawTool.ARROW:
            self._build_arrow_settings(panel, layout)
        elif tool == DrawTool.PEN:
            self._build_pen_settings(panel, layout)
        elif tool == DrawTool.MOSAIC:
            self._build_mosaic_settings(panel, layout)
        elif tool == DrawTool.TEXT:
            self._build_text_settings(panel, layout)
        elif tool == DrawTool.MARKER:
            self._build_marker_settings(panel, layout)
        elif tool == DrawTool.ERASER:
            self._build_eraser_settings(panel, layout)

        # 标记设置栏为两行面板，加高
        if tool == DrawTool.MARKER:
            root.setFixedHeight(_MARKER_BAR_HEIGHT)

        host.install_event_filter(panel)
        return root

    # ── 形状设置 ──
    def _build_shape_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        ctrl = self._host.edit_ctrl

        self.btn_style = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","形状样式"), 64)
        self._update_style_button()
        self.btn_style.clicked.connect(self._show_style_dropdown)
        layout.addWidget(self.btn_style)

        self._add_separator(layout, panel)

        # 填充：二元设置项 → 图标切换按钮（选中=蓝底高亮，同加粗/斜体惯例）
        self.btn_fill = QPushButton(panel)
        self.btn_fill.setProperty("attr", "fill")
        self.btn_fill.setFixedSize(_BTN_SIZE, _BTN_SIZE)
        self.btn_fill.setCheckable(True)
        self.btn_fill.setChecked(ctrl.shape_filled)
        self.btn_fill.setToolTip(self._fill_tip(ctrl.shape_filled))
        self.btn_fill.toggled.connect(self._on_fill_toggled)
        self._host.install_event_filter(self.btn_fill)
        layout.addWidget(self.btn_fill)

        self._add_separator(layout, panel)

        self.radius_widget = NumericWidget(
            QCoreApplication.translate("EditToolSettingsBar","圆角"), ctrl.shape_radius,
            min_val=0, max_val=50, step=1,
            icon=style.neutral_icon_path("tool_corner"),
            tip_name=QCoreApplication.translate("EditToolSettingsBar","圆角大小"),
            parent=panel,
        )
        self.radius_widget.value_changed.connect(self._on_radius_changed)
        self.radius_widget.setEnabled(ShapeStyle.is_rect(ctrl.shape_style))
        self._host.install_event_filter(self.radius_widget)
        layout.addWidget(self.radius_widget)

        self._add_separator(layout, panel)

        self.width_widget = PenWidthWidget(ctrl.pen_width, panel)
        self.width_widget.width_changed.connect(self._on_width_changed)
        self._host.install_event_filter(self.width_widget)
        layout.addWidget(self.width_widget)

        self.color_widget = self._make_color_widget(panel)
        layout.addWidget(self.color_widget)

    # ── 箭头 ──
    def _build_arrow_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        ctrl = self._host.edit_ctrl

        self.btn_style = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","箭头类型"), 64)
        self._update_style_button()
        self.btn_style.clicked.connect(self._show_style_dropdown)
        layout.addWidget(self.btn_style)

        self._add_separator(layout, panel)

        self.width_widget = PenWidthWidget(ctrl.pen_width, panel)
        self.width_widget.width_changed.connect(self._on_width_changed)
        self._host.install_event_filter(self.width_widget)
        layout.addWidget(self.width_widget)

        self.color_widget = self._make_color_widget(panel)
        layout.addWidget(self.color_widget)

    # ── 画笔 ──
    def _build_pen_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        ctrl = self._host.edit_ctrl

        self.btn_style = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","画笔类型"), 64)
        self._update_style_button()
        self.btn_style.clicked.connect(self._show_style_dropdown)
        layout.addWidget(self.btn_style)

        self._add_separator(layout, panel)

        self.width_widget = PenWidthWidget(ctrl.pen_width, panel)
        self.width_widget.width_changed.connect(self._on_width_changed)
        self._host.install_event_filter(self.width_widget)
        layout.addWidget(self.width_widget)

        self.color_widget = self._make_color_widget(panel)
        layout.addWidget(self.color_widget)

    # ── 马赛克 ──
    def _build_mosaic_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        ctrl = self._host.edit_ctrl

        # 样式下拉：原色 / 黑白
        self.btn_style = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","马赛克样式"), 40, height=25)
        self._update_style_button()
        self.btn_style.clicked.connect(self._show_style_dropdown)
        layout.addWidget(self.btn_style)

        self._add_separator(layout, panel)

        # 大小：NumericWidget（2-24，步进2），与"圆角"同款控件
        self.mosaic_size_widget = NumericWidget(
            QCoreApplication.translate("EditToolSettingsBar","大小"), ctrl.mosaic_size,
            min_val=MosaicStyle.SIZE_MIN,
            max_val=MosaicStyle.SIZE_MAX,
            step=MosaicStyle.SIZE_STEP,
            icon=style.neutral_icon_path("tool_mosaic_size"),
            tip_name=QCoreApplication.translate("EditToolSettingsBar","马赛克块大小"),
            parent=panel,
        )
        self.mosaic_size_widget.value_changed.connect(self._on_mosaic_size_changed)
        self._host.install_event_filter(self.mosaic_size_widget)
        layout.addWidget(self.mosaic_size_widget)

    # ── 文字 ──
    def _build_text_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        text_mgr = self._host.edit_ctrl.text_mgr

        self.btn_text_bold = QPushButton(panel)
        self.btn_text_bold.setProperty("attr", "bold")
        self.btn_text_bold.setFixedSize(_BTN_SIZE, _BTN_SIZE)
        self.btn_text_bold.setCheckable(True)
        self.btn_text_bold.setChecked(text_mgr.bold)
        self._update_text_bold_button()
        self.btn_text_bold.clicked.connect(self._toggle_text_bold)
        self._host.install_event_filter(self.btn_text_bold)
        layout.addWidget(self.btn_text_bold)

        self.btn_text_italic = QPushButton(panel)
        self.btn_text_italic.setProperty("attr", "italic")
        self.btn_text_italic.setFixedSize(_BTN_SIZE, _BTN_SIZE)
        self.btn_text_italic.setCheckable(True)
        self.btn_text_italic.setChecked(text_mgr.italic)
        self._update_text_italic_button()
        self.btn_text_italic.clicked.connect(self._toggle_text_italic)
        self._host.install_event_filter(self.btn_text_italic)
        layout.addWidget(self.btn_text_italic)

        self.btn_font_family = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","文字字体"), 130)
        self._update_font_family_button()
        self.btn_font_family.clicked.connect(self._show_font_family_dropdown)
        layout.addWidget(self.btn_font_family)

        self.btn_font_size = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","文字大小"), 45)
        self.btn_font_size.setText(text_mgr.get_font_size_display())
        self.btn_font_size.clicked.connect(self._show_font_size_dropdown)
        layout.addWidget(self.btn_font_size)

        self.color_widget = self._make_color_widget(panel)
        layout.addWidget(self.color_widget)

    # ── 标记 ──
    def _build_marker_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        ctrl = self._host.edit_ctrl

        vbox = QVBoxLayout()
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(2)
        layout.addLayout(vbox)

        # ── 行1：当前编号 / 半径 / 圆圈样式 / 填充颜色 / 圆边颜色 / 数字颜色 / 粗体 / 斜体 ──
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(4)

        self.current_label = QLabel(str(ctrl.marker_display_number))
        self.current_label.setToolTip(QCoreApplication.translate("EditToolSettingsBar","当前编号"))
        self.current_label.setStyleSheet(
            "color:white;font-size:12px;"
            "padding:2px 8px;background:#3f94fb;border-radius:4px;"
        )
        self.current_label.setAlignment(Qt.AlignCenter)
        row1.addWidget(self.current_label, 0, Qt.AlignVCenter)

        self.marker_radius_widget = NumericWidget(
            QCoreApplication.translate("EditToolSettingsBar","半径"), ctrl.marker_radius,
            min_val=MARKER_RADIUS_MIN, max_val=MARKER_RADIUS_MAX, step=1,
            icon=style.neutral_icon_path("marker_radius"),
            tip_name=QCoreApplication.translate("EditToolSettingsBar","圆圈半径"),
            parent=panel,
        )
        self.marker_radius_widget.value_changed.connect(self._on_marker_radius_changed)
        self._host.install_event_filter(self.marker_radius_widget)
        row1.addWidget(self.marker_radius_widget)

        self.btn_circle_style = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","圆圈样式"), 42)
        self._update_circle_style_button()
        self.btn_circle_style.clicked.connect(self._show_circle_style_dropdown)
        row1.addWidget(self.btn_circle_style)

        self.marker_fill_color_btn = self._make_marker_color_btn(
            panel, ctrl.marker_fill_color, "",
            tooltip=QCoreApplication.translate("EditToolSettingsBar","填充色（点击弹出颜色选择器）"),
            icon=style.neutral_icon_path("marker_fill"),
            swatch_size=QSize(28, 28))
        self.marker_fill_color_btn.color_changed.connect(self._on_marker_fill_color_changed)
        row1.addWidget(self.marker_fill_color_btn, 0, Qt.AlignVCenter)

        self.marker_border_color_btn = self._make_marker_color_btn(
            panel, ctrl.marker_border_color, "",
            tooltip=QCoreApplication.translate("EditToolSettingsBar","圆边色（点击弹出颜色选择器）"),
            icon=style.neutral_icon_path("marker_border"),
            swatch_size=QSize(28, 28))
        self.marker_border_color_btn.color_changed.connect(self._on_marker_border_color_changed)
        row1.addWidget(self.marker_border_color_btn, 0, Qt.AlignVCenter)

        self.marker_text_color_btn = self._make_marker_color_btn(
            panel, ctrl.marker_text_color, "",
            tooltip=QCoreApplication.translate("EditToolSettingsBar","数字色（点击弹出颜色选择器）"),
            icon=style.neutral_icon_path("marker_number"),
            swatch_size=QSize(28, 28))
        self.marker_text_color_btn.color_changed.connect(self._on_marker_text_color_changed)
        row1.addWidget(self.marker_text_color_btn, 0, Qt.AlignVCenter)

        self.btn_marker_bold = QPushButton(panel)
        self.btn_marker_bold.setProperty("attr", "bold")
        self.btn_marker_bold.setFixedSize(_BTN_SIZE, _BTN_SIZE)
        self.btn_marker_bold.setCheckable(True)
        self.btn_marker_bold.setChecked(ctrl.marker_bold)
        self.btn_marker_bold.setToolTip(
            QCoreApplication.translate("EditToolSettingsBar","数字粗体（点击切换）") if not ctrl.marker_bold
            else QCoreApplication.translate("EditToolSettingsBar","数字粗体（点击切换为正）")
        )
        self.btn_marker_bold.clicked.connect(self._on_marker_bold_toggled)
        self._host.install_event_filter(self.btn_marker_bold)
        row1.addWidget(self.btn_marker_bold)

        self.btn_marker_italic = QPushButton(panel)
        self.btn_marker_italic.setProperty("attr", "italic")
        self.btn_marker_italic.setFixedSize(_BTN_SIZE, _BTN_SIZE)
        self.btn_marker_italic.setCheckable(True)
        self.btn_marker_italic.setChecked(ctrl.marker_italic)
        self.btn_marker_italic.setToolTip(
            QCoreApplication.translate("EditToolSettingsBar","数字斜体（点击切换）") if not ctrl.marker_italic
            else QCoreApplication.translate("EditToolSettingsBar","数字斜体（点击切换为正）")
        )
        self.btn_marker_italic.clicked.connect(self._on_marker_italic_toggled)
        self._host.install_event_filter(self.btn_marker_italic)
        row1.addWidget(self.btn_marker_italic)

        vbox.addLayout(row1)

        # ── 行2：数字类型 / 起始 / 描边 / 内距 / 数字字体 ──
        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(4)

        self.btn_number_type = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","数字类型"), 64)
        self._update_number_type_button()
        self.btn_number_type.clicked.connect(self._show_number_type_dropdown)
        row2.addWidget(self.btn_number_type)

        self.start_widget = NumericWidget(
            QCoreApplication.translate("EditToolSettingsBar","起始"), ctrl.marker_start_value,
            min_val=MARKER_START_MIN, max_val=MARKER_START_MAX, step=1,
            icon=style.neutral_icon_path("marker_start"),
            tip_name=QCoreApplication.translate("EditToolSettingsBar","起始数字"),
            parent=panel,
        )
        self.start_widget.value_changed.connect(self._on_marker_start_changed)
        self._host.install_event_filter(self.start_widget)
        row2.addWidget(self.start_widget)

        self.marker_stroke_widget = NumericWidget(
            QCoreApplication.translate("EditToolSettingsBar","描边"), ctrl.marker_stroke_width,
            min_val=MARKER_STROKE_MIN, max_val=MARKER_STROKE_MAX, step=1,
            icon=style.neutral_icon_path("marker_stroke"),
            tip_name=QCoreApplication.translate("EditToolSettingsBar","圆圈描边粗细"),
            parent=panel,
        )
        self.marker_stroke_widget.value_changed.connect(self._on_marker_stroke_changed)
        self._host.install_event_filter(self.marker_stroke_widget)
        row2.addWidget(self.marker_stroke_widget)

        self.marker_padding_widget = NumericWidget(
            QCoreApplication.translate("EditToolSettingsBar","内距"), ctrl.marker_padding,
            min_val=MARKER_PADDING_MIN, max_val=MARKER_PADDING_MAX, step=1,
            icon=style.neutral_icon_path("marker_padding"),
            tip_name=QCoreApplication.translate("EditToolSettingsBar","数字与圆圈内距"),
            parent=panel,
        )
        self.marker_padding_widget.value_changed.connect(self._on_marker_padding_changed)
        self._host.install_event_filter(self.marker_padding_widget)
        row2.addWidget(self.marker_padding_widget)

        self.btn_marker_font = self._make_dropdown_btn(panel, QCoreApplication.translate("EditToolSettingsBar","数字字体"), 124)
        self._update_marker_font_button()
        self.btn_marker_font.clicked.connect(self._show_marker_font_dropdown)
        row2.addWidget(self.btn_marker_font)

        vbox.addLayout(row2)

        # 当前编号框尺寸对齐半径的数值区
        self.current_label.setFixedSize(self.marker_radius_widget.value_size)

    def _make_marker_color_btn(
        self, panel: QWidget, color: QColor, label: str,
        tooltip: str | None = None, swatch_size: QSize | None = None,
        icon: str | None = None,
    ) -> ColorBlockButton:
        btn = ColorBlockButton(
            color, label, parent=panel,
            dialog_parent=self._host.host_widget(),
            dialog_closed_cb=self._host.edit_bar_mgr.raise_bars,
            swatch_size=swatch_size,
            icon=icon,
        )
        if tooltip is not None:
            btn.set_swatch_tooltip(tooltip)
        self._host.install_event_filter(btn)
        return btn

    # ── 标记按钮刷新 ──
    def _update_circle_style_button(self) -> None:
        if self.btn_circle_style is None:
            return
        ctrl = self._host.edit_ctrl
        self.btn_circle_style.setIcon(
            QIcon(self._tool_icons("marker").get(ctrl.marker_circle_type.name.lower(), ""))
        )
        self.btn_circle_style.setIconSize(QSize(24, 24))
        self.btn_circle_style.setText("▾")
        self.btn_circle_style.setToolTip(
            QCoreApplication.translate("EditToolSettingsBar","圆圈样式：{0}").format(ctrl.marker_circle_type.display_name))

    def _update_number_type_button(self) -> None:
        if self.btn_number_type is None:
            return
        ctrl = self._host.edit_ctrl
        self.btn_number_type.setText(f"{ctrl.marker_number_type.example} ▾")
        self.btn_number_type.setToolTip(
            QCoreApplication.translate("EditToolSettingsBar","数字类型：{0}").format(ctrl.marker_number_type.display_name))

    def _update_marker_font_button(self) -> None:
        if self.btn_marker_font is None:
            return
        ctrl = self._host.edit_ctrl
        fm = self.btn_marker_font.fontMetrics()
        display = fm.elidedText(
            f"{ctrl.marker_font_family} ▾", Qt.ElideRight,
            self.btn_marker_font.width() - 24,
        )
        self.btn_marker_font.setText(display)

    # ── 橡皮擦 ──
    def _build_eraser_settings(self, panel: QWidget, layout: QHBoxLayout) -> None:
        self.btn_clear_all = QPushButton(panel)
        self.btn_clear_all.setToolTip(QCoreApplication.translate("EditToolSettingsBar","清空全部标注（Ctrl+Z 可撤销）"))
        self.btn_clear_all.setFixedHeight(_BTN_SIZE)
        self.btn_clear_all.setStyleSheet(style.get_component("clear_all_button"))
        self.btn_clear_all.clicked.connect(self._on_clear_all)
        self._host.install_event_filter(self.btn_clear_all)
        layout.addWidget(self.btn_clear_all)

    # ═════════════════════════════════════════════
    #  按钮刷新
    # ── 样式下拉按钮：工具 → (图标组, 当前样式 key) ──
    _STYLE_ICON_SOURCES = {
        DrawTool.SHAPE:  lambda ctrl: ("shape",  ctrl.shape_style),
        DrawTool.PEN:    lambda ctrl: ("pen",    ctrl.pen_style),
        DrawTool.MOSAIC: lambda ctrl: ("mosaic", ctrl.mosaic_style),
        DrawTool.ARROW:
            lambda ctrl: ("arrow", _ARROW_ICON_KEYS[ctrl.arrow_style]),
    }

    def _update_style_button(self) -> None:
        """刷新样式下拉按钮：图标 + "▾" 角标（马赛克用方形图标）。"""
        if self.btn_style is None:
            return
        source = self._STYLE_ICON_SOURCES.get(self._tool)
        if source is None:
            return
        group, style_key = source(self._host.edit_ctrl)

        self.btn_style.setIcon(QIcon(self._tool_icons(group).get(style_key, "")))
        self.btn_style.setIconSize(
            QSize(24, 24) if self._tool == DrawTool.MOSAIC else QSize(44, 16)
        )
        self.btn_style.setText("▾")

    def _update_text_bold_button(self) -> None:
        if self.btn_text_bold is None:
            return
        self.btn_text_bold.setToolTip(
            self._host.edit_ctrl.text_mgr.get_bold_tooltip()
        )

    def _update_text_italic_button(self) -> None:
        if self.btn_text_italic is None:
            return
        self.btn_text_italic.setToolTip(
            self._host.edit_ctrl.text_mgr.get_italic_tooltip()
        )

    def _update_font_family_button(self) -> None:
        if self.btn_font_family is None:
            return
        text_mgr = self._host.edit_ctrl.text_mgr
        fm = self.btn_font_family.fontMetrics()
        display = text_mgr.get_font_family_display(self.btn_font_family.width(), fm)
        self.btn_font_family.setText(display)

    def _update_color_button(self) -> None:
        if self.color_widget is not None:
            ctrl = self._host.edit_ctrl
            if ctrl.current_tool == DrawTool.TEXT and ctrl.text_mgr.is_editing:
                return
            self.color_widget.set_color_display(ctrl.current_color)

    def _update_radius_visibility(self) -> None:
        """圆角控件始终显示，非矩形时禁用（滚轮/点击不生效）。"""
        if self.radius_widget is None:
            return
        ctrl = self._host.edit_ctrl
        self.radius_widget.setEnabled(ShapeStyle.is_rect(ctrl.shape_style))

    # ═════════════════════════════════════════════
    #  交互回调
    # ═════════════════════════════════════════════
    def _on_color_changed(self, color: QColor) -> None:
        ctrl = self._host.edit_ctrl
        ctrl.current_color = color
        if ctrl.current_tool == DrawTool.TEXT:
            ctrl.text_mgr.set_color(color)
        ctrl.refresh_cursor()

    def _on_width_changed(self, val: int) -> None:
        self._host.edit_ctrl.pen_width = val

    @staticmethod
    def _fill_tip(checked: bool) -> str:
        """填充开关提示：方案A 状态直述，随切换更新。"""
        return (QCoreApplication.translate("EditToolSettingsBar", "形状填充：开（实心）") if checked
                else QCoreApplication.translate("EditToolSettingsBar", "形状填充：关（空心）"))

    def _on_fill_toggled(self, checked: bool) -> None:
        self._host.edit_ctrl.shape_filled = checked
        self.btn_fill.setToolTip(self._fill_tip(checked))

    def _on_radius_changed(self, val: int) -> None:
        self._host.edit_ctrl.shape_radius = val

    def _on_marker_start_changed(self, val: int) -> None:
        """标记起始值变化：控制器同步重置当前编号。"""
        self._host.edit_ctrl.marker_start_value = val
        self.refresh_marker_settings()

    def _on_marker_radius_changed(self, val: int) -> None:
        """标记半径滚轮变化回调。"""
        self._host.edit_ctrl.marker_radius = val

    def _on_marker_stroke_changed(self, val: int) -> None:
        """标记描边滚轮变化回调。"""
        self._host.edit_ctrl.marker_stroke_width = val

    def _on_marker_padding_changed(self, val: int) -> None:
        """标记数字内距滚轮变化回调。"""
        self._host.edit_ctrl.marker_padding = val

    def _on_marker_fill_color_changed(self, color: QColor) -> None:
        self._host.edit_ctrl.marker_fill_color = color

    def _on_marker_border_color_changed(self, color: QColor) -> None:
        self._host.edit_ctrl.marker_border_color = color

    def _on_marker_text_color_changed(self, color: QColor) -> None:
        self._host.edit_ctrl.marker_text_color = color

    def _on_marker_bold_toggled(self, checked: bool) -> None:
        self._host.edit_ctrl.marker_bold = checked

    def _on_marker_italic_toggled(self, checked: bool) -> None:
        self._host.edit_ctrl.marker_italic = checked

    def _on_mosaic_size_changed(self, val: int) -> None:
        """马赛克大小滚轮变化回调。"""
        self._host.edit_ctrl.mosaic_size = val

    def _on_clear_all(self) -> None:
        """清空全部标注。"""
        self._host.edit_ctrl.clear_all()

    def sync(self) -> None:
        """画布滚轮调节粗细后，同步设置栏数值显示。"""
        ctrl = self._host.edit_ctrl
        if self._tool in (DrawTool.SHAPE, DrawTool.ARROW, DrawTool.PEN):
            if self.width_widget is not None:
                self.width_widget.set_value(ctrl.pen_width)
        elif self._tool == DrawTool.MARKER:
            self.refresh_marker_settings()
        elif self._tool == DrawTool.TEXT:
            self.refresh_text_styles()

    def refresh_marker_settings(self) -> None:
        """标记设置栏数值/按钮/编号与控制器状态同步。"""
        ctrl = self._host.edit_ctrl
        if self.marker_radius_widget is not None:
            self.marker_radius_widget.value = ctrl.marker_radius
        if self.marker_stroke_widget is not None:
            self.marker_stroke_widget.value = ctrl.marker_stroke_width
        if self.marker_padding_widget is not None:
            self.marker_padding_widget.value = ctrl.marker_padding
        if self.start_widget is not None:
            self.start_widget.value = ctrl.marker_start_value
        if self.current_label is not None:
            self.current_label.setText(str(ctrl.marker_display_number))
        if self.btn_marker_bold is not None:
            self.btn_marker_bold.setChecked(ctrl.marker_bold)
        if self.btn_marker_italic is not None:
            self.btn_marker_italic.setChecked(ctrl.marker_italic)
        self._update_circle_style_button()
        self._update_number_type_button()
        self._update_marker_font_button()
        if self.marker_fill_color_btn is not None:
            self.marker_fill_color_btn.set_color_display(ctrl.marker_fill_color)
        if self.marker_border_color_btn is not None:
            self.marker_border_color_btn.set_color_display(ctrl.marker_border_color)
        if self.marker_text_color_btn is not None:
            self.marker_text_color_btn.set_color_display(ctrl.marker_text_color)

    def refresh_text_styles(self) -> None:
        """编辑态切换/提交后，文字样式栏同步显示当前默认或被编辑 item 的样式。"""
        text_mgr = self._host.edit_ctrl.text_mgr
        if self.btn_text_bold is not None:
            self.btn_text_bold.setChecked(text_mgr.bold)
            self._update_text_bold_button()
        if self.btn_text_italic is not None:
            self.btn_text_italic.setChecked(text_mgr.italic)
            self._update_text_italic_button()
        if self.btn_font_family is not None:
            self._update_font_family_button()
        if self.btn_font_size is not None:
            self.btn_font_size.setText(text_mgr.get_font_size_display())
        self._update_color_button()

    def _toggle_text_bold(self, checked: bool) -> None:
        self._host.edit_ctrl.text_mgr.set_bold(checked)
        self._update_text_bold_button()

    def _toggle_text_italic(self, checked: bool) -> None:
        self._host.edit_ctrl.text_mgr.set_italic(checked)
        self._update_text_italic_button()

    # ═════════════════════════════════════════════
    #  下拉列表
    # ═════════════════════════════════════════════
    def _show_style_dropdown(self) -> None:
        ctrl = self._host.edit_ctrl
        tool = self._tool
        icons: list[str] | None = None
        icon_size: QSize | None = None

        if tool == DrawTool.SHAPE:
            styles = ShapeStyle.get_all_styles()
            items = [ShapeStyle.get_display_name(s) for s in styles]
            icons = [self._tool_icons("shape").get(s, "") for s in styles]
            current = ShapeStyle.get_display_name(ctrl.shape_style)
            width = 65
        elif tool == DrawTool.ARROW:
            arrow_styles = ArrowStyle.get_all_styles()
            items = [ArrowStyle.get_display_name(s) for s in arrow_styles]
            current = ArrowStyle.get_display_name(ctrl.arrow_style)
            width = 65
            icons = [self._tool_icons("arrow").get(_ARROW_ICON_KEYS[s], "") for s in arrow_styles]
            icon_size = QSize(58, 22)
        elif tool == DrawTool.PEN:
            items = [PenStyle.get_display_name(s) for s in PenStyle.get_all_styles()]
            current = PenStyle.get_display_name(ctrl.pen_style)
            width = 65
            icons = [self._tool_icons("pen").get(s, "") for s in PenStyle.get_all_styles()]
        elif tool == DrawTool.MOSAIC:
            items = [MosaicStyle.get_display_name(s) for s in MosaicStyle.get_all_styles()]
            current = MosaicStyle.get_display_name(ctrl.mosaic_style)
            width = 40
            icons = [self._tool_icons("mosaic").get(s, "") for s in MosaicStyle.get_all_styles()]
            icon_size = QSize(35, 22)
        else:
            return

        self._toggle_dropdown(
            self.btn_style, items, current,
            self._on_style_selected, width=width, icons=icons,
            icon_size=icon_size,
        )

    def _on_style_selected(self, display_name: str) -> None:
        ctrl = self._host.edit_ctrl
        tool = self._tool

        if tool == DrawTool.SHAPE:
            style = ShapeStyle.from_display_name(display_name)
            if style is not None:
                ctrl.shape_style = style
                self._update_radius_visibility()
        elif tool == DrawTool.ARROW:
            style = ArrowStyle.from_display_name(display_name)
            if style is not None:
                ctrl.arrow_style = style
        elif tool == DrawTool.PEN:
            style = PenStyle.from_display_name(display_name)
            if style is not None:
                ctrl.pen_style = style
        elif tool == DrawTool.MOSAIC:
            style = MosaicStyle.from_display_name(display_name)
            if style is not None:
                ctrl.mosaic_style = style

        self._update_style_button()

    def _show_font_size_dropdown(self) -> None:
        text_mgr = self._host.edit_ctrl.text_mgr
        items = text_mgr.get_font_size_items()
        self._toggle_dropdown(
            self.btn_font_size, items, str(text_mgr.font_size),
            self._on_font_size_selected, width=45,
        )

    def _on_font_size_selected(self, text: str) -> None:
        text_mgr = self._host.edit_ctrl.text_mgr
        text_mgr.set_font_size(int(text))
        if self.btn_font_size is not None:
            self.btn_font_size.setText(text_mgr.get_font_size_display())

    def _show_font_family_dropdown(self) -> None:
        text_mgr = self._host.edit_ctrl.text_mgr
        families = text_mgr.get_font_family_items()
        self._toggle_dropdown(
            self.btn_font_family, families, text_mgr.font_family,
            self._on_font_family_selected, width=220, preview_font=True,
        )

    def _on_font_family_selected(self, family: str) -> None:
        self._host.edit_ctrl.text_mgr.set_font_family(family)
        self._update_font_family_button()

    # ── 标记下拉（圆圈样式 / 数字类型 / 数字字体） ──
    def _show_circle_style_dropdown(self) -> None:
        ctrl = self._host.edit_ctrl
        types = list(CircleType)
        items = [ct.display_name for ct in types]
        icons = [self._tool_icons("marker").get(ct.name.lower(), "") for ct in types]
        self._toggle_dropdown(
            self.btn_circle_style, items, ctrl.marker_circle_type.display_name,
            self._on_circle_style_selected, width=42,
            icons=icons, icon_size=QSize(22, 22),
            light_selected=True,
        )

    def _on_circle_style_selected(self, display: str) -> None:
        ct = CircleType.from_display_name(display)
        if ct is not None:
            self._host.edit_ctrl.marker_circle_type = ct
        self._update_circle_style_button()

    def _show_number_type_dropdown(self) -> None:
        ctrl = self._host.edit_ctrl
        items = [nt.example for nt in NumberType]
        self._toggle_dropdown(
            self.btn_number_type, items, ctrl.marker_number_type.example,
            self._on_number_type_selected, width=110,
        )

    def _on_number_type_selected(self, display: str) -> None:
        nt = NumberType.from_example(display)
        if nt is not None:
            self._host.edit_ctrl.marker_number_type = nt
        self._update_number_type_button()

    def _show_marker_font_dropdown(self) -> None:
        ctrl = self._host.edit_ctrl
        families = MarkerDrawer.get_font_family_items()
        self._toggle_dropdown(
            self.btn_marker_font, families, ctrl.marker_font_family,
            self._on_marker_font_selected, width=220, preview_font=True,
        )

    def _on_marker_font_selected(self, family: str) -> None:
        self._host.edit_ctrl.marker_font_family = family
        self._update_marker_font_button()

    # ── 通用下拉 ──
    def _toggle_dropdown(
        self, btn: QPushButton | None, items: list[str], current: str,
        callback: Callable[[str], None], width: int = 120,
        preview_font: bool = False, icons: list[str] | None = None,
        icon_size: QSize | None = None, light_selected: bool = False,
    ) -> None:
        if btn is None:
            return
        if self._dropdown is not None and self._dropdown_owner is btn:
            self.close_dropdown()
            return
        self.close_dropdown()

        host = self._host
        if getattr(host, "is_child_bars_local", False):
            screen_geo = host.canvas_rect_in_view()
        else:
            screen_geo = host.placement_bounds()
        popup = _create_bar_window(host, self._parent_to_host)
        popup.setAttribute(Qt.WA_ShowWithoutActivating)

        lay = QHBoxLayout(popup)
        lay.setContentsMargins(0, 0, 0, 0)

        lst = QListWidget(popup)
        lst.setStyleSheet(style.get_component(
            "tool_dropdown_light_selected" if light_selected else "tool_dropdown"
        ))
        lst.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        for i, text in enumerate(items):
            item = QListWidgetItem()
            if icons:
                item.setIcon(QIcon(icons[i]))
                item.setToolTip(text)
            else:
                item.setText(text)
            item.setData(Qt.UserRole, text)
            if preview_font:
                item.setFont(QFont(text, 10))
            lst.addItem(item)
            if text == current:
                lst.setCurrentItem(item)

        if icons:
            lst.setIconSize(icon_size or QSize(58, 22))

        if lst.currentItem() is not None:
            lst.scrollToItem(lst.currentItem(), QListWidget.PositionAtCenter)

        lst.itemClicked.connect(
            lambda it, cb=callback: self._on_dropdown_selected(cb, it)
        )
        lay.addWidget(lst)

        height = min(240, len(items) * 24 + 10)
        popup.setFixedSize(width, height)

        if getattr(host, "is_child_bars_local", False):
            hw = host.host_widget()
            pos = btn.mapTo(hw, QPoint(0, btn.height() + 4))
        else:
            pos = btn.mapToGlobal(QPoint(0, btn.height() + 4))
        x = min(pos.x(), screen_geo.right() - width)
        y = pos.y()
        if y + height > screen_geo.bottom():
            if getattr(host, "is_child_bars_local", False):
                y = btn.mapTo(hw, QPoint(0, 0)).y() - height - 4
            else:
                y = btn.mapToGlobal(QPoint(0, 0)).y() - height - 4
        popup.move(QPoint(max(x, screen_geo.left()), y))

        popup.show()
        self._dropdown = popup
        self._dropdown_owner = btn

    def _on_dropdown_selected(self, callback: Callable[[str], None], item: QListWidgetItem) -> None:
        if self._dropdown is not None:
            self._dropdown.hide()
        QTimer.singleShot(0, self.close_dropdown)
        callback(item.data(Qt.UserRole) or item.text())

    def close_dropdown(self) -> None:
        if self._dropdown is not None:
            dropdown = self._dropdown
            self._dropdown = None
            dropdown.hide()
            dropdown.deleteLater()
        self._dropdown_owner = None

    # ═════════════════════════════════════════════
    #  公共辅助
    # ═════════════════════════════════════════════
    def is_over(self, global_pos: QPoint) -> bool:
        for w in (self._panel, self._dropdown):
            if w is not None and w.isVisible() and w.frameGeometry().contains(global_pos):
                return True
        return False

    def set_suspended(self, suspended: bool) -> None:
        """选区拖动/拉伸期间临时隐藏面板（保留实例与状态）。"""
        if self._panel is not None:
            self._panel.setVisible(not suspended)
        if self._dropdown is not None:
            self._dropdown.setVisible(not suspended)

    def reposition(self) -> None:
        self.close_dropdown()
        if self._panel is not None and self._panel.isVisible():
            self._position()

    def raise_bar(self) -> None:
        if self._panel is not None and self._panel.isVisible():
            self._panel.show()
            self._panel.raise_()

    # ── 内部辅助 ──
    @staticmethod
    def _tool_icons(key: str) -> dict[str, str]:
        """按工具名取当前主题图标映射（工具 → 样式键 → 资源路径）。

        未注册的工具返回空 dict，便于后续为箭头/画笔/马赛克/标记等
        多选项逐个补充图标而不影响现有功能。
        """
        return get_tool_icons().get(key, {})

    def _make_dropdown_btn(self, parent: QWidget, tooltip: str, width: int, height: int = 25) -> QPushButton:
        btn = QPushButton(parent)
        btn.setObjectName("dropdownBtn")
        btn.setToolTip(tooltip)
        btn.setFixedSize(width, height)
        self._host.install_event_filter(btn)
        return btn

    def _make_color_widget(self, parent: QWidget) -> ColorSettingWidget:
        """创建颜色设置控件：弹窗父窗口 = 宿主（避免继承样式），
        弹窗关闭后回调恢复被隐藏的编辑栏（Qt.Tool 窗口失活自动隐藏）。"""
        widget = ColorSettingWidget(
            self._host.edit_ctrl.current_color, parent,
            dialog_parent=self._host.host_widget(),
            dialog_closed_cb=self._host.edit_bar_mgr.raise_bars,
        )
        widget.color_changed.connect(self._on_color_changed)
        self._host.install_event_filter(widget)
        return widget

    @staticmethod
    def _add_separator(layout: QHBoxLayout, panel: QWidget) -> None:
        layout.addSpacing(2)
        sep = QWidget(panel)
        sep.setFixedSize(1, 16)
        sep.setStyleSheet(style.get_component("separator"))
        layout.addWidget(sep, 0, Qt.AlignVCenter)
        layout.addSpacing(2)


# ═══════════════════════════════════════════════════
#  MagnifierSettingsBar
# ═══════════════════════════════════════════════════
class MagnifierSettingsBar:
    """放大镜设置子框：贴图内 / 全屏 切换（仅贴图态编辑栏使用）。"""

    def __init__(
        self,
        host: "EditHost",
        *,
        attach_to_host: bool = True,
        parent_to_host: bool | None = None,
        anchor_widget: QWidget | None = None,
        anchor_btn: QPushButton | None = None,
    ) -> None:
        self._host = host
        self._attach_to_host = attach_to_host
        # 窗口挂靠：True=宿主 owned 窗口；默认跟随 attach_to_host
        self._parent_to_host = (
            attach_to_host if parent_to_host is None else parent_to_host
        )
        self._anchor: QWidget | None = anchor_widget
        self._anchor_btn: QPushButton | None = anchor_btn

        self.btn_outside: QPushButton | None = None
        self._panel: QWidget | None = None

    # ── 显示 / 隐藏 / 定位 ──
    def show(self) -> None:
        if self._panel is not None:
            self._panel.close()
        self._panel = self._build_panel()
        self._panel.show()
        self._position()
        self._panel.raise_()

    def hide(self) -> None:
        if self._panel is not None:
            self._panel.close()
            self._panel = None

    def set_anchor(self, widget: QWidget | None) -> None:
        self._anchor = widget

    def set_anchor_btn(self, btn: QPushButton | None) -> None:
        self._anchor_btn = btn

    def _position(self) -> None:
        if self._panel is None:
            return
        _place_bar(self._host, self._panel, self._anchor, self._anchor_btn)

    def _build_panel(self) -> QWidget:
        host = self._host

        root = _create_bar_window(host, self._parent_to_host)
        root.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        root.setFixedHeight(_BAR_HEIGHT)

        outer_layout = QHBoxLayout(root)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        panel = QWidget(root)
        panel.setObjectName("toolSettingsPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        panel.setStyleSheet(style.get_component("tool_settings"))
        outer_layout.addWidget(panel)

        layout = QHBoxLayout(panel)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)

        # 全屏：二元设置项 → 图标切换按钮（选中=蓝底高亮，同加粗/斜体惯例）
        self.btn_outside = QPushButton(panel)
        self.btn_outside.setProperty("attr", "screen")
        self.btn_outside.setFixedSize(_BTN_SIZE, _BTN_SIZE)
        self.btn_outside.setCheckable(True)
        self.btn_outside.setChecked(host.magnifier_outside)
        self.btn_outside.setToolTip(self._outside_tip(host.magnifier_outside))
        self.btn_outside.toggled.connect(self._on_outside_toggled)
        host.install_event_filter(self.btn_outside)
        layout.addWidget(self.btn_outside)

        host.install_event_filter(panel)
        return root

    @staticmethod
    def _outside_tip(checked: bool) -> str:
        """全屏开关提示：方案A 状态直述，随切换更新。"""
        return (QCoreApplication.translate("MagnifierSettingsBar", "放大镜范围：全屏") if checked
                else QCoreApplication.translate("MagnifierSettingsBar", "放大镜范围：仅贴图"))

    def _on_outside_toggled(self, checked: bool) -> None:
        self._host.set_magnifier_outside(checked)
        self.btn_outside.setToolTip(self._outside_tip(checked))

    # ── 公共辅助 ──
    def is_over(self, global_pos: QPoint) -> bool:
        if self._panel is not None and self._panel.isVisible():
            return self._panel.frameGeometry().contains(global_pos)
        return False

    def set_suspended(self, suspended: bool) -> None:
        """选区拖动/拉伸期间临时隐藏面板（保留实例与状态）。"""
        if self._panel is not None:
            self._panel.setVisible(not suspended)
        if self._dropdown is not None:
            self._dropdown.setVisible(not suspended)

    def reposition(self) -> None:
        if self._panel is not None and self._panel.isVisible():
            self._position()

    def raise_bar(self) -> None:
        if self._panel is not None and self._panel.isVisible():
            self._panel.show()
            self._panel.raise_()