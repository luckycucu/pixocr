# pixocr/core/editing/hit_test.py
"""命中检测——纯函数模块。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF

from pixocr.core.editing.tools.editor import DrawTool
from pixocr.core.editing.tools.arrow import ArrowDrawer
from pixocr.core.editing.tools.shape import ShapeDrawer
from pixocr.core.editing.tools.mosaic import MosaicDrawer
from pixocr.core.editing.tools.marker import MarkerDrawer
from pixocr.core.editing.tools.pen import PenDrawer


def shape_at(shapes: list[dict], local_pos, text_mgr) -> dict | None:
    for shape in reversed(shapes):
        if hit_test_shape(shape, local_pos, text_mgr):
            return shape
    return None


def hit_test_shape(shape: dict, pos, text_mgr) -> bool:
    tool = shape["tool"]
    width = shape.get("width", 3)
    tol = max(4.0, width / 2 + 3)

    if tool == DrawTool.SHAPE:
        return ShapeDrawer.hit_test_shape(shape, pos)

    if tool == DrawTool.ARROW:
        start = QPointF(shape["start"])
        end = QPointF(shape["end"])
        style = shape.get("style", ArrowDrawer.Style.STANDARD_ARROW)
        tolerance = max(8.0, width * 2) if style == ArrowDrawer.Style.TAPERED_ARROW else None
        return ArrowDrawer.is_point_on_arrow(QPointF(pos), start, end, width, style, tolerance)

    if tool == DrawTool.PEN:
        return PenDrawer.hit_test(shape, pos, tol)

    if tool == DrawTool.MOSAIC:
        return MosaicDrawer.hit_test(shape, pos)

    if tool == DrawTool.MARKER:
        return MarkerDrawer.hit_test(shape, QPointF(pos))

    if tool == DrawTool.TEXT:
        return text_mgr.hit_test(shape, pos)

    return False


def point_segment_dist(p: QPointF, a: QPointF, b: QPointF) -> float:
    ax, ay = a.x(), a.y()
    dx, dy = b.x() - ax, b.y() - ay
    seg_sq = dx * dx + dy * dy
    if seg_sq < 1e-6:
        return math.hypot(p.x() - ax, p.y() - ay)
    t = max(0.0, min(1.0, ((p.x() - ax) * dx + (p.y() - ay) * dy) / seg_sq))
    return math.hypot(p.x() - (ax + t * dx), p.y() - (ay + t * dy))