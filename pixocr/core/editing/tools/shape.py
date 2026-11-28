# pixocr/core/editing/tools/shape.py

import math

from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPainterPath, QPolygonF
from PySide6.QtCore import Qt, QRect, QPoint, QPointF, QT_TRANSLATE_NOOP, QCoreApplication


class ShapeStyle:
    """形状样式枚举（矩形 / 圆形 / 三角形 / 菱形）"""

    RECT     = "rect"
    CIRCLE   = "circle"
    TRIANGLE = "triangle"
    DIAMOND  = "diamond"

    # 显示名仅用于 UI 展示（NOOP 包裹，取用时翻译）；样式键本身为存储标识
    STYLE_DISPLAY_NAMES: dict[str, str] = {
        RECT:     QT_TRANSLATE_NOOP("ShapeStyle", "矩形"),
        CIRCLE:   QT_TRANSLATE_NOOP("ShapeStyle", "圆形"),
        TRIANGLE: QT_TRANSLATE_NOOP("ShapeStyle", "三角形"),
        DIAMOND:  QT_TRANSLATE_NOOP("ShapeStyle", "菱形"),
    }

    # ------------------------------------------------------------------ #
    @classmethod
    def get_all_styles(cls) -> list[str]:
        return list(cls.STYLE_DISPLAY_NAMES.keys())

    @classmethod
    def get_display_name(cls, style: str) -> str:
        name = cls.STYLE_DISPLAY_NAMES.get(style)
        if name is None:
            return style
        return QCoreApplication.translate("ShapeStyle", name)

    @classmethod
    def from_display_name(cls, display_name: str) -> str | None:
        for style in cls.get_all_styles():
            if cls.get_display_name(style) == display_name:
                return style
        return None

    # ------------------------------------------------------------------ #
    @classmethod
    def is_rect(cls, style: str) -> bool:
        return style == cls.RECT

    @classmethod
    def is_circle(cls, style: str) -> bool:
        return style == cls.CIRCLE

    @classmethod
    def is_triangle(cls, style: str) -> bool:
        return style == cls.TRIANGLE

    @classmethod
    def is_diamond(cls, style: str) -> bool:
        return style == cls.DIAMOND


