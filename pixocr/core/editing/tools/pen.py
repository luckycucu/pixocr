# 画笔工具
"""
画笔编辑工具模块
支持两种画笔类型：铅笔（圆头实线）/ 记号笔（方头半透明）
"""

from __future__ import annotations

import math

from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath
from PySide6.QtCore import Qt, QPoint, QPointF, QT_TRANSLATE_NOOP, QCoreApplication


# ---------- 画笔样式定义 ----------
class PenStyle:
    """画笔样式管理（铅笔 / 记号笔）"""

    PENCIL = "pencil"   # 铅笔：圆头实线
    MARKER = "marker"   # 记号笔：方头半透明

    MARKER_ALPHA = 0.2  # 记号笔透明度

    _ALL = [PENCIL, MARKER]

    # 显示名仅用于 UI 展示（NOOP 包裹，取用时翻译）；样式键本身为存储标识
    _DISPLAY = {
        PENCIL: QT_TRANSLATE_NOOP("PenStyle", "铅笔"),
        MARKER: QT_TRANSLATE_NOOP("PenStyle", "记号笔"),
    }

    # ---------- 查询接口 ----------

    @classmethod
    def get_all_styles(cls) -> list[str]:
        return list(cls._ALL)

    @classmethod
    def get_display_name(cls, style: str) -> str:
        name = cls._DISPLAY.get(style)
        if name is None:
            name = QT_TRANSLATE_NOOP("PenStyle", "铅笔")
        return QCoreApplication.translate("PenStyle", name)

    @classmethod
    def from_display_name(cls, name: str) -> str | None:
        for style in cls._ALL:
            if cls.get_display_name(style) == name:
                return style
        return None


# ---------- 画笔绘制器 ----------
class PenDrawer:
    """画笔绘制 / 预览 / 命中检测（纯静态方法，无状态）"""

    @staticmethod
    def create_shape(
        points: list[QPoint],
        color: QColor,
        width: int,
        style: str,  # PenStyle.PENCIL 或 PenStyle.MARKER
    ) -> dict | None:
        """根据点序列创建画笔图形数据。"""
        if len(points) < 2:
            return None
        return {
            "points": list(points),
            "color": QColor(color),
            "width": width,
            "pen_style": style,
        }

    @staticmethod
    def draw(painter: QPainter, shape: dict) -> None:
        """渲染已确认的画笔标注。"""
        pts = shape.get("points", [])
        if len(pts) < 2:
            return

        color = shape["color"]
        width = shape["width"]
        style = shape.get("pen_style", PenStyle.PENCIL)

        painter.save()

        if style == PenStyle.MARKER:
            painter.setOpacity(PenStyle.MARKER_ALPHA)
            pen = QPen(color, width, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin)
        else:
            pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        painter.setPen(pen)
        path = PenDrawer._smooth_path([QPointF(p) for p in pts])
        painter.drawPath(path)

        painter.restore()

    @staticmethod
    def draw_current(
        painter: QPainter,
        points: list[QPoint],
        color: QColor,
        width: int,
        style: str,
    ) -> None:
        """绘制拖拽中的画笔预览。"""
        if len(points) < 2:
            return

        painter.save()

        if style == PenStyle.MARKER:
            painter.setOpacity(PenStyle.MARKER_ALPHA)
            pen = QPen(color, width, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin)
        else:
            pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        painter.setPen(pen)
        path = PenDrawer._smooth_path([QPointF(p) for p in points])
        painter.drawPath(path)

        painter.restore()

    @staticmethod
    def hit_test(shape: dict, pos, tolerance: float) -> bool:
        """判断逻辑坐标 *pos* 是否落在画笔路径上。"""
        pts = shape.get("points", [])
        if len(pts) < 2:
            return False
        p = QPointF(pos)
        return any(
            PenDrawer._point_segment_dist(p, QPointF(a), QPointF(b)) <= tolerance
            for a, b in zip(pts, pts[1:])
        )

    # ---------- 内部辅助 ----------

    @staticmethod
    def _smooth_path(points: list[QPointF]) -> QPainterPath:
        """中点二次贝塞尔平滑。"""
        path = QPainterPath()
        if len(points) < 2:
            return path
        path.moveTo(points[0])
        if len(points) == 2:
            path.lineTo(points[1])
            return path
        for i in range(1, len(points) - 1):
            mid = (points[i] + points[i + 1]) / 2
            path.quadTo(points[i], mid)
        path.lineTo(points[-1])
        return path

    @staticmethod
    def _point_segment_dist(p: QPointF, a: QPointF, b: QPointF) -> float:
        """点到线段的距离。"""
        ax, ay = a.x(), a.y()
        dx, dy = b.x() - ax, b.y() - ay
        seg_sq = dx * dx + dy * dy
        if seg_sq < 1e-6:
            return math.hypot(p.x() - ax, p.y() - ay)
        t = max(0.0, min(1.0, ((p.x() - ax) * dx + (p.y() - ay) * dy) / seg_sq))
        return math.hypot(p.x() - (ax + t * dx), p.y() - (ay + t * dy))