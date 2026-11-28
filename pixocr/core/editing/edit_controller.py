# pixocr/core/editing/edit_controller.py
"""编辑模式全部交互逻辑：工具切换 / 绘制 / 形状创建 / 撤销重做。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QColor, QUndoStack, QPixmap, QImage, QCursor
from PySide6.QtCore import Qt, QPoint, QPointF, QRect, QSize

from pixocr.core.editing.tools.editor import (
    DrawTool, DrawCommand, EraseCommand, ClearAllCommand,
)
from pixocr.core.editing.tools.arrow import ArrowStyle, ArrowDrawer
from pixocr.core.editing.tools.shape import ShapeStyle, ShapeDrawer
from pixocr.core.editing.tools.mosaic import MosaicStyle, MosaicDrawer
from pixocr.core.editing.tools.marker import MarkerDrawer, CircleType, NumberType
from pixocr.core.editing.tools.pen import PenStyle, PenDrawer
from pixocr.core.editing.tools.text import TextAnnotationManager
from pixocr.core.editing.edit_cursor import (
    build_cross_dot_cursor, build_pen_cursor,
)
from .hit_test import shape_at

if TYPE_CHECKING:
    from .edit_host import EditHost

# 光标映射（形状/箭头/画笔/标记 = 动态圆形光标，见 _apply_cursor）
_CURSOR_MAP: dict[DrawTool, Qt.CursorShape] = {
    DrawTool.NONE:   Qt.ArrowCursor,
    DrawTool.TEXT:   Qt.IBeamCursor,
    DrawTool.ERASER: Qt.PointingHandCursor,
    DrawTool.MOSAIC: Qt.CrossCursor,
}

# 圆形光标工具集合（其余工具光标保持系统样式）
_DOT_CURSOR_TOOLS = {
    DrawTool.SHAPE,
    DrawTool.ARROW,
    DrawTool.PEN,
}

# 粗细调节范围（与设置栏控件一致：PenWidthWidget 1~100 / 标记 NumericWidget 10~100）
PEN_WIDTH_MIN, PEN_WIDTH_MAX = 1, 100
MARKER_RADIUS_MIN, MARKER_RADIUS_MAX = 10, 100
MARKER_STROKE_MIN, MARKER_STROKE_MAX = 1, 5
MARKER_PADDING_MIN, MARKER_PADDING_MAX = 0, 12
MARKER_START_MIN, MARKER_START_MAX = 0, 99
MARKER_MAX_NUMBER = 99


class EditController:
    """编辑模式交互控制器（宿主无关，通过 EditHost 协议访问宿主）。"""

    def __init__(self, host: "EditHost"):
        self.host = host

        # ── 绘制状态 ──
        self.editing: bool = False
        self.shapes: list[dict] = []
        self.current_tool: DrawTool = DrawTool.NONE
        self.drawing: bool = False
        self.draw_start: QPoint = QPoint(0, 0)
        self.draw_end: QPoint = QPoint(0, 0)
        self.pen_points: list[QPoint] = []

        # ── 画笔 / 样式（初始默认值；实际值由 _load_edit_settings 从配置加载） ──
        self._current_color: QColor = QColor(255, 0, 0)
        self._pen_width = 3
        self._pen_style: str = PenStyle.PENCIL
        self._shape_style: str = ShapeStyle.RECT
        self._arrow_style: str = ArrowStyle.get_all_styles()[0]
        self._mosaic_style: str = MosaicStyle.ORIGINAL     # 颜色模式
        self._mosaic_size: int = MosaicStyle.SIZE_DEFAULT  # 像素块大小 2-24

        # ★ 新建：形状填充 & 圆角
        self._shape_filled: bool = False   # 默认不填充
        self._shape_radius: int = 0        # 默认 0px，范围 0~50

        # ── 标记工具 ──
        self._marker_circle_type: CircleType = CircleType.HOLLOW
        self._marker_number_type: NumberType = NumberType.ARABIC
        self._marker_start_value: int = 1
        self._marker_radius: int = 16
        self._marker_stroke_width: int = 2
        self._marker_padding: int = 2
        self._marker_fill_color: QColor = QColor("#e74c3c")
        self._marker_border_color: QColor = QColor("#2c3e50")
        self._marker_text_color: QColor = QColor("#2c3e50")
        self._marker_font_family: str = "Arial"
        self._marker_bold: bool = False
        self._marker_italic: bool = False
        # 当前编号：会话态（严格仿 t1.py，重启回到起始值，不持久化）
        self.marker_current_number: int = 1
        # 鼠标预览位置（画布坐标）；MARKER 工具下绘制半透明预览标记
        self.marker_preview_pos: QPoint | None = None

        # ── 撤销 ──
        self.undo_stack: QUndoStack = QUndoStack(host.host_widget())

        # ── 编辑底图 ──
        self._edit_pixmap: QPixmap | None = None
        self._edit_image: QImage | None = None

        # ── 编辑放大镜 ──
        self.edit_magnifier_on: bool = False

        # ── 窗口拖动 ──
        self._moving_window: bool = False

        # ── 文字标注 ──
        self.text_mgr: TextAnnotationManager = TextAnnotationManager(self)

        # ── 从配置加载工具默认设置（写穿持久化） ──
        self._load_edit_settings()

    # ══════════════════════════════════════════
    # 属性
    # ══════════════════════════════════════════

    # ── 工具默认设置（setter 写穿 config 持久化） ──

    @property
    def current_color(self) -> QColor:
        return self._current_color

    @current_color.setter
    def current_color(self, v: QColor) -> None:
        self._current_color = QColor(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_color = self._current_color

    @property
    def pen_width(self) -> int:
        return self._pen_width

    @pen_width.setter
    def pen_width(self, v: int) -> None:
        self._pen_width = max(PEN_WIDTH_MIN, min(PEN_WIDTH_MAX, int(v)))
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_pen_width = self._pen_width

    @property
    def pen_style(self) -> str:
        return self._pen_style

    @pen_style.setter
    def pen_style(self, v: str) -> None:
        self._pen_style = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_pen_style = v

    @property
    def shape_style(self) -> str:
        return self._shape_style

    @shape_style.setter
    def shape_style(self, v: str) -> None:
        self._shape_style = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_shape_style = v

    @property
    def arrow_style(self) -> str:
        return self._arrow_style

    @arrow_style.setter
    def arrow_style(self, v: str) -> None:
        self._arrow_style = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_arrow_style = v

    @property
    def mosaic_style(self) -> str:
        return self._mosaic_style

    @mosaic_style.setter
    def mosaic_style(self, v: str) -> None:
        self._mosaic_style = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_mosaic_style = v

    @property
    def mosaic_size(self) -> int:
        return self._mosaic_size

    @mosaic_size.setter
    def mosaic_size(self, v: int) -> None:
        self._mosaic_size = MosaicStyle.clamp_size(int(v))
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_mosaic_size = self._mosaic_size

    @property
    def shape_filled(self) -> bool:
        return self._shape_filled

    @shape_filled.setter
    def shape_filled(self, v: bool) -> None:
        self._shape_filled = bool(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_shape_filled = self._shape_filled

    @property
    def shape_radius(self) -> int:
        return self._shape_radius

    @shape_radius.setter
    def shape_radius(self, v: int) -> None:
        self._shape_radius = max(0, min(50, int(v)))
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_shape_radius = self._shape_radius

    @property
    def marker_circle_type(self) -> CircleType:
        return self._marker_circle_type

    @marker_circle_type.setter
    def marker_circle_type(self, v: CircleType) -> None:
        self._marker_circle_type = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_circle_type = v.name

    @property
    def marker_number_type(self) -> NumberType:
        return self._marker_number_type

    @marker_number_type.setter
    def marker_number_type(self, v: NumberType) -> None:
        self._marker_number_type = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_number_type = v.name

    @property
    def marker_start_value(self) -> int:
        return self._marker_start_value

    @marker_start_value.setter
    def marker_start_value(self, v: int) -> None:
        self._marker_start_value = max(
            MARKER_START_MIN, min(MARKER_START_MAX, int(v))
        )
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_start = self._marker_start_value
        # 起始值变化 → 当前编号回到起始值（t1.py 行为）
        self.marker_current_number = self._marker_start_value
        self._notify_marker_settings_changed()

    @property
    def marker_display_number(self) -> int:
        """当前已设置的编号：最近放置的标记编号；无任何标记时显示起始值。"""
        for shape in reversed(self.shapes):
            if isinstance(shape, dict) and (
                shape.get("tool") == DrawTool.MARKER
                or shape.get("tool") == "MARKER"
            ):
                return int(shape.get("number", self.marker_start_value))
        return self.marker_start_value

    @property
    def marker_radius(self) -> int:
        return self._marker_radius

    @marker_radius.setter
    def marker_radius(self, v: int) -> None:
        self._marker_radius = max(
            MARKER_RADIUS_MIN, min(MARKER_RADIUS_MAX, int(v))
        )
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_radius = self._marker_radius

    @property
    def marker_stroke_width(self) -> int:
        return self._marker_stroke_width

    @marker_stroke_width.setter
    def marker_stroke_width(self, v: int) -> None:
        self._marker_stroke_width = max(
            MARKER_STROKE_MIN, min(MARKER_STROKE_MAX, int(v))
        )
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_stroke = self._marker_stroke_width

    @property
    def marker_padding(self) -> int:
        return self._marker_padding

    @marker_padding.setter
    def marker_padding(self, v: int) -> None:
        self._marker_padding = max(
            MARKER_PADDING_MIN, min(MARKER_PADDING_MAX, int(v))
        )
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_padding = self._marker_padding

    @property
    def marker_fill_color(self) -> QColor:
        return QColor(self._marker_fill_color)

    @marker_fill_color.setter
    def marker_fill_color(self, v: QColor) -> None:
        self._marker_fill_color = QColor(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_fill_color = self._marker_fill_color.name()

    @property
    def marker_border_color(self) -> QColor:
        return QColor(self._marker_border_color)

    @marker_border_color.setter
    def marker_border_color(self, v: QColor) -> None:
        self._marker_border_color = QColor(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_border_color = self._marker_border_color.name()

    @property
    def marker_text_color(self) -> QColor:
        return QColor(self._marker_text_color)

    @marker_text_color.setter
    def marker_text_color(self, v: QColor) -> None:
        self._marker_text_color = QColor(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_text_color = self._marker_text_color.name()

    @property
    def marker_font_family(self) -> str:
        return self._marker_font_family

    @marker_font_family.setter
    def marker_font_family(self, v: str) -> None:
        self._marker_font_family = v
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_font_family = v

    @property
    def marker_bold(self) -> bool:
        return self._marker_bold

    @marker_bold.setter
    def marker_bold(self, v: bool) -> None:
        self._marker_bold = bool(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_bold = self._marker_bold

    @property
    def marker_italic(self) -> bool:
        return self._marker_italic

    @marker_italic.setter
    def marker_italic(self, v: bool) -> None:
        self._marker_italic = bool(v)
        cfg = getattr(self.host, "config", None)
        if cfg is not None:
            cfg.edit_marker_italic = self._marker_italic

    def _load_edit_settings(self) -> None:
        """从配置加载工具默认设置（非法值回退默认；写穿会规范化已存值）。"""
        cfg = getattr(self.host, "config", None)
        if cfg is None:
            return
        self.current_color = cfg.edit_color
        self.pen_width = cfg.edit_pen_width
        self.shape_radius = cfg.edit_shape_radius
        self.shape_filled = cfg.edit_shape_filled
        self.mosaic_size = cfg.edit_mosaic_size

        pen = cfg.edit_pen_style
        self.pen_style = pen if pen in PenStyle.get_all_styles() else PenStyle.PENCIL
        shape = cfg.edit_shape_style
        self.shape_style = shape if shape in ShapeStyle.get_all_styles() else ShapeStyle.RECT
        arrow = cfg.edit_arrow_style
        self.arrow_style = arrow if arrow in ArrowStyle.get_all_styles() \
            else ArrowStyle.get_all_styles()[0]
        mosaic = cfg.edit_mosaic_style
        self.mosaic_style = mosaic if mosaic in MosaicStyle.get_all_styles() \
            else MosaicStyle.ORIGINAL

        # 标记工具（独立配置，与文字工具互不共享）
        self.marker_circle_type = CircleType.from_name(cfg.edit_marker_circle_type)
        self.marker_number_type = NumberType.from_name(cfg.edit_marker_number_type)
        self.marker_radius = cfg.edit_marker_radius
        self.marker_stroke_width = cfg.edit_marker_stroke
        self.marker_padding = cfg.edit_marker_padding
        self.marker_fill_color = cfg.edit_marker_fill_color
        self.marker_border_color = cfg.edit_marker_border_color
        self.marker_text_color = cfg.edit_marker_text_color
        family = cfg.edit_marker_font_family
        self.marker_font_family = family or "Arial"
        self.marker_bold = cfg.edit_marker_bold
        self.marker_italic = cfg.edit_marker_italic
        self.marker_start_value = cfg.edit_marker_start
        self.marker_current_number = self.marker_start_value

    @property
    def edit_pixmap(self) -> QPixmap | None:
        return self._edit_pixmap

    @edit_pixmap.setter
    def edit_pixmap(self, v: QPixmap | None) -> None:
        self._edit_pixmap = v
        self._edit_image = None

    @property
    def edit_image(self) -> QImage | None:
        if self._edit_image is None and self._edit_pixmap is not None:
            self._edit_image = self._edit_pixmap.toImage()
        return self._edit_image

    @property
    def moving_window(self) -> bool:
        return self._moving_window

    @property
    def selection_rect(self) -> QRect:
        """画布矩形（画布坐标，底图 1:1 像素）。"""
        return QRect(QPoint(0, 0), self.host.canvas_size())

    @property
    def mosaic_size_style(self) -> int:
        return self.mosaic_size

    @mosaic_size_style.setter
    def mosaic_size_style(self, v: int) -> None:
        self.mosaic_size = MosaicStyle.clamp_size(v)

    # ══════════════════════════════════════════
    # 工具切换
    # ══════════════════════════════════════════

    def set_tool(self, tool: DrawTool) -> None:
        self.text_mgr.commit_input()

        if self.current_tool == tool:
            tool = DrawTool.NONE
        self.current_tool = tool

        bar = self.host.edit_bar_mgr
        if bar is not None:
            for t, btn in bar.tool_buttons.items():
                btn.setChecked(t == tool)

        if tool != DrawTool.NONE and self.edit_magnifier_on:
            self._disable_magnifier()

        # 常驻文本框：TEXT 工具可交互（点击编辑/拖拽/手柄），其它工具穿透
        self.text_mgr.set_mouse_transparency(tool != DrawTool.TEXT)

        # 标记预览仅 MARKER 工具下有效
        if tool != DrawTool.MARKER:
            self.clear_marker_preview()

        self._apply_cursor()

    def _apply_cursor(self) -> None:
        if not self.editing:
            return
        if self.edit_magnifier_on:
            self.host.set_cursor(Qt.CrossCursor)
        elif self.current_tool == DrawTool.NONE:
            self.host.set_cursor(Qt.ArrowCursor)
        elif self.current_tool in _DOT_CURSOR_TOOLS:
            self.host.set_cursor(self._dot_cursor(self.current_tool))
        else:
            self.host.set_cursor(_CURSOR_MAP.get(self.current_tool, Qt.CrossCursor))

    def refresh_cursor(self) -> None:
        """外部触发重新应用光标（如颜色/粗细改变后立即生效）。"""
        if self.drawing:
            self._apply_draw_cursor()
        else:
            self._apply_cursor()

    # ── 圆形光标（直径 = 笔画粗细设置值，不随贴图缩放放大） ──
    def _cursor_diameter(self, tool: DrawTool) -> float:
        return float(self.pen_width)

    def _dot_cursor(self, tool: DrawTool):
        return build_cross_dot_cursor(self.current_color, self._cursor_diameter(tool))

    def _apply_draw_cursor(self) -> None:
        """按住绘制时：形状/箭头 → 十字；画笔 → 亮白边透明圆。"""
        if self.current_tool == DrawTool.PEN:
            self.host.set_cursor(build_pen_cursor(self._cursor_diameter(DrawTool.PEN)))
        elif self.current_tool in (DrawTool.SHAPE, DrawTool.ARROW):
            self.host.set_cursor(Qt.CrossCursor)

    # ═════════════════════════════════════════════
    # 滚轮调节粗细（编辑态滚动鼠标不再缩放，改为调节粗细）
    # ═════════════════════════════════════════════
    def adjust_tool_width(self, delta: int) -> int | None:
        """
        滚动鼠标实时调节当前工具粗细。
        形状/箭头/画笔 → pen_width(1~100)；标记 → marker_radius(10~50，独立互不影响)。
        返回新值（供宿主显示标签）；当前工具不支持时返回 None。
        """
        tool = self.current_tool
        if tool in (DrawTool.SHAPE, DrawTool.ARROW, DrawTool.PEN):
            self.pen_width = max(
                PEN_WIDTH_MIN,
                min(PEN_WIDTH_MAX, self.pen_width + delta),
            )
            new = self.pen_width
        elif tool == DrawTool.MARKER:
            self.marker_radius = max(
                MARKER_RADIUS_MIN,
                min(MARKER_RADIUS_MAX, self.marker_radius + delta),
            )
            new = self.marker_radius
        else:
            return None

        # 绘制中保持拖动光标（十字/白边圆），否则恢复圆形光标
        if self.drawing:
            self._apply_draw_cursor()
        else:
            self._apply_cursor()

        bar = self.host.edit_bar_mgr
        if bar is not None:
            bar.sync_tool_settings()
        return new

    # ══════════════════════════════════════════
    # 撤销 / 重做
    # ══════════════════════════════════════════

    def undo(self) -> None:
        if self.text_mgr.try_undo():
            return
        self.undo_stack.undo()
        self.text_mgr.sync_all_widgets()
        self._after_marker_history("undo")

    def redo(self) -> None:
        if self.text_mgr.try_redo():
            return
        self.undo_stack.redo()
        self.text_mgr.sync_all_widgets()
        self._after_marker_history("redo")

    def _shape_index(self, shape: dict) -> int:
        for i, s in enumerate(self.shapes):
            if s is shape:
                return i
        return -1

    def _after_marker_history(self, mode: str) -> None:
        """
        撤销/重做后同步「当前编号」（严格仿 t1.py）：
        被撤销的是 MARKER 放置 → 编号回退；被重做恢复 MARKER → 编号前进；
        橡皮擦删除中间标记不改变当前编号。
        """
        stack = self.undo_stack
        total = stack.count()
        if total <= 0:
            return
        # 撤销后：被撤销的命令位于 index 处；重做后：被重做的命令位于 index-1 处
        cmd_index = stack.index() if mode == "undo" else stack.index() - 1
        if cmd_index < 0 or cmd_index >= total:
            return
        cmd = stack.command(cmd_index)
        shape = getattr(cmd, "shape_data", None) or getattr(cmd, "shape", None)
        if not isinstance(shape, dict) or shape.get("tool") != DrawTool.MARKER:
            return
        present = self._shape_index(shape) != -1
        if mode == "undo" and not present:
            self._retreat_marker_number()
        elif mode == "redo" and present:
            self._advance_marker_number()
        self._notify_marker_settings_changed()

    def _advance_marker_number(self) -> None:
        """放置/重做后编号前进：99 之后回到起始值。"""
        nxt = self.marker_current_number + 1
        self.marker_current_number = (
            nxt if nxt <= MARKER_MAX_NUMBER else self.marker_start_value
        )
        self._notify_marker_settings_changed()

    def _retreat_marker_number(self) -> None:
        """撤销后编号回退：不低起始值。"""
        if self.marker_current_number > self.marker_start_value:
            self.marker_current_number -= 1
            self._notify_marker_settings_changed()

    def _notify_marker_settings_changed(self) -> None:
        """刷新设置栏「当前编号」等显示（仅 MARKER 工具激活时）。"""
        if self.current_tool != DrawTool.MARKER:
            return
        bar = self.host.edit_bar_mgr
        if bar is not None:
            bar.sync_tool_settings()

    def clear_marker_preview(self) -> None:
        """清除半透明预览标记（鼠标离开 / 工具切换时调用）。"""
        if self.marker_preview_pos is not None:
            self.marker_preview_pos = None
            self.host.update()

    def clear_history(self) -> None:
        """清空撤销/重做历史（画布整体变换后调用）。"""
        self.undo_stack.clear()

    def clear_all(self) -> None:
        """清空全部标注（可撤销：Ctrl+Z 恢复）。"""
        self.text_mgr.commit_input()
        if not self.shapes:
            return
        self.undo_stack.push(ClearAllCommand(self))
        self.text_mgr.sync_all_widgets()

    # ══════════════════════════════════════════
    # 画布变换（旋转 / 翻转时同步标注）
    # ══════════════════════════════════════════

    def transform_shapes(self, mode: str, old_w: int, old_h: int) -> None:
        """
        同步旋转/翻转标注数据。
        mode: core.editing.canvas_transform.ROT_CW 等；
        old_w/old_h: 变换前画布（底图）逻辑尺寸。
        """
        from pixocr.core.editing.canvas_transform import transform_shapes

        self.text_mgr.commit_input()
        transform_shapes(self.shapes, old_w, old_h, mode)
        self.clear_history()
        self.host.update()

    # ══════════════════════════════════════════
    # 编辑放大镜
    # ══════════════════════════════════════════

    def toggle_magnifier(self, checked: bool) -> None:
        self.text_mgr.commit_input()
        self.edit_magnifier_on = checked

        if checked:
            self.current_tool = DrawTool.NONE
            self.text_mgr.set_mouse_transparency(True)
            bar = self.host.edit_bar_mgr
            if bar is not None:
                for btn in bar.tool_buttons.values():
                    btn.setChecked(False)

            self.host.magnifier_set_edit(self._edit_pixmap)
            self.host.update_edit_magnifier(
                self.host.map_from_global(QCursor.pos())
            )
        else:
            self._disable_magnifier()

        self._apply_cursor()

    def _disable_magnifier(self) -> None:
        self.edit_magnifier_on = False
        bar = self.host.edit_bar_mgr
        if bar is not None and bar.btn_magnifier is not None:
            bar.btn_magnifier.setChecked(False)
        self.host.magnifier_disable()

    # ══════════════════════════════════════════
    # 鼠标交互
    # ══════════════════════════════════════════

    def on_mouse_press(self, pos: QPoint) -> None:
        if self.text_mgr.is_editing:
            self.text_mgr.commit_input()

        if self.edit_magnifier_on or self.current_tool == DrawTool.NONE:
            return

        sel_rect = self.selection_rect
        if not sel_rect.contains(pos):
            return

        local = pos - sel_rect.topLeft()

        if self.current_tool == DrawTool.ERASER:
            self._handle_eraser(local)
            return

        if self.current_tool == DrawTool.MARKER:
            self._handle_marker(local)
            return

        if self.current_tool == DrawTool.TEXT:
            self._handle_text(local)
            return

        self.drawing = True
        self.draw_start = local
        self.draw_end = local
        if self.current_tool == DrawTool.PEN:
            self.pen_points = [local]
        self._apply_draw_cursor()
        self.host.update()

    def on_mouse_move(self, pos: QPoint) -> None:
        if self.drawing:
            self._handle_drawing_move(pos)
            return

        if self.current_tool == DrawTool.MARKER:
            # 半透明预览标记跟随鼠标（限制在可编辑区域内）
            if self.selection_rect.contains(pos):
                self.marker_preview_pos = QPoint(pos)
            else:
                self.marker_preview_pos = None
            self.host.update()
            return

        if self.current_tool == DrawTool.NONE and not self.edit_magnifier_on:
            self.host.set_cursor(
                Qt.SizeAllCursor if self.selection_rect.contains(pos)
                else Qt.ArrowCursor
            )
            return

        if self.edit_magnifier_on:
            self.host.update_edit_magnifier(
                self.host.map_from_global(QCursor.pos())
            )

    def on_mouse_release(self, pos: QPoint) -> None:
        if not self.drawing:
            return
        self.drawing = False

        shape = self._create_shape()
        if shape is not None:
            self.undo_stack.push(DrawCommand(self, shape))
        self._apply_cursor()
        self.host.update()

    def on_double_click(self, pos: QPoint) -> None:
        sel_rect = self.selection_rect
        if not sel_rect.contains(pos):
            return
        self.text_mgr.commit_input()
        local = pos - sel_rect.topLeft()
        shape = shape_at(self.shapes, local, self.text_mgr)
        if shape is not None and shape.get("tool") == DrawTool.TEXT:
            self.text_mgr.start_input(local, shape)

    # ══════════════════════════════════════════
    # 鼠标子操作
    # ══════════════════════════════════════════

    def _handle_eraser(self, local: QPoint) -> None:
        shape = shape_at(self.shapes, local, self.text_mgr)
        if shape is not None:
            self.undo_stack.push(EraseCommand(self, shape))
            self.text_mgr.sync_all_widgets()
            self.host.update()

    def _handle_marker(self, local: QPoint) -> None:
        shape = self.build_marker_shape(QPointF(local))
        self.undo_stack.push(DrawCommand(self, shape))
        self._advance_marker_number()
        self.host.update()

    def build_marker_shape(self, pos: QPointF) -> dict:
        """按当前标记设置构建 shape（放置 / 预览共用）。"""
        shape = MarkerDrawer.create_shape(
            pos,
            self.marker_current_number,
            circle_type=self.marker_circle_type,
            number_type=self.marker_number_type,
            fill_color=self.marker_fill_color,
            border_color=self.marker_border_color,
            text_color=self.marker_text_color,
            font_family=self.marker_font_family,
            bold=self.marker_bold,
            italic=self.marker_italic,
            radius=self.marker_radius,
            padding=self.marker_padding,
            stroke_width=float(self.marker_stroke_width),
        )
        shape["tool"] = DrawTool.MARKER
        return shape

    def _handle_text(self, local: QPoint) -> None:
        shape = shape_at(self.shapes, local, self.text_mgr)
        if shape is not None and shape.get("tool") == DrawTool.TEXT:
            self.text_mgr.start_input(local, shape)
        else:
            self.text_mgr.start_input(local)

    def _handle_drawing_move(self, pos: QPoint) -> None:
        local = pos - self.selection_rect.topLeft()
        self.draw_end = local
        if self.current_tool == DrawTool.PEN:
            self.pen_points.append(local)
        self.host.update()

    # ══════════════════════════════════════════
    # 形状创建
    # ══════════════════════════════════════════

    def _create_shape(self) -> dict | None:
        tool = self.current_tool

        if tool == DrawTool.SHAPE:
            return self._create_shape_impl()
        if tool == DrawTool.ARROW:
            return self._create_arrow()
        if tool == DrawTool.PEN:
            return self._create_pen()
        if tool == DrawTool.MOSAIC:
            return self._create_mosaic()
        return None

    def _create_shape_impl(self) -> dict | None:
        s = ShapeDrawer.create_shape(
            self.draw_start, self.draw_end,
            self.current_color, self.pen_width,
            style=self.shape_style,
            filled=self.shape_filled,
            radius=self.shape_radius if ShapeStyle.is_rect(self.shape_style) else 0.0,
        )
        if s is not None:
            s["tool"] = DrawTool.SHAPE
        return s

    def _create_arrow(self) -> dict | None:
        dx = abs(self.draw_end.x() - self.draw_start.x())
        dy = abs(self.draw_end.y() - self.draw_start.y())
        if dx < 2 and dy < 2:
            return None
        return {
            "tool": DrawTool.ARROW,
            "start": self.draw_start,
            "end": self.draw_end,
            "color": QColor(self.current_color),
            "width": self.pen_width,
            "style": self.arrow_style,
        }

    def _create_pen(self) -> dict | None:
        s = PenDrawer.create_shape(
            self.pen_points,
            self.current_color,
            self.pen_width,
            self.pen_style,
        )
        if s is not None:
            s["tool"] = DrawTool.PEN
        return s

    def _create_mosaic(self) -> dict | None:
        s = MosaicDrawer.create_shape(
            self.draw_start, self.draw_end,
            self.mosaic_style, self.mosaic_size,
        )
        if s is not None:
            s["tool"] = DrawTool.MOSAIC
        return s

    # ══════════════════════════════════════════
    # 进入编辑模式
    # ══════════════════════════════════════════

    def enter_edit_mode(self) -> None:
        """切换为编辑态（宿主的布局调整由宿主在调用前完成）。"""
        self.text_mgr.commit_input()
        self.editing = True
        self.current_tool = DrawTool.NONE
        self.text_mgr.set_mouse_transparency(True)
        self._apply_cursor()

    # ══════════════════════════════════════════
    # 窗口拖动
    # ══════════════════════════════════════════

    def begin_window_move(self, pos: QPoint) -> None:
        self._moving_window = True
        self.host.begin_window_drag(pos)
        self.host.set_cursor(Qt.SizeAllCursor)
        self.host.magnifier_hide()

    def update_window_move(self, pos: QPoint) -> None:
        self.host.drag_window_to(pos)

    def end_window_move(self) -> None:
        self._moving_window = False
        self.host.end_window_drag()

    # ══════════════════════════════════════════
    # 清理
    # ══════════════════════════════════════════

    def reset_edit_state(self) -> None:
        self.editing = False
        self.shapes.clear()
        self.undo_stack.clear()
        self._edit_pixmap = None
        self._edit_image = None
        self.current_tool = DrawTool.NONE
        self.drawing = False
        self.pen_points.clear()
        self.marker_current_number = self.marker_start_value
        self.marker_preview_pos = None
        self.text_mgr.clear_widgets()