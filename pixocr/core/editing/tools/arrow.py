# pixocr/core/editing/tools/arrow.py
import math
from typing import Optional
from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QPolygonF
from PySide6.QtCore import Qt, QT_TRANSLATE_NOOP, QCoreApplication


class ArrowDrawer:
    """箭头绘制工具类，支持多种箭头样式"""

    class Style:
        """箭头样式常量"""
        STANDARD_ARROW  = "standard"       # ➡ 标准箭头
        SOLID_LINE      = "solid"          # ─ 仅实线（无箭头）
        TAPERED_ARROW   = "tapered"        # ▶ 锥形箭头
        FISH_TAIL_ARROW = "fish_tail"      # ➤ 鱼尾箭头
        V_ARROW         = "v"              # > V 形箭头
        DIAMOND_ARROW   = "diamond"        # ◆ 实心菱形箭头

    def __init__(self):
        """初始化箭头绘制器"""
        pass

    @staticmethod
    def draw(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int = 2,
        style: str = Style.STANDARD_ARROW,
        head_size: Optional[float] = None
    ) -> None:
        """
        绘制箭头

        Args:
            painter: QPainter 对象
            start: 起点
            end: 终点
            color: 箭头颜色
            width: 线宽
            style: 箭头样式
            head_size: 箭头头部大小（None 则自动计算）
        """
        if style == ArrowDrawer.Style.TAPERED_ARROW:
            ArrowDrawer._draw_tapered_arrow(painter, start, end, color, width, head_size)
        elif style == ArrowDrawer.Style.SOLID_LINE:
            ArrowDrawer._draw_solid_line(painter, start, end, color, width)
        elif style == ArrowDrawer.Style.FISH_TAIL_ARROW:
            ArrowDrawer._draw_fish_tail_arrow(painter, start, end, color, width, head_size)
        elif style == ArrowDrawer.Style.V_ARROW:
            ArrowDrawer._draw_v_arrow(painter, start, end, color, width, head_size)
        elif style == ArrowDrawer.Style.DIAMOND_ARROW:
            ArrowDrawer._draw_diamond_arrow(painter, start, end, color, width, head_size)
        else:  # STANDARD_ARROW
            ArrowDrawer._draw_standard_arrow(painter, start, end, color, width, head_size)

    # ------------------------------------------------------------------
    # 标准箭头（实心三角）
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_standard_arrow(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int,
        head_size: Optional[float] = None
    ) -> None:
        """绘制标准箭头（带线条和三角箭头头部）"""
        if head_size is None:
            head_size = ArrowDrawer._calculate_head_size(width)

        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return

        head_size = min(head_size, length * 0.6)
        ux, uy = dx / length, dy / length

        line_end = QPointF(
            end.x() - ux * head_size,
            end.y() - uy * head_size
        )

        painter.setPen(QPen(color, width))
        painter.drawLine(start, line_end)

        ArrowDrawer._draw_arrow_head(painter, end, line_end, color, head_size, width)

    # ------------------------------------------------------------------
    # 实线
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_solid_line(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int
    ) -> None:
        """绘制实线（无箭头）"""
        painter.setPen(QPen(color, width))
        painter.drawLine(start, end)

    # ------------------------------------------------------------------
    # 鱼尾箭头
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_fish_tail_arrow(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int,
        head_size: Optional[float] = None
    ) -> None:
        """
        绘制鱼尾箭头
        头部固定大小（max(14, width*4)），不随长度收缩：
        即使极短片段（1px）也完整显示鱼尾，尖端贴住 end。
        """
        if head_size is None:
            head_size = ArrowDrawer._calculate_head_size(width)

        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return

        ux, uy = dx / length, dy / length
        px, py = -uy, ux

        base = QPointF(
            end.x() - ux * head_size,
            end.y() - uy * head_size
        )

        half_width  = max(head_size * 0.55, width * 1.5)
        notch_depth = head_size * 0.45

        left_wing = QPointF(
            base.x() + px * half_width,
            base.y() + py * half_width
        )
        right_wing = QPointF(
            base.x() - px * half_width,
            base.y() - py * half_width
        )
        notch = QPointF(
            base.x() + ux * notch_depth,
            base.y() + uy * notch_depth
        )

        painter.setPen(QPen(color, width))
        painter.drawLine(start, notch)

        polygon = QPolygonF([end, left_wing, notch, right_wing])
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(polygon)
        painter.setBrush(Qt.NoBrush)

    # ------------------------------------------------------------------
    # V形箭头
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_v_arrow(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int,
        head_size: Optional[float] = None
    ) -> None:
        """
        绘制 V 形箭头：
        - 直线从 start 画到 end（尖端）
        - V 形两翼从 end 向后展开
        """
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return

        ux, uy = dx / length, dy / length
        px, py = -uy, ux

        if head_size is None:
            head_size = ArrowDrawer._calculate_head_size(width)
        head_size = min(head_size, length * 0.6)

        half_width = max(head_size * 0.5, width * 1.5)

        left_wing = QPointF(
            end.x() - ux * head_size + px * half_width,
            end.y() - uy * head_size + py * half_width,
        )
        right_wing = QPointF(
            end.x() - ux * head_size - px * half_width,
            end.y() - uy * head_size - py * half_width,
        )

        pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)

        painter.drawLine(start, end)
        painter.drawLine(left_wing, end)
        painter.drawLine(right_wing, end)

    # ------------------------------------------------------------------
    # 菱形箭头（实心菱形 ◆）
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_diamond_arrow(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int,
        head_size: Optional[float] = None
    ) -> None:
        """
        绘制菱形箭头：直线 + 实心菱形头部（◆）
        菱形前顶点精确落在 end（鼠标位置），直线画到菱形中心被覆盖。
        短距离时头部有最小可见尺寸，避免菱形过小看似直线。
        """
        if head_size is None:
            head_size = ArrowDrawer._calculate_head_size(width)

        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return

        head_size = ArrowDrawer._diamond_head_size(width, length, head_size)

        ux, uy = dx / length, dy / length
        px, py = -uy, ux

        # 菱形参数
        diamond_half_width  = head_size * 0.35   # 菱形半宽（垂直方向）
        diamond_half_length = head_size * 0.5    # 菱形半长（沿箭头方向）

        # 菱形中心点：使前顶点正好落在 end
        center = QPointF(
            end.x() - ux * diamond_half_length,
            end.y() - uy * diamond_half_length
        )

        # 绘制直线（从起点到菱形中心）
        painter.setPen(QPen(color, width))
        painter.drawLine(start, center)

        # 构建实心菱形（四个顶点）
        polygon = QPolygonF([
            # 后顶点（靠近起点方向）
            QPointF(center.x() - ux * diamond_half_length, center.y() - uy * diamond_half_length),
            # 上顶点（垂直方向偏移）
            QPointF(center.x() + px * diamond_half_width, center.y() + py * diamond_half_width),
            # 前顶点（靠近终点方向）
            QPointF(center.x() + ux * diamond_half_length, center.y() + uy * diamond_half_length),
            # 下顶点（垂直方向偏移）
            QPointF(center.x() - px * diamond_half_width, center.y() - py * diamond_half_width),
        ])

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(polygon)
        painter.setBrush(Qt.NoBrush)

    # ------------------------------------------------------------------
    # 锥形箭头
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_tapered_arrow(
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        width: int,
        head_size: Optional[float] = None
    ) -> None:
        """
        绘制锥形箭头：
        - 起点固定 2px（始终尖锐）
        - 头部随线宽增大而变胖
        - 箭身使用二次缓入曲线平滑渐变
        """
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return

        ux, uy = dx / length, dy / length   # 单位方向向量
        px, py = -uy, ux                     # 单位法向量

        # ---- 头部尺寸（随线宽变胖）----
        if head_size is None:
            head_size = min(length * 0.5, 16 + width * 4)
        else:
            head_size = min(head_size, length * 0.6)

        head_half = head_size * 0.7          # 箭头翼展半宽
        neck_half = head_half * 0.5          # 颈部半宽（箭身与箭头衔接处）

        # ---- 起点固定 2px，不随 width 变化 ----
        tail_half = 1.0

        # 箭头三角形底边中心
        base = QPointF(end.x() - ux * head_size, end.y() - uy * head_size)

        # ---- 箭身：多点插值实现平滑渐变 ----
        shaft_steps = 5  # 插值段数（越多越平滑）
        top_pts: list[QPointF] = []
        bot_pts: list[QPointF] = []

        for i in range(shaft_steps + 1):
            t = i / shaft_steps
            # 沿轴位置：start → base
            cx = start.x() + (base.x() - start.x()) * t
            cy = start.y() + (base.y() - start.y()) * t
            # 半宽：tail_half → neck_half，二次缓入（前段保持尖，后段快速变胖）
            half_w = tail_half + (neck_half - tail_half) * (t * t)
            top_pts.append(QPointF(cx + px * half_w, cy + py * half_w))
            bot_pts.append(QPointF(cx - px * half_w, cy - py * half_w))

        # ---- 组装多边形 ----
        # 上边缘 → 左翼 → 尖端 → 右翼 → 下边缘（反向）
        polygon_points: list[QPointF] = []
        polygon_points.extend(top_pts)
        polygon_points.append(QPointF(base.x() + px * head_half,
                                      base.y() + py * head_half))
        polygon_points.append(QPointF(end.x(), end.y()))
        polygon_points.append(QPointF(base.x() - px * head_half,
                                      base.y() - py * head_half))
        polygon_points.extend(reversed(bot_pts))

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(QPolygonF(polygon_points))
        painter.setBrush(Qt.NoBrush)

    # ------------------------------------------------------------------
    # 标准箭头头部（实心三角形）
    # ------------------------------------------------------------------
    @staticmethod
    def _draw_arrow_head(
        painter: QPainter,
        tip: QPointF,
        base: QPointF,
        color: QColor,
        head_size: float = 10,
        width: int = 2
    ) -> None:
        """绘制箭头头部（等腰三角形）"""
        dx = tip.x() - base.x()
        dy = tip.y() - base.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return

        ux, uy = dx / length, dy / length
        px, py = -uy, ux

        half_width = max(head_size * 0.5, width * 1.5)

        tip_point = QPointF(tip.x(), tip.y())
        left_point = QPointF(
            base.x() - px * half_width,
            base.y() - py * half_width
        )
        right_point = QPointF(
            base.x() + px * half_width,
            base.y() + py * half_width
        )

        triangle = QPolygonF([tip_point, left_point, right_point])
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(triangle)
        painter.setBrush(Qt.NoBrush)

    # ------------------------------------------------------------------
    # 工具方法
    # ------------------------------------------------------------------
    @staticmethod
    def _calculate_head_size(width: int) -> float:
        """根据线宽自动计算箭头头部大小"""
        return max(14, width * 4)

    @staticmethod
    def _diamond_head_size(
        width: int,
        length: float,
        head_size: Optional[float] = None
    ) -> float:
        """
        菱形箭头头部尺寸：
        - 常规受长度 60% 上限收缩（防止头部倒退越过起点）
        - 短距离设最小可见头（max(10, width*3)），仍受总长钳制
        绘制 / 外接矩形 / 点击检测三处共用，保证几何一致。
        """
        if head_size is None:
            head_size = ArrowDrawer._calculate_head_size(width)
        if length <= 0:
            return head_size
        head_size = min(head_size, length * 0.6)
        min_visible = max(10.0, width * 3)
        return max(head_size, min(min_visible, length))

    @staticmethod
    def _fish_tail_head_size(
        width: int,
        length: float,
        head_size: Optional[float] = None
    ) -> float:
        """
        鱼尾箭头头部尺寸：固定大小（max(14, width*4)），不随长度收缩。
        鱼尾绘制 / 外接矩形 / 点击检测三处共用，保证几何一致。
        """
        if head_size is None:
            head_size = ArrowDrawer._calculate_head_size(width)
        return head_size

    # ------------------------------------------------------------------
    # 外接矩形
    # ------------------------------------------------------------------
    @staticmethod
    def calculate_bounding_rect(
        start: QPointF,
        end: QPointF,
        width: int = 2,
        style: str = Style.STANDARD_ARROW,
        padding: float = 5.0
    ) -> tuple[float, float, float, float]:
        """
        计算箭头的外接矩形范围（用于碰撞检测或布局）

        Returns:
            (min_x, min_y, max_x, max_y)
        """
        min_x = min(start.x(), end.x())
        min_y = min(start.y(), end.y())
        max_x = max(start.x(), end.x())
        max_y = max(start.y(), end.y())

        if style == ArrowDrawer.Style.SOLID_LINE:
            return (
                min_x - width / 2 - padding,
                min_y - width / 2 - padding,
                max_x + width / 2 + padding,
                max_y + width / 2 + padding
            )

        head_size = ArrowDrawer._calculate_head_size(width)
        if style == ArrowDrawer.Style.TAPERED_ARROW:
            head_size = max(head_size, width * 5)

        # STANDARD_ARROW / FISH_TAIL_ARROW / V_ARROW 共用方向计算
        if style in (ArrowDrawer.Style.STANDARD_ARROW,
                     ArrowDrawer.Style.FISH_TAIL_ARROW,
                     ArrowDrawer.Style.V_ARROW):
            dx = end.x() - start.x()
            dy = end.y() - start.y()
            length = math.hypot(dx, dy)
            if style != ArrowDrawer.Style.FISH_TAIL_ARROW:
                # 标准 / V 形按长度收缩；鱼尾头部固定大小不收缩
                head_size = min(head_size, length * 0.6) if length > 0 else head_size

            if length > 0:
                ux, uy = dx / length, dy / length
                px, py = -uy, ux

                if style == ArrowDrawer.Style.V_ARROW:
                    half_width = max(head_size * 0.5, width * 1.5)
                    left_wing = QPointF(
                        end.x() - ux * head_size + px * half_width,
                        end.y() - uy * head_size + py * half_width,
                    )
                    right_wing = QPointF(
                        end.x() - ux * head_size - px * half_width,
                        end.y() - uy * head_size - py * half_width,
                    )
                elif style == ArrowDrawer.Style.FISH_TAIL_ARROW:
                    # 与绘制几何一致：翼展不小于线宽的 1.5 倍
                    half_width = max(head_size * 0.55, width * 1.5)
                    base = QPointF(end.x() - ux * head_size, end.y() - uy * head_size)
                    left_wing = QPointF(base.x() - px * half_width, base.y() - py * half_width)
                    right_wing = QPointF(base.x() + px * half_width, base.y() + py * half_width)
                else:
                    # STANDARD_ARROW
                    half_width = head_size * 0.55
                    base = QPointF(end.x() - ux * head_size, end.y() - uy * head_size)
                    left_wing = QPointF(base.x() - px * half_width, base.y() - py * half_width)
                    right_wing = QPointF(base.x() + px * half_width, base.y() + py * half_width)

                for p in (start, end, left_wing, right_wing):
                    min_x = min(min_x, p.x())
                    min_y = min(min_y, p.y())
                    max_x = max(max_x, p.x())
                    max_y = max(max_y, p.y())

            return (min_x - padding, min_y - padding, max_x + padding, max_y + padding)

        # 菱形箭头
        if style == ArrowDrawer.Style.DIAMOND_ARROW:
            dx = end.x() - start.x()
            dy = end.y() - start.y()
            length = math.hypot(dx, dy)
            head_size = ArrowDrawer._diamond_head_size(width, length, head_size)

            diamond_half_width  = head_size * 0.35
            diamond_half_length = head_size * 0.5
            if length > 0:
                ux, uy = dx / length, dy / length
            else:
                ux, uy = 1.0, 0.0
            px, py = -uy, ux

            # 菱形中心：前顶点落在 end
            cx = end.x() - ux * diamond_half_length
            cy = end.y() - uy * diamond_half_length

            vertices = [
                QPointF(cx - ux * diamond_half_length, cy - uy * diamond_half_length),
                QPointF(cx + px * diamond_half_width,  cy + py * diamond_half_width),
                QPointF(end.x(), end.y()),
                QPointF(cx - px * diamond_half_width,  cy - py * diamond_half_width),
            ]
            for p in (start, *vertices):
                min_x = min(min_x, p.x())
                min_y = min(min_y, p.y())
                max_x = max(max_x, p.x())
                max_y = max(max_y, p.y())

            half_pen = width / 2 + padding
            return (
                min_x - half_pen,
                min_y - half_pen,
                max_x + half_pen,
                max_y + half_pen
            )

        # 锥形箭头
        if style == ArrowDrawer.Style.TAPERED_ARROW:
            half_width = head_size * 0.7
            min_x = min(start.x(), end.x() - head_size) - half_width - padding
            min_y = min(start.y(), end.y() - head_size) - half_width - padding
            max_x = max(start.x(), end.x() + head_size) + half_width + padding
            max_y = max(start.y(), end.y() + head_size) + half_width + padding
            return (min_x, min_y, max_x, max_y)

        return (min_x - padding, min_y - padding, max_x + padding, max_y + padding)

    # ------------------------------------------------------------------
    # 点击检测
    # ------------------------------------------------------------------
    @staticmethod
    def is_point_on_arrow(
        point: QPointF,
        start: QPointF,
        end: QPointF,
        width: int = 2,
        style: str = Style.STANDARD_ARROW,
        tolerance: Optional[float] = None
    ) -> bool:
        """判断点是否在箭头上（用于点击检测）"""
        if tolerance is None:
            tolerance = max(6.0, width / 2 + 4)

        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length = math.hypot(dx, dy)

        if length < 1:
            return False

        head_size = ArrowDrawer._calculate_head_size(width)
        if style == ArrowDrawer.Style.DIAMOND_ARROW:
            # 菱形头部带最小可见尺寸，与绘制几何一致
            head_size = ArrowDrawer._diamond_head_size(width, length, head_size)
        elif style == ArrowDrawer.Style.FISH_TAIL_ARROW:
            # 鱼尾头部固定大小，与绘制几何一致
            head_size = ArrowDrawer._fish_tail_head_size(width, length, head_size)
        else:
            head_size = min(head_size, length * 0.6)
        ux, uy = dx / length, dy / length
        px, py = -uy, ux

        # ---- 主线段检测 ----
        if style == ArrowDrawer.Style.V_ARROW:
            line_end = end
        elif style == ArrowDrawer.Style.STANDARD_ARROW:
            line_end = QPointF(end.x() - ux * head_size, end.y() - uy * head_size)
        elif style == ArrowDrawer.Style.DIAMOND_ARROW:
            # 直线画到菱形中心（前顶点落在 end）
            line_end = QPointF(end.x() - ux * head_size * 0.5, end.y() - uy * head_size * 0.5)
        else:
            line_end = end

        if ArrowDrawer._point_to_segment_distance(point, start, line_end) <= tolerance:
            return True

        # ---- 头部检测 ----
        if style == ArrowDrawer.Style.V_ARROW:
            half_width = max(head_size * 0.5, width * 1.5)
            left_wing = QPointF(
                end.x() - ux * head_size + px * half_width,
                end.y() - uy * head_size + py * half_width,
            )
            right_wing = QPointF(
                end.x() - ux * head_size - px * half_width,
                end.y() - uy * head_size - py * half_width,
            )
            if ArrowDrawer._point_to_segment_distance(point, left_wing, end) <= tolerance:
                return True
            if ArrowDrawer._point_to_segment_distance(point, right_wing, end) <= tolerance:
                return True

        elif style == ArrowDrawer.Style.DIAMOND_ARROW:
            # 菱形区域检测（中心与绘制几何一致）
            diamond_half_width  = head_size * 0.35
            diamond_half_length = head_size * 0.5
            center = QPointF(end.x() - ux * diamond_half_length, end.y() - uy * diamond_half_length)
            dist_to_center = math.hypot(point.x() - center.x(), point.y() - center.y())
            if dist_to_center <= tolerance + max(diamond_half_width, diamond_half_length):
                return True

        elif style in (ArrowDrawer.Style.STANDARD_ARROW,
                       ArrowDrawer.Style.TAPERED_ARROW,
                       ArrowDrawer.Style.FISH_TAIL_ARROW):
            if style == ArrowDrawer.Style.TAPERED_ARROW:
                head_size = max(head_size, width * 5)
            if style == ArrowDrawer.Style.FISH_TAIL_ARROW:
                # 与绘制几何一致：翼展不小于线宽的 1.5 倍
                half_width = max(head_size * 0.55, width * 1.5)
            else:
                half_width = head_size * 0.55
            base = QPointF(end.x() - ux * head_size, end.y() - uy * head_size)
            left_wing = QPointF(base.x() - px * half_width, base.y() - py * half_width)
            right_wing = QPointF(base.x() + px * half_width, base.y() + py * half_width)
            if ArrowDrawer._point_to_segment_distance(point, left_wing, end) <= tolerance:
                return True
            if ArrowDrawer._point_to_segment_distance(point, right_wing, end) <= tolerance:
                return True

        return False

    @staticmethod
    def _point_to_segment_distance(
        p: QPointF,
        a: QPointF,
        b: QPointF
    ) -> float:
        """计算点到线段的最短距离"""
        ax, ay = a.x(), a.y()
        dx, dy = b.x() - ax, b.y() - ay
        seg_len_sq = dx * dx + dy * dy

        if seg_len_sq < 1e-6:
            return math.hypot(p.x() - ax, p.y() - ay)

        t = ((p.x() - ax) * dx + (p.y() - ay) * dy) / seg_len_sq
        t = max(0.0, min(1.0, t))

        return math.hypot(p.x() - (ax + t * dx), p.y() - (ay + t * dy))


