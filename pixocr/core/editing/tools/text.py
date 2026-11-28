# pixocr/core/editing/tools/text.py
"""
文字标注编辑模块
====================================================
每个 TEXT shape 对应一个常驻 TextItem 控件（外层框 + 内嵌编辑器 + 右缘缩放手柄），
样式与交互 1:1 复刻参考实现：
- PADDING / MIN_WIDTH / WIDTH_SLACK / ITALIC_SLACK / EDGE_RESIZE 常量
- 自动宽度（斜体/加粗追加余量）、手动宽度（右缘手柄）、画布内拖拽
- 编辑时密集点虚线边框（颜色=文字颜色，最外圈留白、线宽吸附设备像素，非整数缩放下四边仍等宽）
- 透明背景（palette）、WrapAnywhere 换行
- 焦点进入/丢失 → 进入/提交编辑

主项目适配点：
- widget 运行在视图坐标（字号/几何 × zoom）；shape 存储画布逻辑值（/ zoom）
- 非 TEXT 工具下 WA_TransparentForMouseEvents 事件穿透（绘制/擦除走原管线）
- shape dict 仍是持久数据：撤销 / 旋转 / 导出（draw 用 QTextDocument 同源重排）
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import shiboken6
from PySide6.QtWidgets import QWidget, QTextEdit, QFrame
from PySide6.QtGui import (
    QFont, QFontMetrics, QFontMetricsF, QFontDatabase, QTextOption, QTextCursor,
    QUndoCommand, QColor, QPainter, QPen, QPalette, QTextCharFormat,
    QTextDocument,
)
from PySide6.QtCore import (
    Qt, Signal, QRect, QRectF, QPoint, QSize, QEvent, QCoreApplication,
)

from .editor import DrawTool

if TYPE_CHECKING:
    from pixocr.core.editing.edit_controller import EditController


# ─────────────────────────────────────────────
# 参考小项目常量（1:1）
# ─────────────────────────────────────────────
PADDING = 5          # 文本框内边距，外层框与内嵌编辑器之间的空白
MIN_WIDTH = 50       # 空文本框内容区宽度
WIDTH_SLACK = 50     # 自适应宽度时在文字测量宽度上额外添加的余量（像素）
ITALIC_SLACK = 10    # 斜体或加粗时额外增加的宽度余量（斜体字形会向右溢出）
EDGE_RESIZE = 6      # 右侧缩放手柄宽度（像素）
BORDER_MARGIN = 1    # 编辑边框最外圈留白（逻辑意图值，绘制时吸附到设备像素）
BORDER_WIDTH = 2     # 编辑边框线宽（逻辑意图值，绘制时吸附到设备像素）


# ─────────────────────────────────────────────
# _Editor：内嵌编辑器（只负责文字编辑，透明背景，向内边距缩进）
# ─────────────────────────────────────────────
class _Editor(QTextEdit):
    """透明背景的所见即所得编辑器，任意位置换行，自适应尺寸由外层框驱动。"""

    commit_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, box: "TextItem"):
        super().__init__(box)
        self._box = box
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAcceptDrops(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.document().setDocumentMargin(0)
        self.viewport().setAutoFillBackground(False)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        self.setPalette(pal)
        # 西文不按单词强制换行，而是在任意位置换行
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAnywhere)
        self.document().setDefaultTextOption(option)

        self.document().contentsChanged.connect(box._on_contents_changed)
        self.document().documentLayout().documentSizeChanged.connect(
            box._update_size)

    # ── 主项目保留快捷键：Ctrl+Enter 提交 / Esc 取消（Enter 仍为换行） ──
    def keyPressEvent(self, event):
        ctrl = event.modifiers() & Qt.ControlModifier
        if event.key() == Qt.Key_Escape:
            self.cancel_requested.emit()
            event.accept()
            return
        if ctrl and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.commit_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._box._on_editor_focus_in()

    def focusOutEvent(self, event):
        self._box._on_editor_focus_out()
        super().focusOutEvent(event)


# ─────────────────────────────────────────────
# _ResizeHandle：右侧透明缩放手柄（按住右缘改变文本框宽度）
# ─────────────────────────────────────────────
class _ResizeHandle(QWidget):
    def __init__(self, box: "TextItem"):
        super().__init__(box)
        self._box = box
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._box._start_resize(event)
            event.accept()
            return
        super().mousePressEvent(event)


# ─────────────────────────────────────────────
# TextItem：外层框（透明、绘制编辑边框、拖拽 / 滑动缩放手柄）
# ─────────────────────────────────────────────
class TextItem(QWidget):
    """常驻文本框控件：外框 + 内嵌编辑器 + 右缘缩放手柄（视图坐标）。"""

    def __init__(self, canvas_w, canvas_h, color,
                 bold=False, italic=False, size=16, family=None,
                 text="", origin: QPoint | None = None):
        super().__init__()
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        # 视图坐标中的内容区原点（贴图态=阴影边距，截图态=0,0）。
        # 移动 / 宽度钳制以此为界：既不进入阴影区，也不距图像边缘差边距宽度。
        self._origin = QPoint(origin) if origin is not None else QPoint(0, 0)
        self.text_color = QColor(color)
        self._bold = bool(bold)
        self._italic = bool(italic)
        self._size = size
        self._family = family
        self._editing = False
        self._editable = True
        self._dragging = False
        self._drag_origin = None
        self._drag_global = None
        self._resizing = None
        self._resize_origin_x = 0.0
        self._resize_origin_w = 0.0
        self._manual_width = False
        self._shape = None
        self._edit_callback = None

        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._editor = _Editor(self)
        self._editor.move(PADDING, PADDING)
        self._editor.show()

        self._handle = _ResizeHandle(self)
        self._handle.hide()

        self._set_display_state(False)

        doc = self._editor.document()
        font = QFont()
        font.setPointSizeF(size)
        font.setBold(self._bold)
        font.setItalic(self._italic)
        if family:
            font.setFamily(family)
        self._editor.setFont(font)
        doc.setDefaultFont(font)
        self.set_editable(True)

        if text:
            self._editor.setPlainText(text)
        self.set_text_color(self.text_color)
        self._sync()

    # ── 管理器绑定 ──
    def bind_shape(self, shape: dict | None):
        self._shape = shape

    @property
    def shape(self) -> dict | None:
        return self._shape

    def set_edit_callback(self, callback):
        self._edit_callback = callback

    def set_mouse_transparent(self, transparent: bool):
        """非 TEXT 工具下事件穿透，保证绘制 / 擦除仍走主项目管线。"""
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                          transparent)

    def _set_display_state(self, on: bool):
        """编辑态/纯展示态切换：光标、缩放手柄、编辑器鼠标穿透。"""
        if on:
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            self._handle.show()
            self._editor.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._handle.hide()
            self._editor.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    # ---------- 内容区边界（视图坐标，含原点） ----------

    def _min_x(self) -> int:
        return self._origin.x()

    def _min_y(self) -> int:
        return self._origin.y()

    def _max_x(self, box_w: int) -> int:
        return self._origin.x() + max(0, self.canvas_w - box_w)

    def _max_y(self, box_h: int) -> int:
        return self._origin.y() + max(0, self.canvas_h - box_h)

    def _width_limit(self, x: int) -> int:
        """编辑器最大宽度：外框右缘不超过内容区右边界。"""
        return max(MIN_WIDTH,
                   self._origin.x() + self.canvas_w - x - 2 * PADDING)

    # ---------- 尺寸（自动宽度 / 手动宽度 / 高度跟随文档） ----------

    def _natural_width(self):
        text = self._editor.document().toPlainText()
        if not text:
            return 0.0
        fm = QFontMetricsF(self._editor.document().defaultFont())
        return max(fm.horizontalAdvance(line) for line in text.split("\n"))

    def _sync(self):
        if self._manual_width:
            self._update_size()
            return
        content = self._natural_width()
        if content == 0.0:
            ew = MIN_WIDTH
        else:
            slack = WIDTH_SLACK
            if self._italic or self._bold:
                slack += ITALIC_SLACK
            ew = content + slack
        max_ew = self._width_limit(self.x())
        ew = min(ew, max_ew)
        if abs(ew - self._editor.width()) > 0.5:
            self._editor.setFixedWidth(int(round(ew)))
        self._update_size()

    def _update_size(self):
        doc = self._editor.document()
        eh = doc.documentLayout().documentSize().height()
        fm = QFontMetricsF(doc.defaultFont())
        eh = max(eh, fm.height())
        if abs(eh - self._editor.height()) > 0.5:
            self._editor.setFixedHeight(int(math.ceil(eh)))
        self._apply_box_size()

    def _apply_box_size(self):
        ew = self._editor.width()
        eh = self._editor.height()
        w = ew + 2 * PADDING
        h = eh + 2 * PADDING
        if self.width() != w or self.height() != h:
            self.setFixedSize(w, h)
        self._editor.move(PADDING, PADDING)
        x_start = max(PADDING, self.width() - EDGE_RESIZE)
        self._handle.setGeometry(x_start, 0, self.width() - x_start,
                                 self.height())

    def set_forced_editor_width(self, ew: int):
        """从已存 shape 恢复：锁定手动宽度，编辑器宽度=形状矩形映射到视图。"""
        self._manual_width = True
        ew = min(max(ew, MIN_WIDTH), self._width_limit(self.x()))
        if abs(ew - self._editor.width()) > 0.5:
            self._editor.setFixedWidth(int(round(ew)))
        self._update_size()

    # ---------- 文字样式（委托到内嵌编辑器文档） ----------

    def _apply_to_document(self, fmt):
        cursor = self._editor.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeCharFormat(fmt)

    def set_bold(self, on):
        self._bold = bool(on)
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Weight.Bold if on else QFont.Weight.Normal)
        self._apply_to_document(fmt)
        font = self._editor.document().defaultFont()
        font.setBold(on)
        self._editor.document().setDefaultFont(font)
        self._sync()

    def set_italic(self, on):
        self._italic = bool(on)
        fmt = QTextCharFormat()
        fmt.setFontItalic(on)
        self._apply_to_document(fmt)
        font = self._editor.document().defaultFont()
        font.setItalic(on)
        self._editor.document().setDefaultFont(font)
        self._sync()

    def set_font_size(self, size):
        self._size = size
        fmt = QTextCharFormat()
        fmt.setFontPointSize(size)
        self._apply_to_document(fmt)
        font = self._editor.document().defaultFont()
        font.setPointSizeF(size)
        self._editor.document().setDefaultFont(font)
        self._sync()

    def set_font_family(self, family):
        self._family = family
        fmt = QTextCharFormat()
        if family:
            fmt.setFontFamilies([family])
            self._apply_to_document(fmt)
        font = self._editor.document().defaultFont()
        if family:
            font.setFamily(family)
        self._editor.document().setDefaultFont(font)
        self._sync()

    def set_text_color(self, color):
        self.text_color = QColor(color)
        fmt = QTextCharFormat()
        fmt.setForeground(self.text_color)
        cursor = self._editor.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        if cursor.hasSelection():
            cursor.mergeCharFormat(fmt)
        else:
            cursor.setCharFormat(fmt)
        pal = self._editor.palette()
        pal.setColor(QPalette.ColorRole.Text, self.text_color)
        self._editor.setPalette(pal)
        self.update()
        self._sync()

    def set_editable(self, on):
        self._editable = bool(on)
        if on:
            self._editor.setReadOnly(False)
            self._editor.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextEditorInteraction)
            self._editor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self._editor.setReadOnly(True)
            self._editor.setTextInteractionFlags(
                Qt.TextInteractionFlag.NoTextInteraction)
            self._editor.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._editor.clearFocus()

    # ---------- 编辑状态 ----------

    def _on_editor_focus_in(self):
        if self._editable:
            self._set_editing(True)

    def _on_editor_focus_out(self):
        self._set_editing(False)

    def _set_editing(self, on):
        if self._editing == on:
            return
        self._editing = on
        self._set_display_state(on)
        self.update()
        if self._edit_callback is not None:
            self._edit_callback(self, on)

    def focus_editor(self):
        self._editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def toPlainText(self):
        return self._editor.document().toPlainText()

    # ---------- 拖动与缩放（画布内夹取） ----------

    def mousePressEvent(self, event):
        if not self._editing:
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if self._editor.geometry().contains(event.pos()):
                super().mousePressEvent(event)
                return
            self._dragging = True
            self._drag_origin = self.pos()
            self._drag_global = event.globalPosition()
            self.grabMouse()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self._editing:
            return
        if self._resizing is not None:
            self._do_resize(event)
            event.accept()
            return
        if self._dragging:
            br = self.rect()
            target = self._drag_origin + (
                event.globalPosition() - self._drag_global).toPoint()
            x = min(max(round(target.x()), self._min_x()),
                    self._max_x(br.width()))
            y = min(max(round(target.y()), self._min_y()),
                    self._max_y(br.height()))
            self.move(x, y)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if not self._editing:
            return
        if self._resizing is not None:
            self._resizing = None
            self.releaseMouse()
            event.accept()
            return
        if self._dragging:
            self._dragging = False
            self.releaseMouse()
            self._sync()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _start_resize(self, event):
        self._manual_width = True
        self._resizing = "right"
        self._resize_origin_x = event.globalPosition().x()
        self._resize_origin_w = float(self.width())
        self.grabMouse()

    def _do_resize(self, event):
        dx = event.globalPosition().x() - self._resize_origin_x
        ew = self._resize_origin_w + dx - 2 * PADDING
        ew = min(max(ew, MIN_WIDTH), self._width_limit(self.x()))
        if abs(ew - self._editor.width()) > 0.5:
            self._editor.setFixedWidth(int(round(ew)))
        self._update_size()

    def _on_contents_changed(self):
        self._sync()

    # ---------- 边框绘制（编辑或拖宽时显示，颜色=文字颜色） ----------

    def _border_geometry(self):
        """边框绘制矩形与画笔（吸附设备像素网格，保证四边等宽）。

        非整数缩放（如 1.302）下 2 逻辑px 的笔实际宽 2.6 物理px，关闭抗锯齿
        的扫描线填充按 floor 取整 → 四边落成 2~4 列不等，表现为一边粗一边细。
        这里把留白 g 与线宽 bw 都换算成整数「设备像素」，笔心落在 g + bw/2，
        笔覆盖区间恰为 [g, g+bw]，两端皆为整数，四边必为整整 bw 个物理像素。
        dpr=1 时与原实现逐像素等价。

        返回 (QRectF, QPen)；控件过小时返回 None。
        """
        dpr = self.devicePixelRatioF()
        if dpr <= 0:
            dpr = 1.0
        g = max(0, math.floor(BORDER_MARGIN * dpr + 0.5))
        bw = max(1, math.floor(BORDER_WIDTH * dpr + 0.5))

        half = bw / 2.0
        # 笔心距边 = 留白 + 半笔宽（笔覆盖 [g, g+bw]，右/下边同理）
        inset = (g + half) / dpr
        w_dev = self.width() * dpr
        h_dev = self.height() * dpr
        left, top = inset, inset
        right, bottom = (w_dev - g - half) / dpr, (h_dev - g - half) / dpr

        rect = QRectF(left, top, right - left, bottom - top)
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        pen = QPen(self.text_color, bw / dpr)
        pen.setStyle(Qt.PenStyle.DotLine)
        return rect, pen

    def paintEvent(self, event):
        if self._editing or self._resizing is not None:
            geo = self._border_geometry()
            if geo is None:
                return
            rect, pen = geo
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(rect)
            p.end()


# ─────────────────────────────────────────────
# TextEditCommand：文字标注的撤销/重做命令
# ─────────────────────────────────────────────
class TextEditCommand(QUndoCommand):
    """Undoable create/update/delete command for text annotations."""

    def __init__(self, shapes_list: list, shape: dict,
                 before: dict | None, after: dict | None,
                 index: int | None = None):
        super().__init__()
        self.shapes_list = shapes_list
        self.shape = shape
        self.before = dict(before) if before is not None else None
        self.after = dict(after) if after is not None else None
        self.index = len(shapes_list) if index is None else index
        self._update_callback = None

    def set_update_callback(self, callback):
        self._update_callback = callback

    def _apply(self, data: dict | None):
        if data is None:
            if self.shape in self.shapes_list:
                self.shapes_list.remove(self.shape)
        else:
            if self.shape not in self.shapes_list:
                self.shapes_list.insert(
                    min(self.index, len(self.shapes_list)), self.shape)
            self.shape.clear()
            self.shape.update(data)
        if self._update_callback:
            self._update_callback()

    def redo(self):
        self._apply(self.after)

    def undo(self):
        self._apply(self.before)


# ─────────────────────────────────────────────
# TextAnnotationManager：文字标注管理器（常驻 TextItem 视图 ↔ shape 数据）
# ─────────────────────────────────────────────
class TextAnnotationManager:
    """
    管理截图编辑器中的所有文字标注功能。

    Parameters
    ----------
    ctrl : EditController
        编辑控制器，提供 shapes / undo_stack / current_color 等状态，
        以及通过 ctrl.host 访问宿主能力。
    """

    def __init__(self, ctrl: "EditController"):
        self._ctrl = ctrl

        # 当前编辑状态
        self._editing_item: TextItem | None = None
        self._editing_text_shape: dict | None = None
        self._editing_text_before: dict | None = None

        # 常驻控件集合
        self._items: list[TextItem] = []
        self._widget_by_shape: dict[int, TextItem] = {}

        # 文字默认设置（设置栏显示值；编辑态临时反映被编辑 item 的样式）
        self.font_size: int = 16
        self.font_family: str = "Microsoft YaHei"
        self.bold: bool = False
        self.italic: bool = False
        self._load_defaults()
        self._default_font_size = self.font_size
        self._default_font_family = self.font_family
        self._default_bold = self.bold
        self._default_italic = self.italic

    def _load_defaults(self) -> None:
        """从配置加载文字默认样式（非法值回退默认）。"""
        cfg = getattr(self._ctrl.host, "config", None)
        if cfg is None:
            return
        size = cfg.edit_font_size
        self.font_size = size if 1 <= size <= 100 else 16
        family = cfg.edit_font_family
        self.font_family = family or "Microsoft YaHei"
        self.bold = cfg.edit_font_bold
        self.italic = cfg.edit_font_italic

    def _persist_defaults(self) -> None:
        cfg = getattr(self._ctrl.host, "config", None)
        if cfg is None:
            return
        cfg.edit_font_size = self.font_size
        cfg.edit_font_family = self.font_family
        cfg.edit_font_bold = self.bold
        cfg.edit_font_italic = self.italic

    # ── 便捷属性 ──────────────────────────────
    @property
    def _shapes(self) -> list[dict]:
        return self._ctrl.shapes

    @property
    def _undo_stack(self):
        return self._ctrl.undo_stack

    def _view_bounds(self) -> QSize:
        host = self._ctrl.host
        c = host.canvas_size()
        zoom = max(0.001, host.edit_zoom())
        return QSize(max(1, round(c.width() * zoom)),
                     max(1, round(c.height() * zoom)))

    def _view_origin(self) -> QPoint:
        """内容区在视图中的原点（贴图态=阴影边距，截图态=0,0）。"""
        return self._ctrl.host.canvas_origin_in_view()

    # ─── 状态查询 ───────────────────────────────
    @property
    def is_editing(self) -> bool:
        return self._editing_item is not None

    def _live_editing_item(self) -> TextItem | None:
        item = self._editing_item
        if item is not None and shiboken6.isValid(item):
            return item
        if item is not None:
            self._editing_item = None
            self._editing_text_shape = None
            self._editing_text_before = None
        return None

    @property
    def active_editor(self) -> QTextEdit | None:
        item = self._live_editing_item()
        if item is not None:
            return item._editor
        return None

    # ─── 输入控制 ───────────────────────────────
    def _bar_color(self) -> QColor:
        """当前设置栏色块的显示色；无设置栏时回退 current_color。"""
        bar = self._ctrl.host.edit_bar_mgr
        settings = bar.tool_settings if bar is not None else None
        if settings is not None and settings.color_widget is not None:
            return settings.color_widget.color
        return self._ctrl.current_color

    def start_input(self, local_pos: QPoint, shape: dict | None = None):
        """开始文字输入：新建空文本框或重建已有文字 shape 的常驻控件。"""
        self.commit_input()

        ctrl = self._ctrl
        host = ctrl.host
        zoom = max(0.001, host.edit_zoom())
        vb = self._view_bounds()

        if shape is not None:
            existing = self._widget_by_shape.get(id(shape))
            if existing is not None:
                self._destroy_item(existing)

        if shape is not None:
            color = shape.get("color", ctrl.current_color)
        else:
            color = self._bar_color()
            ctrl.current_color = QColor(color)
        text = shape.get("text", "") if shape is not None else ""
        font_size = round(
            (shape.get("font_size", self.font_size) if shape is not None
             else self.font_size) * zoom)
        family = (shape.get("font_family", self.font_family)
                  if shape is not None else self.font_family)
        bold = shape.get("bold", self.bold) if shape is not None else self.bold
        italic = (shape.get("italic", self.italic)
                  if shape is not None else self.italic)

        if shape is not None:
            rect = self.text_shape_rect(shape)
            tl = host.canvas_to_view(rect.topLeft())
            fixed_ew = max(1, round(rect.width() * zoom - 2 * PADDING))
        else:
            # 新建：画布点击点 → 视图坐标（×缩放 + 内容原点），再上移一个字高
            origin = self._view_origin()
            ascent = QFontMetrics(QFont(family, font_size)).ascent()
            vx = origin.x() + round(local_pos.x() * zoom)
            vy = origin.y() + round(local_pos.y() * zoom)
            tl = QPoint(max(origin.x(), vx),
                        max(origin.y(), vy - ascent - PADDING))
            fixed_ew = None

        item = self._build_item(
            shape, text, font_size, family, bold, italic, color,
            tl, vb, fixed_ew,
        )
        host.install_event_filter(item._editor)
        item.focus_editor()

    def commit_input(self, cancel: bool = False):
        """提交或取消当前文字输入（取消恢复编辑前快照）。"""
        item = self._editing_item
        if item is None:
            return
        if not shiboken6.isValid(item):
            self._editing_item = None
            self._editing_text_shape = None
            self._editing_text_before = None
            self._restore_bar_defaults()
            return

        host = self._ctrl.host
        shapes = self._shapes
        undo_stack = self._undo_stack
        shape = self._editing_text_shape
        before = self._editing_text_before

        self._editing_item = None
        self._editing_text_shape = None
        self._editing_text_before = None
        item._set_editing(False)
        self._restore_bar_defaults()

        if cancel:
            if shape is not None and before is not None:
                self._rebuild_item_from_shape(shape)
            elif shape is None:
                self._destroy_item(item)
            host.update()
            return

        text = item.toPlainText().strip()
        if shape is not None:
            index = shapes.index(shape) if shape in shapes else len(shapes)
            after = None if not text else self._shape_from_item(item, text, shape)
            if after != before:
                cmd = TextEditCommand(shapes, shape, before, after, index)
                cmd.set_update_callback(self._on_shapes_changed)
                undo_stack.push(cmd)
        elif text:
            new_shape = self._shape_from_item(item, text, None)
            self._widget_by_shape[id(new_shape)] = item
            item.bind_shape(new_shape)
            cmd = TextEditCommand(shapes, new_shape, None, new_shape)
            cmd.set_update_callback(self._on_shapes_changed)
            undo_stack.push(cmd)
        else:
            self._destroy_item(item)
            item = None
        if item is not None:
            item.set_editable(False)
        host.update()

    # ─── 编辑状态回调（由 TextItem 焦点进出触发） ───
    def _on_edit_changed(self, item: TextItem, on: bool):
        if on:
            prev = self._editing_item
            if (prev is not None and prev is not item
                    and shiboken6.isValid(prev)):
                prev._editing = False
                prev.update()
                if self._editing_item is prev:
                    self.commit_input()
            self._editing_item = item
            self._editing_text_shape = item.shape
            self._editing_text_before = (
                dict(item.shape) if item.shape is not None else None)
            self._reflect_item_to_bar(item)
        elif self._editing_item is item:
            self.commit_input()

    # ─── 撤销/重做路由 ─────────────────────────
    def try_undo(self) -> bool:
        item = self._live_editing_item()
        if item is not None:
            if item._editor.document().isUndoAvailable():
                item._editor.undo()
            return True
        return False

    def try_redo(self) -> bool:
        item = self._live_editing_item()
        if item is not None:
            if item._editor.document().isRedoAvailable():
                item._editor.redo()
            return True
        return False

    # ─── 事件过滤辅助 ──────────────────────────
    def handle_key_event(self, event) -> bool:
        if self._live_editing_item() is None:
            return False
        if event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.commit_input(cancel=True)
                return True
            ctrl = event.modifiers() & Qt.ControlModifier
            if ctrl and event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.commit_input()
                return True
            if ctrl and event.key() in (Qt.Key_Z, Qt.Key_Y):
                return False
        return False

    # ─── 控件生命周期 ──────────────────────────
    def _build_item(self, shape, text, font_size, family, bold, italic,
                    color, view_pos: QPoint, view_bounds: QSize,
                    fixed_ew: int | None = None) -> TextItem:
        origin = self._view_origin()
        item = TextItem(
            view_bounds.width(), view_bounds.height(), color,
            bold=bold, italic=italic, size=font_size,
            family=family, text=text, origin=origin,
        )
        item.setParent(self._ctrl.host.host_widget())
        item.set_edit_callback(self._on_edit_changed)
        item.bind_shape(shape)
        if shape is not None:
            self._widget_by_shape[id(shape)] = item
        # 位置钳制到内容区内（不落入阴影边距）
        item.move(max(origin.x(), view_pos.x()),
                  max(origin.y(), view_pos.y()))
        if fixed_ew is not None:
            item.set_forced_editor_width(fixed_ew)
        item.set_mouse_transparent(self._ctrl.current_tool != DrawTool.TEXT)
        item.show()
        self._items.append(item)
        return item

    def _rebuild_item_from_shape(self, shape: dict):
        sid = id(shape)
        item = self._widget_by_shape.get(sid)
        if item is not None:
            self._destroy_item(item)
        self._build_item_from_shape(shape, self._view_bounds())

    def _build_item_from_shape(self, shape: dict, view_bounds: QSize):
        host = self._ctrl.host
        zoom = max(0.001, host.edit_zoom())
        rect = self.text_shape_rect(shape)
        tl = host.canvas_to_view(rect.topLeft())
        fixed_ew = max(1, round(rect.width() * zoom - 2 * PADDING))
        item = self._build_item(
            shape,
            shape.get("text", ""),
            round(shape.get("font_size", self.font_size) * zoom),
            shape.get("font_family", self.font_family),
            shape.get("bold", False),
            shape.get("italic", False),
            shape["color"],
            tl, view_bounds, fixed_ew,
        )
        return item

    def _destroy_item(self, item: TextItem):
        if self._editing_item is item:
            self._editing_item = None
            self._editing_text_shape = None
            self._editing_text_before = None
        shape = item.shape
        if shape is not None:
            self._widget_by_shape.pop(id(shape), None)
        if item in self._items:
            self._items.remove(item)
        item.deleteLater()

    def sync_all_widgets(self):
        """以 shapes 为准同步常驻文本框：缺失则重建，几何/样式过期则重建。"""
        host = self._ctrl.host
        zoom = max(0.001, host.edit_zoom())
        view_bounds = self._view_bounds()
        seen = set()
        for shape in self._shapes:
            if shape.get("tool") != DrawTool.TEXT:
                continue
            sid = id(shape)
            seen.add(sid)
            item = self._widget_by_shape.get(sid)
            if item is not None and item is self._editing_item:
                continue
            if item is not None and self._widget_matches_shape(item, shape, zoom):
                continue
            if item is not None:
                self._destroy_item(item)
            self._build_item_from_shape(shape, view_bounds)
        for sid, item in list(self._widget_by_shape.items()):
            if sid not in seen and item is not self._editing_item:
                self._destroy_item(item)

    def _widget_matches_shape(self, item: TextItem, shape: dict,
                              zoom: float) -> bool:
        """控件视图几何 / 样式与 shape 派生值一致（差异→需要重建）。"""
        rect = self.text_shape_rect(shape)
        tl = self._ctrl.host.canvas_to_view(rect.topLeft())
        # 容差 1px：view↔canvas 往返舍入会导致贴边控件位置微差
        if (abs(item.x() - tl.x()) > 1 or abs(item.y() - tl.y()) > 1):
            return False
        ew = max(1, round(rect.width() * zoom - 2 * PADDING))
        if abs(item._editor.width() - ew) > 1.5:
            return False
        size = round(shape.get("font_size", self.font_size) * zoom)
        if abs(item._size - size) > 0.5:
            return False
        if item._family != shape.get("font_family", self.font_family):
            return False
        if (item._bold != shape.get("bold", False)
                or item._italic != shape.get("italic", False)):
            return False
        if item.text_color != QColor(shape.get("color", self._ctrl.current_color)):
            return False
        return True

    def clear_widgets(self):
        """销毁全部常驻文本框（宿主关闭 / 编辑状态重置时调用）。"""
        for item in list(self._items):
            item.deleteLater()
        self._items.clear()
        self._widget_by_shape.clear()
        self._editing_item = None
        self._editing_text_shape = None
        self._editing_text_before = None

    def set_mouse_transparency(self, transparent: bool):
        """工具切换时更新全部控件的鼠标穿透属性（TEXT 可交互，其它穿透）。"""
        for item in list(self._items):
            item.set_mouse_transparent(transparent)

    # ─── 形状工具 ──────────────────────────────
    def text_shape_rect(self, shape: dict) -> QRect:
        if "rect" in shape:
            return QRect(shape["rect"])
        font = QFont(
            shape.get("font_family", self.font_family),
            shape.get("font_size", self.font_size),
        )
        font.setBold(shape.get("bold", False))
        font.setItalic(shape.get("italic", False))
        fm = QFontMetrics(font)
        text = shape.get("text", "")
        lines = text.split("\n") or [""]
        width = max((fm.horizontalAdvance(line) for line in lines), default=0)
        height = fm.lineSpacing() * max(1, len(lines))
        base = shape["pos"]
        return QRect(base.x(), base.y() - fm.ascent(),
                     max(1, width), max(1, height))

    def hit_test(self, shape: dict, pos: QPoint) -> bool:
        return self.text_shape_rect(shape).adjusted(-3, -3, 3, 3).contains(pos)

    def draw(self, painter: QPainter, shape: dict):
        """离屏/导出绘制：与常驻控件同源的 QTextDocument 布局（WrapAnywhere）。"""
        pad = shape.get("pad", PADDING)
        rect = self.text_shape_rect(shape)
        font = QFont(
            shape.get("font_family", self.font_family),
            shape.get("font_size", self.font_size),
        )
        font.setBold(shape.get("bold", False))
        font.setItalic(shape.get("italic", False))

        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAnywhere)
        doc.setDefaultTextOption(option)
        doc.setPlainText(shape.get("text", ""))
        doc.setTextWidth(max(1.0, rect.width() - 2 * pad))

        cursor = QTextCursor(doc)
        cursor.select(QTextCursor.SelectionType.Document)
        fmt = QTextCharFormat()
        fmt.setForeground(shape["color"])
        cursor.mergeCharFormat(fmt)

        painter.save()
        painter.translate(rect.left() + pad, rect.top() + pad)
        doc.drawContents(painter)
        painter.restore()

    # ─── 内部：从常驻控件生成 shape dict（视图 → 画布） ───
    def _shape_from_item(self, item: TextItem, text: str,
                         source_shape: dict | None = None) -> dict:
        ctrl = self._ctrl
        host = ctrl.host
        zoom = max(0.001, host.edit_zoom())
        box = item.geometry()
        pos = host.view_to_canvas(box.topLeft())
        w = max(1, round(box.width() / zoom))
        h = max(1, round(box.height() / zoom))
        return {
            "tool": DrawTool.TEXT,
            "text": text,
            "pos": pos,
            "rect": QRect(pos.x(), pos.y(), w, h),
            "color": QColor(item.text_color),
            "width": source_shape.get("width", ctrl.pen_width)
                     if source_shape else ctrl.pen_width,
            "font_size": round(item._size / zoom),
            "font_family": item._family or self.font_family,
            "bold": item._bold,
            "italic": item._italic,
            "pad": PADDING / zoom,
        }

    # ─── 设置：字号 / 字体 / 粗细 / 斜体（编辑中同步到 item） ───
    def get_font(self) -> QFont:
        font = QFont(self.font_family, self.font_size)
        font.setBold(self.bold)
        font.setItalic(self.italic)
        return font

    def set_font_size(self, size: int):
        self.font_size = size
        self._default_font_size = size
        self._persist_defaults()
        item = self._live_editing_item()
        if item is not None:
            item.set_font_size(
                size * max(0.001, self._ctrl.host.edit_zoom()))

    def set_font_family(self, family: str):
        self.font_family = family
        self._default_font_family = family
        self._persist_defaults()
        item = self._live_editing_item()
        if item is not None:
            item.set_font_family(family)

    def set_bold(self, bold: bool):
        self.bold = bold
        self._default_bold = bold
        self._persist_defaults()
        item = self._live_editing_item()
        if item is not None:
            item.set_bold(bold)

    def set_italic(self, italic: bool):
        self.italic = italic
        self._default_italic = italic
        self._persist_defaults()
        item = self._live_editing_item()
        if item is not None:
            item.set_italic(italic)

    def set_color(self, color: QColor):
        item = self._live_editing_item()
        if item is not None:
            item.set_text_color(color)

    def _reflect_item_to_bar(self, item: TextItem):
        """编辑开始：设置栏显示被编辑 item 的样式（参考小项目 sync_toolbar）。"""
        zoom = max(0.001, self._ctrl.host.edit_zoom())
        self.font_size = int(round(item._size / zoom))
        self.font_family = item._family or self.font_family
        self.bold = item._bold
        self.italic = item._italic
        bar = self._ctrl.host.edit_bar_mgr
        if bar is not None:
            settings = bar.tool_settings
            if (settings is not None and settings.color_widget is not None
                    and settings.tool == DrawTool.TEXT):
                settings.color_widget.set_color_display(item.text_color)
            bar.sync_tool_settings()

    def _restore_bar_defaults(self):
        """编辑结束：设置栏恢复默认样式。"""
        self.font_size = self._default_font_size
        self.font_family = self._default_font_family
        self.bold = self._default_bold
        self.italic = self._default_italic
        bar = self._ctrl.host.edit_bar_mgr
        if bar is not None:
            settings = bar.tool_settings
            if (settings is not None and settings.color_widget is not None
                    and settings.tool == DrawTool.TEXT):
                settings.color_widget.set_color_display(self._ctrl.current_color)
            bar.sync_tool_settings()

    def _on_shapes_changed(self):
        """命令执行（push / undo / redo）后：刷新屏上显示与控件集合。"""
        self._ctrl.host.update()
        self.sync_all_widgets()

    # ─── 下拉列表数据提供 ─────────────────────
    def get_font_size_items(self) -> list[str]:
        return [str(i) for i in range(1, 101)]

    def get_font_family_items(self) -> list[str]:
        return [
            f for f in QFontDatabase.families()
            if QFontDatabase.isScalable(f) and not QFontDatabase.isPrivateFamily(f)
        ]

    def get_font_size_display(self) -> str:
        return f"{self.font_size} ▾"

    def get_font_family_display(self, max_width: int, fm: QFontMetrics) -> str:
        name = fm.elidedText(self.font_family, Qt.ElideRight, max_width - 22)
        return f"{name} ▾"

    def get_bold_tooltip(self) -> str:
        return (
            QCoreApplication.translate("TextAnnotationManager","文字粗细：粗（点击切换为细）") if self.bold
            else QCoreApplication.translate("TextAnnotationManager","文字粗细：细（点击切换为粗）")
        )

    def get_italic_tooltip(self) -> str:
        return (
            QCoreApplication.translate("TextAnnotationManager","文字样式：斜体（点击切换为正体）") if self.italic
            else QCoreApplication.translate("TextAnnotationManager","文字样式：正体（点击切换为斜体）")
        )