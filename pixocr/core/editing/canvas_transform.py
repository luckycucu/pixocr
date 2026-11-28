# pixocr/core/editing/canvas_transform.py
"""
标注（shapes）矢量变换 —— 90°/180° 旋转与水平/垂直翻转。

贴图旋转 / 翻转时，底图（base_pixmap）与标注画布必须同步变换，
保持标注可继续编辑（矢量数据保真，而非栅格化烧录）。
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect

from pixocr.core.editing.tools.editor import DrawTool

# 变换模式
ROT_CW = "cw"      # 顺时针 90°
ROT_CCW = "ccw"    # 逆时针 90°
ROT_180 = "180"    # 旋转 180°
FLIP_H = "fh"      # 水平翻转（左右镜像）
FLIP_V = "fv"      # 垂直翻转（上下镜像）


def _map_point(p, w: int, h: int, mode: str) -> QPoint:
    """将画布坐标点 p（旧尺寸 w×h）映射到新画布。p: QPoint / QPointF。"""
    x, y = float(p.x()), float(p.y())
    if mode == ROT_CW:
        # (x, y) → (h-1-y, x)，新尺寸 h×w
        return QPoint(round(h - 1 - y), round(x))
    if mode == ROT_CCW:
        # (x, y) → (y, w-1-x)，新尺寸 h×w
        return QPoint(round(y), round(w - 1 - x))
    if mode == ROT_180:
        return QPoint(round(w - 1 - x), round(h - 1 - y))
    if mode == FLIP_H:
        return QPoint(round(w - 1 - x), round(y))
    if mode == FLIP_V:
        return QPoint(round(x), round(h - 1 - y))
    return QPoint(round(x), round(y))


def _map_rect(rect: QRect, w: int, h: int, mode: str) -> QRect:
    """将矩形映射到新画布（保持左上右下归一化）。"""
    tl = _map_point(rect.topLeft(), w, h, mode)
    br = _map_point(rect.bottomRight(), w, h, mode)
    x1, x2 = min(tl.x(), br.x()), max(tl.x(), br.x())
    y1, y2 = min(tl.y(), br.y()), max(tl.y(), br.y())
    return QRect(x1, y1, x2 - x1 + 1, y2 - y1 + 1)


def transform_shapes(shapes: list[dict], w: int, h: int, mode: str) -> None:
    """
    原地变换 shapes 坐标。

    Args:
        shapes: 标注数据列表（EditController.shapes 或 PinWindow 画布）
        w, h: 变换前画布尺寸（底图逻辑尺寸）
        mode: ROT_CW / ROT_CCW / ROT_180 / FLIP_H / FLIP_V
    """
    for s in shapes:
        tool = s.get("tool")

        if tool in (DrawTool.SHAPE, DrawTool.ARROW, DrawTool.MOSAIC):
            if "start" in s:
                s["start"] = _map_point(s["start"], w, h, mode)
            if "end" in s:
                s["end"] = _map_point(s["end"], w, h, mode)

        elif tool == DrawTool.PEN:
            s["points"] = [_map_point(p, w, h, mode) for p in s.get("points", [])]

        elif tool == DrawTool.MARKER:
            if "pos" in s:
                s["pos"] = _map_point(s["pos"], w, h, mode)

        elif tool == DrawTool.TEXT:
            if "pos" in s:
                s["pos"] = _map_point(s["pos"], w, h, mode)
            if "rect" in s:
                s["rect"] = _map_rect(s["rect"], w, h, mode)