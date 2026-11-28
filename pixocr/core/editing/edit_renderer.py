# pixocr/core/editing/edit_renderer.py
"""编辑模式绘制：底图 + 标注层叠画，以及「底图+标注」离屏合并输出。"""
from __future__ import annotations

from PySide6.QtGui import QPainter, QPen, QColor, QPainterPath, QImage
from PySide6.QtCore import Qt, QPointF, QRect

from pixocr.core.editing.tools.editor import DrawTool
from pixocr.core.editing.tools.arrow import ArrowDrawer
from pixocr.core.editing.tools.shape import ShapeDrawer, ShapeStyle
from pixocr.core.editing.tools.mosaic import MosaicDrawer
from pixocr.core.editing.tools.marker import MarkerDrawer
from pixocr.core.editing.tools.pen import PenDrawer


class EditRenderer:
    """编辑模式下的全部绘制逻辑（宿主无关）。"""

    BORDER_COLOR = QColor(0, 168, 255)

    def render(self, painter: QPainter, ctrl, host,
               draw_border: bool = True, draw_base: bool = True) -> None:
        """
        屏上渲染：host.render_setup() 建立变换后，
        在画布坐标下依次绘制底图 / 已保存形状 / 正在绘制的形状。

        draw_border: 是否绘制编辑边框（overlay 编辑态 False，annotation 层由遮罩提供边框）。
        draw_base: 是否绘制底图（overlay 截图态 False，底图已由遮罩绘制）。
        """
        painter.save()
        host.render_setup(painter)

        # 防御：清空宿主可能遗留的填充画刷（如遮罩层手柄留下的蓝色画刷），
        # 否则 drawPath 会用该画刷填充闭合路径（画笔画圈 → 圈内被填色）
        painter.setBrush(Qt.NoBrush)

        if draw_base and ctrl.edit_pixmap is not None and not ctrl.edit_pixmap.isNull():
            painter.drawPixmap(0, 0, ctrl.edit_pixmap)

        for shape in ctrl.shapes:
            if (shape is ctrl.text_mgr._editing_text_shape
                    or shape.get("tool") == DrawTool.TEXT):
                # 文字标注由常驻 TextItem 控件显示，不在此处绘制
                continue
            self.draw_shape(painter, shape, ctrl)

        # 标记工具：鼠标下方半透明预览（无标注时也需渲染，见宿主 _has_annotations）
        if (ctrl.current_tool == DrawTool.MARKER
                and ctrl.marker_preview_pos is not None
                and ctrl.selection_rect.contains(ctrl.marker_preview_pos)):
            painter.save()
            painter.setOpacity(0.45)
            self.draw_shape(
                painter,
                ctrl.build_marker_shape(QPointF(ctrl.marker_preview_pos)),
                ctrl,
            )
            painter.restore()

        if ctrl.drawing:
            self.draw_current(painter, ctrl)

        painter.restore()

        if draw_border:
            painter.setPen(QPen(self.BORDER_COLOR, 2))
            painter.drawRect(host.canvas_rect_in_view().adjusted(0, 0, -1, -1))

    @staticmethod
    def draw_shape(painter: QPainter, shape: dict, ctrl) -> None:
        tool = shape["tool"]

        if tool == DrawTool.SHAPE:
            ShapeDrawer.draw_shape(painter, shape)

        elif tool == DrawTool.ARROW:
            ArrowDrawer.draw(
                painter,
                QPointF(shape["start"]), QPointF(shape["end"]),
                shape["color"], shape["width"],
                shape.get("style", ArrowDrawer.Style.STANDARD_ARROW),
            )

        elif tool == DrawTool.PEN:
            PenDrawer.draw(painter, shape)

        elif tool == DrawTool.MOSAIC:
            MosaicDrawer.draw(
                painter, shape,
                ctrl.edit_image,
                ctrl.edit_pixmap.devicePixelRatio(),
            )

        elif tool == DrawTool.MARKER:
            MarkerDrawer.draw(painter, shape)

        elif tool == DrawTool.TEXT:
            ctrl.text_mgr.draw(painter, shape)

    # ── 正在绘制的临时形状 ────────────────────
    def draw_current(self, painter: QPainter, ctrl) -> None:
        color = ctrl.current_color
        width = ctrl.pen_width
        tool = ctrl.current_tool

        if tool == DrawTool.SHAPE:
            ShapeDrawer.draw(
                painter,
                QPointF(ctrl.draw_start), QPointF(ctrl.draw_end),
                color, width,
                style=ctrl.shape_style,
                filled=ctrl.shape_filled,
                radius=ctrl.shape_radius if ShapeStyle.is_rect(ctrl.shape_style) else 0.0,
            )
        elif tool == DrawTool.ARROW:
            ArrowDrawer.draw(
                painter,
                QPointF(ctrl.draw_start), QPointF(ctrl.draw_end),
                color, width, ctrl.arrow_style,
            )
        elif tool == DrawTool.PEN:
            PenDrawer.draw_current(
                painter, ctrl.pen_points,
                color, width, ctrl.pen_style,
            )
        elif tool == DrawTool.MOSAIC:
            MosaicDrawer.draw_preview(
                painter, ctrl.draw_start, ctrl.draw_end, ctrl.mosaic_size,
            )

    # ══════════════════════════════════════════
    # 离屏合成：「画布 + 贴图」合并为一张完整图片
    # ══════════════════════════════════════════
    @staticmethod
    def merge(ctrl, host, scale: float | None = None) -> "QPixmap":
        """
        将底图与全部标注合成一张 QPixmap（不含窗口边框 / 临标签）。

        Args:
            ctrl: EditController（提供 edit_pixmap / shapes）
            host: EditHost（提供 edit_zoom 默认缩放）
            scale: 输出缩放。None 时取 host.edit_zoom()（所见即所得）；
                   传 1.0 输出底图原始分辨率。
        """
        from PySide6.QtGui import QPixmap

        pm = ctrl.edit_pixmap
        if pm is None or pm.isNull():
            return QPixmap()

        dpr = pm.devicePixelRatio()
        # round 而非 int：非整数 DPR 下避免截断导致保存尺寸比选区显示小 1px
        bw = max(1, round(pm.width() / dpr))
        bh = max(1, round(pm.height() / dpr))
        if scale is None:
            scale = host.edit_zoom()

        # ★ QPixmap(w, h) 创建的是物理像素尺寸；按 dpr 放大后再 setDevicePixelRatio，
        #   保证逻辑尺寸 = 预期像素（否则在 dpr>1 屏幕上导出会缩小 dpr 倍）
        pw = max(1, round(bw * scale))
        ph = max(1, round(bh * scale))
        out = QPixmap(max(1, round(pw * dpr)), max(1, round(ph * dpr)))
        out.setDevicePixelRatio(dpr)

        painter = QPainter(out)
        painter.setRenderHint(QPainter.Antialiasing)
        if abs(scale - 1.0) > 0.001:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.scale(scale, scale)

        painter.drawPixmap(0, 0, pm)
        for shape in ctrl.shapes:
            if shape is ctrl.text_mgr._editing_text_shape:
                continue
            EditRenderer.draw_shape(painter, shape, ctrl)
        painter.end()
        return out

    @staticmethod
    def merge_region(ctrl, host, rect: QRect) -> "QPixmap":
        """
        将底图与全部标注合成为画布逻辑坐标 *rect* 指定的子区域。

        与 merge() 后再裁剪两步法等价（含相同的物理像素舍入规则），
        但只分配选区大小的输出画布——确认截图路径不再产生一次
        整桌面尺寸的离屏合成。
        """
        from PySide6.QtGui import QPixmap

        pm = ctrl.edit_pixmap
        if pm is None or pm.isNull():
            return QPixmap()

        dpr = pm.devicePixelRatio()
        # 物理像素舍入规则与 CaptureService._crop_from 保持一致
        phys = QRect(
            round(rect.x() * dpr), round(rect.y() * dpr),
            round(rect.width() * dpr), round(rect.height() * dpr),
        ).intersected(pm.rect())
        if phys.isEmpty():
            return QPixmap()

        out = QPixmap(phys.width(), phys.height())
        out.setDevicePixelRatio(dpr)

        painter = QPainter(out)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(-phys.x() / dpr, -phys.y() / dpr)
        painter.drawPixmap(0, 0, pm)
        for shape in ctrl.shapes:
            if shape is ctrl.text_mgr._editing_text_shape:
                continue
            EditRenderer.draw_shape(painter, shape, ctrl)
        painter.end()
        return out