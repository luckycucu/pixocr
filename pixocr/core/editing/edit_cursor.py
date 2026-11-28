# pixocr/core/editing/edit_cursor.py
"""
编辑工具光标工厂。
- build_cross_dot_cursor: 圆形 + 上下左右四线十字（形状/箭头/画笔 选中态，对标主流截图软件）
- build_pen_cursor: 亮白边透明圆形 + 十字线光标（画笔按住绘制态）
标记工具不再使用圆形光标：由画布上的半透明预览标记承担视觉。
直径直接取画布像素设置值（不随贴图缩放比例放大），钳制在系统光标尺寸上限内。
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap

# 系统光标位图最大边长（Windows 支持 256，保守取 128）
_MAX_CURSOR_SIZE = 128
# 光标外圈留白（保证热点精确居中）
_PADDING = 4
# 十字线与圆之间的间距
_CROSS_GAP = 3
# 十字线可见长度
_CROSS_ARM = 10


def _clamp_diameter(diameter: float) -> int:
    return max(2, min(_MAX_CURSOR_SIZE, int(round(diameter))))


def _draw_arms(painter: QPainter, cx: float, cy: float, d: float,
               outline: QColor, inner: QColor) -> None:
    """上下左右四线十字：外描边 + 内芯同色，线与圆保持间距。"""
    r = d / 2
    start = r + _CROSS_GAP
    end = start + _CROSS_ARM
    arms = [
        (QPointF(cx, cy - end), QPointF(cx, cy - start)),  # 上
        (QPointF(cx, cy + start), QPointF(cx, cy + end)),  # 下
        (QPointF(cx - end, cy), QPointF(cx - start, cy)),  # 左
        (QPointF(cx + start, cy), QPointF(cx + end, cy)),  # 右
    ]
    painter.setPen(QPen(outline, 3.0))
    painter.setBrush(Qt.NoBrush)
    for a, b in arms:
        painter.drawLine(a, b)
    painter.setPen(QPen(inner, 1.4))
    for a, b in arms:
        painter.drawLine(a, b)


def build_cross_dot_cursor(color: QColor, diameter: float) -> QCursor:
    """填充颜色的圆形光标 + 上下左右四线组成十字（线与圆同色，保持间距）。"""
    d = _clamp_diameter(diameter)
    half = d / 2 + _CROSS_GAP + _CROSS_ARM
    size = int(round(half * 2)) + _PADDING * 2
    cx = cy = size / 2
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)

    c = QColor(color)
    # 对比描边色：深色填充配白边、浅色填充配黑边，保证任何背景可见
    if c.lightness() < 128:
        outline = QColor(255, 255, 255, 200)
    else:
        outline = QColor(0, 0, 0, 160)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)

    # ── 十字线：与圆同色，外加对比描边 ──
    _draw_arms(painter, cx, cy, d, outline, c)

    # ── 中心圆：填充设置颜色 + 对比描边 ──
    painter.setPen(QPen(outline, 1.2))
    painter.setBrush(c)
    painter.drawEllipse(QPointF(cx, cy), d / 2, d / 2)
    painter.end()

    return QCursor(pm, size // 2, size // 2)


def build_dot_cursor(color: QColor, diameter: float) -> QCursor:
    """纯填充设置颜色的圆形光标（标记 选中态，直径 = 标记圆直径）。"""
    d = _clamp_diameter(diameter)
    size = d + _PADDING * 2
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)

    # 对比描边：深色填充配白边、浅色填充配黑边，保证任何背景可见
    c = QColor(color)
    if c.lightness() < 128:
        outline = QColor(255, 255, 255, 200)
    else:
        outline = QColor(0, 0, 0, 160)

    center = QPointF(size / 2, size / 2)
    painter.setPen(QPen(outline, 1.2))
    painter.setBrush(c)
    painter.drawEllipse(center, d / 2, d / 2)
    painter.end()

    return QCursor(pm, size // 2, size // 2)


def build_pen_cursor(diameter: float) -> QCursor:
    """亮白边透明圆形 + 十字线光标（画笔按住移动时的预览）。"""
    d = _clamp_diameter(diameter)
    half = d / 2 + _CROSS_GAP + _CROSS_ARM
    size = int(round(half * 2)) + _PADDING * 2
    cx = cy = size / 2
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)

    # ── 十字线：亮白内芯 + 黑描边（保证亮背景下可见） ──
    _draw_arms(painter, cx, cy, d, QColor(0, 0, 0, 120), QColor(255, 255, 255, 230))

    center = QPointF(cx, cy)

    # 外层半透明黑描边（保证白边在亮背景下可见）
    painter.setPen(QPen(QColor(0, 0, 0, 120), 3.0))
    painter.setBrush(Qt.NoBrush)
    painter.drawEllipse(center, d / 2, d / 2)

    # 亮白内环
    painter.setPen(QPen(QColor(255, 255, 255, 230), 1.5))
    painter.drawEllipse(center, max(1.0, d / 2 - 1.0), max(1.0, d / 2 - 1.0))
    painter.end()

    return QCursor(pm, size // 2, size // 2)