class ArrowStyle:
    """箭头样式管理类"""

    AVAILABLE_STYLES = [
        ArrowDrawer.Style.STANDARD_ARROW,
        ArrowDrawer.Style.SOLID_LINE,
        ArrowDrawer.Style.TAPERED_ARROW,
        ArrowDrawer.Style.FISH_TAIL_ARROW,
        ArrowDrawer.Style.V_ARROW,
        ArrowDrawer.Style.DIAMOND_ARROW,
    ]

    # 显示名仅用于 UI 展示（NOOP 包裹，取用时翻译）；样式常量本身为存储标识
    STYLE_DISPLAY_NAMES = {
        ArrowDrawer.Style.STANDARD_ARROW:  QT_TRANSLATE_NOOP("ArrowStyle", "➡️ 标准箭头"),
        ArrowDrawer.Style.SOLID_LINE:      QT_TRANSLATE_NOOP("ArrowStyle", "─ 实线"),
        ArrowDrawer.Style.TAPERED_ARROW:   QT_TRANSLATE_NOOP("ArrowStyle", "▶️ 锥形箭头"),
        ArrowDrawer.Style.FISH_TAIL_ARROW: QT_TRANSLATE_NOOP("ArrowStyle", "➤ 鱼尾箭头"),
        ArrowDrawer.Style.V_ARROW:         QT_TRANSLATE_NOOP("ArrowStyle", "> V形箭头"),
        ArrowDrawer.Style.DIAMOND_ARROW:   QT_TRANSLATE_NOOP("ArrowStyle", "◆ 菱形箭头"),
    }

    @classmethod
    def get_display_name(cls, style: str) -> str:
        name = cls.STYLE_DISPLAY_NAMES.get(style)
        if name is None:
            return style
        return QCoreApplication.translate("ArrowStyle", name)

    @classmethod
    def from_display_name(cls, display_name: str) -> Optional[str]:
        """根据显示名称获取对应的样式常量，未找到返回 None"""
        for style in cls.AVAILABLE_STYLES:
            if cls.get_display_name(style) == display_name:
                return style
        return None

    @classmethod
    def get_all_styles(cls) -> list[str]:
        return cls.AVAILABLE_STYLES.copy()

    @classmethod
    def is_valid_style(cls, style: str) -> bool:
        return style in cls.AVAILABLE_STYLES