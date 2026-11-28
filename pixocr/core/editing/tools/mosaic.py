# pixocr/core/editing/tools/mosaic.py

from PySide6.QtGui import QPainter, QColor, QPen, QImage
from PySide6.QtCore import Qt, QPoint, QRect, QT_TRANSLATE_NOOP, QCoreApplication


# ---------- 马赛克样式定义 ----------
class MosaicStyle:
    """马赛克样式管理（仅颜色模式；大小独立为数值参数）"""

    # ── 颜色模式 ──
    ORIGINAL  = "original"    # 原色
    GRAYSCALE = "grayscale"   # 黑白

    _ALL = [ORIGINAL, GRAYSCALE]

    # 显示名仅用于 UI 展示（NOOP 包裹，取用时翻译）；样式键本身为存储标识
    _DISPLAY = {
        ORIGINAL:  QT_TRANSLATE_NOOP("MosaicStyle", "原色"),
        GRAYSCALE: QT_TRANSLATE_NOOP("MosaicStyle", "黑白"),
    }

    # ── 大小参数范围 ──
    SIZE_MIN     = 2
    SIZE_MAX     = 24
    SIZE_STEP    = 2
    SIZE_DEFAULT = 6

    # ---------- 查询接口 ----------

    @classmethod
    def get_all_styles(cls) -> list[str]:
        return list(cls._ALL)

    @classmethod
    def get_display_name(cls, style: str) -> str:
        name = cls._DISPLAY.get(style)
        if name is None:
            name = QT_TRANSLATE_NOOP("MosaicStyle", "原色")
        return QCoreApplication.translate("MosaicStyle", name)

    @classmethod
    def from_display_name(cls, name: str) -> str | None:
        for style in cls._ALL:
            if cls.get_display_name(style) == name:
                return style
        return None

    # ---------- 辅助 ----------

    @classmethod
    def is_grayscale(cls, style: str) -> bool:
        """判断该样式是否为黑白（灰度）模式。"""
        return style == cls.GRAYSCALE

    @classmethod
    def clamp_size(cls, size: int) -> int:
        """将大小钳制到有效范围并对齐步进。"""
        size = max(cls.SIZE_MIN, min(cls.SIZE_MAX, size))
        # 对齐到步进（偶数）
        remainder = (size - cls.SIZE_MIN) % cls.SIZE_STEP
        if remainder != 0:
            size += cls.SIZE_STEP - remainder
        return max(cls.SIZE_MIN, min(cls.SIZE_MAX, size))


# ---------- 马赛克绘制器 ----------
class MosaicDrawer:
    """马赛克绘制 / 预览 / 命中检测（纯静态方法，无状态）"""

    PLACEHOLDER_COLOR = QColor(128, 128, 128)

    # ITU-R BT.601 灰度系数
    _R_COEF, _G_COEF, _B_COEF = 0.299, 0.587, 0.114

    @staticmethod
    def create_shape(
        start: QPoint,
        end: QPoint,
        style: str,              # MosaicStyle.ORIGINAL / GRAYSCALE
        size: int,               # 像素块大小 2-24
    ) -> dict | None:
        """根据拖拽起止点创建马赛克图形数据。"""
        if abs(end.x() - start.x()) < 2 and abs(end.y() - start.y()) < 2:
            return None
        return {
            "start": QPoint(start),
            "end": QPoint(end),
            "color": QColor(MosaicDrawer.PLACEHOLDER_COLOR),
            "width": 1,
            "mosaic_style": style,
            "mosaic_size": MosaicStyle.clamp_size(size),
        }

    @staticmethod
    def draw(
        painter: QPainter,
        shape: dict,
        source_image: QImage,
        dpr: float,
    ) -> None:
        """渲染已确认的马赛克标注。

        从 *source_image* 按块中心采样颜色，逐块填充。
        黑白模式下，采样颜色会经 BT.601 公式转为灰度。
        """
        if source_image is None or source_image.isNull():
            return

        rect = QRect(shape["start"], shape["end"]).normalized()
        ms = shape.get("mosaic_size", MosaicStyle.SIZE_DEFAULT)
        style = shape.get("mosaic_style", MosaicStyle.ORIGINAL)
        gray = MosaicStyle.is_grayscale(style)

        painter.save()
        painter.setPen(Qt.NoPen)

        for y in range(rect.top(), rect.bottom() + 1, ms):
            for x in range(rect.left(), rect.right() + 1, ms):
                # 采样块中心（物理像素坐标）
                px = int((x + ms // 2) * dpr)
                py = int((y + ms // 2) * dpr)
                px = min(max(px, 0), source_image.width() - 1)
                py = min(max(py, 0), source_image.height() - 1)

                color = source_image.pixelColor(px, py)

                # 黑白模式：转灰
                if gray:
                    g = int(
                        MosaicDrawer._R_COEF * color.red()
                        + MosaicDrawer._G_COEF * color.green()
                        + MosaicDrawer._B_COEF * color.blue()
                    )
                    color = QColor(g, g, g)

                painter.fillRect(
                    x, y,
                    min(ms, rect.right() + 1 - x),
                    min(ms, rect.bottom() + 1 - y),
                    color,
                )

        painter.restore()

    @staticmethod
    def draw_preview(
        painter: QPainter,
        start: QPoint,
        end: QPoint,
        size: int,               # 像素块大小
    ) -> None:
        """绘制拖拽中的马赛克预览（半透明填充 + 网格线提示块大小）。"""
        rect = QRect(start, end).normalized()
        ms = max(2, size)

        painter.save()
        painter.setPen(QPen(QColor(128, 128, 128), 1, Qt.DashLine))
        painter.setBrush(QColor(128, 128, 128, 60))
        painter.drawRect(rect)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(128, 128, 128, 120), 1, Qt.DotLine))
        for gx in range(rect.left() + ms, rect.right(), ms):
            painter.drawLine(gx, rect.top(), gx, rect.bottom())
        for gy in range(rect.top() + ms, rect.bottom(), ms):
            painter.drawLine(rect.left(), gy, rect.right(), gy)
        painter.restore()

    @staticmethod
    def hit_test(shape: dict, pos: QPoint) -> bool:
        """判断逻辑坐标 *pos* 是否落在马赛克矩形区域内。"""
        return QRect(shape["start"], shape["end"]).normalized().contains(pos)