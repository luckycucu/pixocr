"""
圆圈数字标记工具
────────────────────────────────────────────
以 test/t1.py 原型为基准重构：
- 14 种圆圈样式 / 6 种数字类型 / 独立字体字形 / 半径·线宽·边距可调
- 编号 0~99 循环，起始值可设，当前编号由控制器维护
- 点击放置数字标记；绘制、命中、离屏导出共用同一绘制管线

依赖方向：core/editing/tools → 无环；不依赖 ui。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QPoint, QPointF, QRectF, Qt, QCoreApplication, QT_TRANSLATE_NOOP,
)
from PySide6.QtGui import (
    QPainter, QPen, QBrush, QColor, QFont, QFontMetrics,
    QFontDatabase, QPolygonF,
)

if TYPE_CHECKING:
    pass


# ═══════════════════════════════════════════════════
# 圆圈样式
# ═══════════════════════════════════════════════════
class CircleType(Enum):
    HOLLOW        = "空心圆（无填充）"
    FILLED        = "实心填充圆"
    SEMI_FILL     = "半透明填充圆"
    DOUBLE        = "双圈圆"
    DASHED        = "虚线圆"
    DOTTED        = "点线圆"
    BADGE         = "徽章圆（填充+白边）"
    SHADOW        = "阴影圆"
    HEX_HOLLOW    = "正6边形（无填充）"
    HEX_FILLED    = "正6边形（填充）"
    DODECA_HOLLOW = "正12边形（无填充）"
    DODECA_FILLED = "正12边形（填充）"
    STAR10_HOLLOW = "正10星形（无填充）"
    STAR10_FILLED = "正10星形（填充）"

    @property
    def display_name(self) -> str:
        """UI 展示名（按当前语言翻译；.value 仅作存储标识）"""
        return QCoreApplication.translate("CircleType", self.value)

    @staticmethod
    def from_name(name: str) -> "CircleType":
        try:
            return CircleType[name]
        except (KeyError, ValueError):
            return CircleType.HOLLOW

    @staticmethod
    def from_display_name(display: str) -> "CircleType | None":
        for ct in CircleType:
            if ct.display_name == display:
                return ct
        return None


# 供 pyside6-lupdate 提取的展示名翻译源（必须与上方枚举 value 保持一致）
_CIRCLE_TYPE_I18N_SOURCES = (
    QT_TRANSLATE_NOOP("CircleType", "空心圆（无填充）"),
    QT_TRANSLATE_NOOP("CircleType", "实心填充圆"),
    QT_TRANSLATE_NOOP("CircleType", "半透明填充圆"),
    QT_TRANSLATE_NOOP("CircleType", "双圈圆"),
    QT_TRANSLATE_NOOP("CircleType", "虚线圆"),
    QT_TRANSLATE_NOOP("CircleType", "点线圆"),
    QT_TRANSLATE_NOOP("CircleType", "徽章圆（填充+白边）"),
    QT_TRANSLATE_NOOP("CircleType", "阴影圆"),
    QT_TRANSLATE_NOOP("CircleType", "正6边形（无填充）"),
    QT_TRANSLATE_NOOP("CircleType", "正6边形（填充）"),
    QT_TRANSLATE_NOOP("CircleType", "正12边形（无填充）"),
    QT_TRANSLATE_NOOP("CircleType", "正12边形（填充）"),
    QT_TRANSLATE_NOOP("CircleType", "正10星形（无填充）"),
    QT_TRANSLATE_NOOP("CircleType", "正10星形（填充）"),
)


# ═══════════════════════════════════════════════════
# 数字类型
# ═══════════════════════════════════════════════════
class NumberType(Enum):
    ARABIC     = "阿拉伯数字 (0, 1, 2)"
    CHINESE    = "中文小写 (零, 一, 二)"
    CHINESE_UP = "中文大写 (零, 壹, 贰)"
    ROMAN      = "罗马数字 (N, I, II)"
    UPPER      = "大写字母 (@, A, B)"
    LOWER      = "小写字母 (@, a, b)"

    @property
    def example(self) -> str:
        """紧凑示例文本（设置栏按钮/下拉直接显示例子，不显示具体名称）。"""
        return {
            NumberType.ARABIC:     "0, 1, 2",
            NumberType.CHINESE:    "零, 一, 二",
            NumberType.CHINESE_UP: "零, 壹, 贰",
            NumberType.ROMAN:      "N, I, II",
            NumberType.UPPER:      "@, A, B",
            NumberType.LOWER:      "@, a, b",
        }[self]

    @property
    def display_name(self) -> str:
        """UI 展示名（按当前语言翻译；.value 仅作存储标识）"""
        return QCoreApplication.translate("NumberType", self.value)

    @staticmethod
    def from_name(name: str) -> "NumberType":
        try:
            return NumberType[name]
        except (KeyError, ValueError):
            return NumberType.ARABIC

    @staticmethod
    def from_display_name(display: str) -> "NumberType | None":
        for nt in NumberType:
            if nt.display_name == display:
                return nt
        return None

    @staticmethod
    def from_example(example: str) -> "NumberType | None":
        for nt in NumberType:
            if nt.example == example:
                return nt
        return None


# 供 pyside6-lupdate 提取的展示名翻译源（必须与上方枚举 value 保持一致）
_NUMBER_TYPE_I18N_SOURCES = (
    QT_TRANSLATE_NOOP("NumberType", "阿拉伯数字 (0, 1, 2)"),
    QT_TRANSLATE_NOOP("NumberType", "中文小写 (零, 一, 二)"),
    QT_TRANSLATE_NOOP("NumberType", "中文大写 (零, 壹, 贰)"),
    QT_TRANSLATE_NOOP("NumberType", "罗马数字 (N, I, II)"),
    QT_TRANSLATE_NOOP("NumberType", "大写字母 (@, A, B)"),
    QT_TRANSLATE_NOOP("NumberType", "小写字母 (@, a, b)"),
)


# ═══════════════════════════════════════════════════
# 数字格式转换（0~99）
# ═══════════════════════════════════════════════════
_CN = "零一二三四五六七八九"
_CN_UPPER = "零壹贰叁肆伍陆柒捌玖"


def to_chinese(n: int) -> str:
    if n == 0:
        return "零"
    if n <= 10:
        return "十" if n == 10 else _CN[n]
    if n < 20:
        return "十" + _CN[n % 10]
    if n < 100:
        t, o = divmod(n, 10)
        return _CN[t] + "十" + (_CN[o] if o else "")
    return str(n)


def to_chinese_upper(n: int) -> str:
    if n == 0:
        return "零"
    if n <= 10:
        return "拾" if n == 10 else _CN_UPPER[n]
    if n < 20:
        return "拾" + _CN_UPPER[n % 10]
    if n < 100:
        t, o = divmod(n, 10)
        return _CN_UPPER[t] + "拾" + (_CN_UPPER[o] if o else "")
    return str(n)


def to_roman(n: int) -> str:
    if n == 0:
        return "N"
    table = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
             (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
             (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    res = ""
    for v, s in table:
        while n >= v:
            res += s
            n -= v
    return res or "N"


def to_alpha(n: int) -> str:
    if n == 0:
        return "@"
    s, val = "", n
    while val > 0:
        val, r = divmod(val - 1, 26)
        s = chr(65 + r) + s
    return s


def number_text(n: int, nt: NumberType) -> str:
    return {
        NumberType.ARABIC:     str(n),
        NumberType.CHINESE:    to_chinese(n),
        NumberType.CHINESE_UP: to_chinese_upper(n),
        NumberType.ROMAN:      to_roman(n),
        NumberType.UPPER:      to_alpha(n),
        NumberType.LOWER:      to_alpha(n).lower(),
    }[nt]


# ═══════════════════════════════════════════════════
# 几何工具
# ═══════════════════════════════════════════════════
def _double_gap(radius: int, sw: float) -> float:
    if radius <= 25:
        return 1.0 if sw <= 3 else 1.5
    return 2.0 if sw <= 3 else 3.0


def _badge_white_width(radius: int) -> float:
    return 5.0 if radius <= 25 else 8.0


def _polygon_inradius(r: float, sides: int) -> float:
    return r * math.cos(math.pi / sides)


# 正10星形内顶点半径比例
_STAR_INNER_RATIO = 0.70

_POLYGON_SIDES = {
    CircleType.HEX_HOLLOW: 6,
    CircleType.HEX_FILLED: 6,
    CircleType.DODECA_HOLLOW: 12,
    CircleType.DODECA_FILLED: 12,
}

_STAR_TYPES = {CircleType.STAR10_HOLLOW, CircleType.STAR10_FILLED}


def inner_radius(m: "Marker") -> float:
    """文字安全区半径：按圆圈样式扣除线宽/内圈/白边等占用。"""
    r, sw, ct = float(m.radius), m.stroke_width, m.circle_type

    if ct == CircleType.DOUBLE:
        gap = _double_gap(m.radius, sw)
        inner_sw = max(sw * 0.6, 1.0)
        return r - sw / 2 - gap - inner_sw

    if ct == CircleType.BADGE:
        return r - _badge_white_width(m.radius) / 2 - sw / 2

    if ct in _POLYGON_SIDES:
        return _polygon_inradius(r, _POLYGON_SIDES[ct]) - sw / 2

    if ct in _STAR_TYPES:
        return r * _STAR_INNER_RATIO - sw / 2

    return r - sw / 2


# ═══════════════════════════════════════════════════
# 形状顶点生成
# ═══════════════════════════════════════════════════
def _make_polygon(cx, cy, r, sides) -> QPolygonF:
    pts = []
    offset = -math.pi / 2
    for i in range(sides):
        a = offset + 2 * math.pi * i / sides
        pts.append(QPointF(cx + r * math.cos(a), cy + r * math.sin(a)))
    return QPolygonF(pts)


def _make_star(cx, cy, outer_r, points=10) -> QPolygonF:
    """正 N 角星：交替取外顶点和内顶点，顶部对齐。"""
    inner_r = outer_r * _STAR_INNER_RATIO
    pts = []
    offset = -math.pi / 2
    total = points * 2
    for i in range(total):
        a = offset + math.pi * i / points
        rad = outer_r if i % 2 == 0 else inner_r
        pts.append(QPointF(cx + rad * math.cos(a),
                           cy + rad * math.sin(a)))
    return QPolygonF(pts)


# ═══════════════════════════════════════════════════
# 标记数据模型
# ═══════════════════════════════════════════════════
@dataclass
class Marker:
    pos: QPoint
    number: int
    circle_type: CircleType
    number_type: NumberType
    fill_color: QColor
    border_color: QColor
    text_color: QColor
    font_family: str
    bold: bool
    italic: bool
    radius: int
    padding: int = 2
    stroke_width: float = 2.0


# ═══════════════════════════════════════════════════
# 绘制（与 t1.py 同源）
# ═══════════════════════════════════════════════════
def draw_marker(p: QPainter, m: Marker):
    x, y, r = m.pos.x(), m.pos.y(), m.radius
    outer = QRectF(x - r, y - r, 2 * r, 2 * r)
    sw = m.stroke_width

    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    ct = m.circle_type

    # ---- 圆形 ----
    if ct == CircleType.HOLLOW:
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(outer)
    elif ct == CircleType.FILLED:
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(QBrush(m.fill_color))
        p.drawEllipse(outer)
    elif ct == CircleType.SEMI_FILL:
        c = QColor(m.fill_color)
        c.setAlpha(90)
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(QBrush(c))
        p.drawEllipse(outer)
    elif ct == CircleType.DOUBLE:
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(outer)
        gap = _double_gap(m.radius, sw)
        isw = max(sw * 0.6, 1.0)
        ir = r - sw / 2 - gap - isw / 2
        p.setPen(QPen(m.border_color, isw))
        p.drawEllipse(QRectF(x - ir, y - ir, 2 * ir, 2 * ir))
    elif ct == CircleType.DASHED:
        pen = QPen(m.border_color, sw, Qt.DashLine)
        pen.setDashPattern([6, 4])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(outer)
    elif ct == CircleType.DOTTED:
        p.setPen(QPen(m.border_color, sw, Qt.DotLine))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(outer)
    elif ct == CircleType.BADGE:
        ww = _badge_white_width(m.radius)
        p.setPen(QPen(QColor("white"), ww))
        p.setBrush(QBrush(m.fill_color))
        p.drawEllipse(outer)
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(outer)
    elif ct == CircleType.SHADOW:
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(0, 0, 0, 70)))
        p.drawEllipse(outer.translated(2.5, 3.5))
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(QBrush(m.fill_color))
        p.drawEllipse(outer)

    # ---- 多边形 ----
    elif ct in _POLYGON_SIDES:
        poly = _make_polygon(float(x), float(y), float(r), _POLYGON_SIDES[ct])
        filled = ct in (CircleType.HEX_FILLED, CircleType.DODECA_FILLED)
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(QBrush(m.fill_color) if filled else Qt.NoBrush)
        p.drawPolygon(poly)

    # ---- 星形 ----
    elif ct in _STAR_TYPES:
        star = _make_star(float(x), float(y), float(r), points=10)
        filled = (ct == CircleType.STAR10_FILLED)
        p.setPen(QPen(m.border_color, sw))
        p.setBrush(QBrush(m.fill_color) if filled else Qt.NoBrush)
        p.drawPolygon(star)

    p.restore()

    # ---- 数字自适应缩放 ----
    text = number_text(m.number, m.number_type)
    font = QFont(m.font_family)
    font.setBold(m.bold)
    font.setItalic(m.italic)
    avail_r = max(inner_radius(m) - m.padding, 4.0)
    lo, hi, best = 6, int(avail_r * 2.2), 6
    while lo <= hi:
        mid = (lo + hi) // 2
        font.setPixelSize(mid)
        fm = QFontMetrics(font)
        br = fm.tightBoundingRect(text)
        tw, th = max(br.width(), 1), max(br.height(), 1)
        if (tw / 2) ** 2 + (th / 2) ** 2 <= avail_r ** 2:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    font.setPixelSize(best)
    p.setFont(font)
    p.setPen(m.text_color)
    p.drawText(outer, Qt.AlignCenter, text)


# ═══════════════════════════════════════════════════
# pixocr shape 适配（dict 数据模型 ↔ Marker）
# ═══════════════════════════════════════════════════
class MarkerDrawer:
    """静态工具类：创建 shape / 绘制 / 命中检测。"""

    @staticmethod
    def create_shape(
        pos: QPointF,
        number: int,
        *,
        circle_type: CircleType,
        number_type: NumberType,
        fill_color: QColor,
        border_color: QColor,
        text_color: QColor,
        font_family: str,
        bold: bool,
        italic: bool,
        radius: int,
        padding: int,
        stroke_width: float,
    ) -> dict:
        return {
            "tool": "MARKER",
            "pos": QPointF(pos),
            "number": number,
            "circle_type": circle_type,
            "number_type": number_type,
            "fill_color": QColor(fill_color),
            "border_color": QColor(border_color),
            "text_color": QColor(text_color),
            "font_family": font_family,
            "bold": bold,
            "italic": italic,
            "radius": radius,
            "padding": padding,
            "stroke_width": stroke_width,
        }

    @staticmethod
    def to_marker(shape: dict) -> Marker:
        pos = shape["pos"]
        return Marker(
            pos=QPoint(round(pos.x()), round(pos.y())),
            number=shape["number"],
            circle_type=shape["circle_type"],
            number_type=shape["number_type"],
            fill_color=QColor(shape["fill_color"]),
            border_color=QColor(shape["border_color"]),
            text_color=QColor(shape["text_color"]),
            font_family=shape.get("font_family", "Arial"),
            bold=shape.get("bold", False),
            italic=shape.get("italic", False),
            radius=shape["radius"],
            padding=shape.get("padding", 2),
            stroke_width=shape.get("stroke_width", 2.0),
        )

    @staticmethod
    def draw(painter: QPainter, shape: dict) -> None:
        draw_marker(painter, MarkerDrawer.to_marker(shape))

    @staticmethod
    def hit_test(shape: dict, pos: QPointF) -> bool:
        cx, cy = shape["pos"].x(), shape["pos"].y()
        r = shape["radius"] + 4
        dx = pos.x() - cx
        dy = pos.y() - cy
        return (dx * dx + dy * dy) <= r * r

    @staticmethod
    def get_font_family_items() -> list[str]:
        return [
            f for f in QFontDatabase.families()
            if QFontDatabase.isScalable(f) and not QFontDatabase.isPrivateFamily(f)
        ]