# ═══════════════════════════════════════════════════════════
#  绘制器
# ═══════════════════════════════════════════════════════════
class ShapeDrawer:
    """形状绘制器（矩形 / 圆形 / 三角形 / 菱形）"""

    class Style:
        RECT     = ShapeStyle.RECT
        CIRCLE   = ShapeStyle.CIRCLE
        TRIANGLE = ShapeStyle.TRIANGLE
        DIAMOND  = ShapeStyle.DIAMOND

    # 三角形顶点到基边的距离 = 边长 × √3/2（等边三角形）
    TRIANGLE_HEIGHT_RATIO = 0.8660254

    # ================================================================== #
    #  内部辅助
    # ================================================================== #
    @staticmethod
    def _calc_radius(rect: QRect, base_radius: float) -> float:
        """圆角半径不得超过短边的一半。"""
        short_side = min(rect.width(), rect.height())
        return max(0.0, min(base_radius, short_side / 2.0))

    @staticmethod
    def _rounded_path(rect: QRect, radius: float) -> QPainterPath:
        path = QPainterPath()
        path.addRoundedRect(float(rect.x()), float(rect.y()),
                            float(rect.width()), float(rect.height()),
                            radius, radius)
        return path

    @staticmethod
    def _polygon_path(points: list[QPointF]) -> QPainterPath:
        path = QPainterPath()
        path.addPolygon(QPolygonF(points))
        path.closeSubpath()
        return path

    @staticmethod
    def _triangle_vertices(start: QPointF, end: QPointF) -> list[QPointF]:
        """
        start→end 即三角形的一条边（基边），第三个顶点位于行进方向的**右侧**。

        顶点 = start + 右侧法向量 × (边长 × √3/2)，因此三角形绕基边中点自由旋转，
        可画出任意角度；左→右拖 → 顶点朝下，上→下拖 → 顶点朝左。
        拖拽退化（长度≈0）时返回空列表。
        """
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return []

        # 右侧法向量（屏幕坐标 y 向下，故为 (-dy, dx)）
        nx, ny = -dy / length, dx / length
        height = length * ShapeDrawer.TRIANGLE_HEIGHT_RATIO
        return [
            QPointF(start),
            QPointF(end),
            QPointF(start.x() + nx * height, start.y() + ny * height),
        ]

    @staticmethod
    def _triangle_polygon(start: QPointF, end: QPointF) -> QPolygonF:
        return QPolygonF(ShapeDrawer._triangle_vertices(start, end))

    @staticmethod
    def _triangle_path(start: QPointF, end: QPointF) -> QPainterPath:
        vertices = ShapeDrawer._triangle_vertices(start, end)
        if not vertices:
            return QPainterPath()
        return ShapeDrawer._polygon_path(vertices)

    @staticmethod
    def _diamond_polygon(rect: QRect) -> QPolygonF:
        top    = QPointF(rect.x() + rect.width() / 2.0, float(rect.y()))
        right  = QPointF(rect.x() + rect.width(), rect.y() + rect.height() / 2.0)
        bottom = QPointF(rect.x() + rect.width() / 2.0, rect.y() + rect.height())
        left   = QPointF(float(rect.x()), rect.y() + rect.height() / 2.0)
        return QPolygonF([top, right, bottom, left])

    @staticmethod
    def _diamond_path(rect: QRect) -> QPainterPath:
        path = QPainterPath()
        path.addPolygon(ShapeDrawer._diamond_polygon(rect))
        path.closeSubpath()
        return path

    @staticmethod
    def _make_rect(start: QPointF, end: QPointF) -> QRect:
        return QRect(
            QPoint(int(start.x()), int(start.y())),
            QPoint(int(end.x()),   int(end.y())),
        ).normalized()

    # ================================================================== #
    #  绘制
    # ================================================================== #
    @staticmethod
    def draw(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int,
        style: str = ShapeStyle.RECT,
        filled: bool = False,
        radius: float = 0.0,
    ) -> None:
        rect = ShapeDrawer._make_rect(start, end)

        # ---------- 画笔 ---------- #
        pen = QPen(color, width)
        if ShapeStyle.is_circle(style):
            pen.setJoinStyle(Qt.RoundJoin)
        else:
            pen.setJoinStyle(Qt.MiterJoin)
            # 等边三角形顶角 60°，斜接比为 1/sin(30°)=2.0；沿用矩形/菱形的 2.0
            # 会把顶点削平，故三角形单独放宽
            pen.setMiterLimit(4.0 if ShapeStyle.is_triangle(style) else 2.0)
        painter.setPen(pen)

        # ---------- 画刷 ---------- #
        if filled:
            painter.setBrush(QBrush(color))
        else:
            painter.setBrush(Qt.NoBrush)

        # ---------- 按形状分发 ---------- #
        if ShapeStyle.is_circle(style):
            painter.drawEllipse(rect)

        elif ShapeStyle.is_triangle(style):
            # 三角形用原始 start/end（方向信息），不做外接矩形归一化
            painter.drawPolygon(ShapeDrawer._triangle_polygon(start, end))

        elif ShapeStyle.is_diamond(style):
            painter.drawPolygon(ShapeDrawer._diamond_polygon(rect))

        elif ShapeStyle.is_rect(style):
            if radius > 0:
                r = ShapeDrawer._calc_radius(rect, radius)
                painter.drawRoundedRect(rect, r, r)
            else:
                painter.drawRect(rect)
        else:
            painter.drawRect(rect)

        painter.setBrush(Qt.NoBrush)

    # ================================================================== #
    #  命中检测
    # ================================================================== #
    @staticmethod
    def is_point_on_shape(
        point: QPointF,
        start: QPointF,
        end: QPointF,
        width: int,
        style: str = ShapeStyle.RECT,
        filled: bool = False,
        tolerance: float | None = None,
        radius: float = 0.0,
    ) -> bool:
        rect = ShapeDrawer._make_rect(start, end)

        if ShapeStyle.is_circle(style):
            return ShapeDrawer._hit_circle(point, rect, width, filled, tolerance)

        if ShapeStyle.is_triangle(style):
            return ShapeDrawer._hit_triangle(point, start, end, width, filled, tolerance)

        if ShapeStyle.is_diamond(style):
            return ShapeDrawer._hit_polygon(point, rect, width, filled, tolerance,
                                            ShapeDrawer._diamond_path)

        # ── 矩形（含圆角） ── #
        pos = QPoint(int(point.x()), int(point.y()))

        if filled:
            if radius > 0:
                r = ShapeDrawer._calc_radius(rect, radius)
                outer_rect = rect.adjusted(-2, -2, 2, 2)
                r_outer = ShapeDrawer._calc_radius(outer_rect, r + 2)
                path = ShapeDrawer._rounded_path(outer_rect, r_outer)
                return path.contains(QPointF(pos))
            else:
                return rect.adjusted(-2, -2, 2, 2).contains(pos)

        # 边框模式
        tol = tolerance if tolerance is not None else max(4.0, width / 2 + 3)
        t = int(tol)

        if radius > 0:
            r = ShapeDrawer._calc_radius(rect, radius)
            outer_rect = rect.adjusted(-t, -t, t, t)
            inner_rect = rect.adjusted(t, t, -t, -t)
            r_outer = ShapeDrawer._calc_radius(outer_rect, r + t)
            r_inner = ShapeDrawer._calc_radius(inner_rect, max(0, r - t))
            outer_path = ShapeDrawer._rounded_path(outer_rect, r_outer)
            inner_path = ShapeDrawer._rounded_path(inner_rect, r_inner)
            return outer_path.contains(QPointF(pos)) and not inner_path.contains(QPointF(pos))
        else:
            outer = rect.adjusted(-t, -t, t, t)
            inner = rect.adjusted(t, t, -t, -t)
            return outer.contains(pos) and not inner.contains(pos)

    # ------------------------------------------------------------------ #
    @staticmethod
    def _hit_circle(
        point: QPointF, rect: QRect, width: int,
        filled: bool, tolerance: float | None,
    ) -> bool:
        cx = rect.x() + rect.width() / 2.0
        cy = rect.y() + rect.height() / 2.0
        rx = rect.width() / 2.0
        ry = rect.height() / 2.0
        if rx <= 0 or ry <= 0:
            return False

        px = point.x() - cx
        py = point.y() - cy

        if filled:
            expand = 2.0
            rx_o, ry_o = rx + expand, ry + expand
            return (px / rx_o) ** 2 + (py / ry_o) ** 2 <= 1.0
        else:
            tol = tolerance if tolerance is not None else max(4.0, width / 2 + 3)
            rx_outer, ry_outer = rx + tol, ry + tol
            rx_inner, ry_inner = max(0.0, rx - tol), max(0.0, ry - tol)
            in_outer = (px / rx_outer) ** 2 + (py / ry_outer) ** 2 <= 1.0
            if rx_inner > 0 and ry_inner > 0:
                in_inner = (px / rx_inner) ** 2 + (py / ry_inner) ** 2 <= 1.0
            else:
                in_inner = False
            return in_outer and not in_inner

    # ------------------------------------------------------------------ #
    @staticmethod
    def _point_segment_dist(p: QPointF, a: QPointF, b: QPointF) -> float:
        """点到线段的最短距离。"""
        ax, ay = a.x(), a.y()
        dx, dy = b.x() - ax, b.y() - ay
        seg_sq = dx * dx + dy * dy
        if seg_sq < 1e-9:
            return math.hypot(p.x() - ax, p.y() - ay)
        t = max(0.0, min(1.0, ((p.x() - ax) * dx + (p.y() - ay) * dy) / seg_sq))
        return math.hypot(p.x() - (ax + t * dx), p.y() - (ay + t * dy))

    @staticmethod
    def _border_distance(points: list[QPointF], point: QPointF) -> float:
        """点到多边形边界的最短距离（顶点间闭合）。"""
        n = len(points)
        return min(
            ShapeDrawer._point_segment_dist(point, points[i], points[(i + 1) % n])
            for i in range(n)
        )

    @staticmethod
    def _hit_triangle(
        point: QPointF, start: QPointF, end: QPointF, width: int,
        filled: bool, tolerance: float | None,
    ) -> bool:
        """
        三角形命中检测：逐边距离判定。

        三角形已脱离外接矩形，不能再用 rect.adjusted(±t) 构造内外多边形，
        故直接按到三条边的最短距离判定（旋转后依然精确）。
        """
        vertices = ShapeDrawer._triangle_vertices(start, end)
        if len(vertices) < 3:
            return False

        if filled:
            # 与旧实现 rect.adjusted(-2,-2,2,2) 的外扩容差保持一致
            expand = 2.0
            if ShapeDrawer._polygon_path(vertices).contains(point):
                return True
            return ShapeDrawer._border_distance(vertices, point) <= expand

        tol = tolerance if tolerance is not None else max(4.0, width / 2 + 3)
        return ShapeDrawer._border_distance(vertices, point) <= tol

    # ------------------------------------------------------------------ #
    @staticmethod
    def _hit_polygon(
        point: QPointF, rect: QRect, width: int,
        filled: bool, tolerance: float | None,
        path_builder,
    ) -> bool:
        if filled:
            outer_rect = rect.adjusted(-2, -2, 2, 2)
            return path_builder(outer_rect).contains(point)
        else:
            tol = tolerance if tolerance is not None else max(4.0, width / 2 + 3)
            t = int(tol)
            outer_rect = rect.adjusted(-t, -t, t, t)
            inner_rect = rect.adjusted(t, t, -t, -t)

            if not path_builder(outer_rect).contains(point):
                return False
            if inner_rect.width() > 0 and inner_rect.height() > 0:
                if path_builder(inner_rect).contains(point):
                    return False
            return True

    # ================================================================== #
    #  图形数据创建
    # ================================================================== #
    @staticmethod
    def create_shape(
        start: QPoint,
        end: QPoint,
        color: QColor,
        width: int,
        style: str = ShapeStyle.RECT,
        filled: bool = False,
        radius: float = 0.0,
        min_size: int = 2,
    ) -> dict | None:
        if abs(end.x() - start.x()) < min_size and abs(end.y() - start.y()) < min_size:
            return None

        shape: dict = {
            "tool": "shape",
            "start": start,
            "end": end,
            "color": QColor(color),
            "width": width,
            "style": style,
            "filled": filled,
        }
        # 圆角仅对矩形有意义
        if ShapeStyle.is_rect(style) and radius > 0:
            shape["radius"] = radius

        return shape

    # ================================================================== #
    #  从 shape dict 绘制
    # ================================================================== #
    @staticmethod
    def draw_shape(painter: QPainter, shape: dict) -> None:
        ShapeDrawer.draw(
            painter,
            QPointF(shape["start"]),
            QPointF(shape["end"]),
            shape["color"],
            shape.get("width", 3),
            shape.get("style", ShapeStyle.RECT),
            shape.get("filled", False),
            shape.get("radius", 0.0),
        )

    @staticmethod
    def hit_test_shape(shape: dict, pos: QPoint) -> bool:
        return ShapeDrawer.is_point_on_shape(
            QPointF(pos),
            QPointF(shape["start"]),
            QPointF(shape["end"]),
            shape.get("width", 3),
            shape.get("style", ShapeStyle.RECT),
            shape.get("filled", False),
            radius=shape.get("radius", 0.0),
        )