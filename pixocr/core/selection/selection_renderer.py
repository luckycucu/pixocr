# pixocr/core/selection/selection_renderer.py
"""选区遮罩 / 手柄 / 尺寸标注 / 十字线绘制。

样式迁移自 py-shot：
- 蒙版在加载时预烘焙进压暗底图（黑色 alpha=110），绘制时直接画暗图，
  选区/候选区域内裁剪还原原始亮度，替代逐帧分块 fillRect。
- 选区边框颜色/宽度可配置，宽度随屏幕缩放自适应（max(1, round(w*scale))）实线；
  OCR 模式使用独立键 ocr/select_color、ocr/select_width，且不绘制十字线。
- 智能框选候选框为双色相间虚线（主色段 + 副色段互补），默认黑白相间。
"""
from __future__ import annotations

from PySide6.QtGui import QPainter, QPen, QColor, QFont, QBrush, QImage, QPixmap
from PySide6.QtCore import Qt, QRect, QPoint, QCoreApplication

from pixocr.utils.config import AppConfig
from .selection_state import SelectionState, ResizeHandle


class SelectionRenderer:
    """非编辑模式下的全部绘制逻辑。"""

    MASK_ALPHA = 110  # 压暗蒙版不透明度（py-shot 同款）

    def __init__(self, config: AppConfig, ocr_mode: bool = False):
        self._config = config
        # OCR 模式：边框用独立样式键（ocr/select_*），且不绘制十字线
        self._ocr_mode = ocr_mode

    # ── 底图准备 ────────────────────────────────
    @classmethod
    def bake_dark_image(cls, base: QImage) -> QImage:
        """加载时一次性生成压暗底图（避免每帧叠加蒙版）。

        base 已是 ARGB32_Premultiplied 时 convertToFormat 为零拷贝共享，
        仅 fillRect 触发一次 detach 深拷贝。
        """
        dark = base.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(dark)
        p.fillRect(dark.rect(), QColor(0, 0, 0, cls.MASK_ALPHA))
        p.end()
        return dark

    # ── 主渲染 ────────────────────────────────
    def render(
        self,
        painter: QPainter,
        state: SelectionState,
        base_image: QImage | QPixmap,
        dark_image: QImage,
        widget_w: int,
        widget_h: int,
        scale: float = 1.0,
        hint_rect: QRect | None = None,
        hint_text: str | None = None,
        show_size_label: bool = True,
    ) -> None:
        """base_image：底图（推荐传 QPixmap；兼容旧调用方传入的 QImage）。

        overlay 常驻缓冲为「暗图 QImage + 底图 QPixmap」两份；
        选区内亮度还原由底图提供，不再持有独立的亮图 QImage。

        show_size_label：False 时跳过尺寸标注文本（选框完成后由
        overlay 的可编辑尺寸徽章接管，避免两者同屏重复）。
        """
        if base_image is None or base_image.isNull():
            return

        full = QRect(0, 0, widget_w, widget_h)
        # 关闭平滑：物理像素与逻辑坐标 1:1 对应，且大图重绘更快
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(full, dark_image)

        def draw_base() -> None:
            if isinstance(base_image, QPixmap):
                # 整图缩放到 full（与旧 drawImage(full, img) 语义一致，
                # 单一整型重载，避开 QRect/QRectF 混用重载的绑定歧义）
                painter.drawPixmap(
                    full.x(), full.y(), full.width(), full.height(),
                    base_image,
                )
            else:
                painter.drawImage(full, base_image)

        if state.rect.isValid():
            sel = state.rect
            # 选区内还原原始亮度
            painter.save()
            painter.setClipRect(sel)
            draw_base()
            painter.restore()

            # 选区边框（实线，宽度随缩放自适应；OCR 模式用独立样式键）
            if self._ocr_mode:
                color, width = (self._config.ocr_select_color,
                                self._config.ocr_select_width)
            else:
                color, width = (self._config.select_color,
                                self._config.select_width)
            pen_w = max(1, round(width * scale))
            painter.setPen(QPen(color, pen_w))
            painter.drawRect(sel)
            if state.selected:
                self._draw_resize_handles(painter, sel)
            if show_size_label:
                self._draw_size_label(painter, sel, scale)
            if state.selected and sel.width() >= 300:
                self._draw_hint(painter, sel)
        elif state.pending_rect.isValid():
            # 智能框选：候选窗口恢复原画面 + 双色相间高亮边框
            pr = QRect(state.pending_rect).intersected(full)
            painter.save()
            painter.setClipRect(pr)
            draw_base()
            painter.restore()
            self._draw_pending_rect(painter, pr, scale)
            self._draw_pending_hint(painter, pr, widget_h)
        else:
            # 初始提示：优先居中于主屏（多屏合成图整体居中会落在屏幕间）
            target = full
            if hint_rect is not None and hint_rect.isValid():
                target = hint_rect.intersected(full)
            painter.setPen(Qt.white)
            painter.setFont(QFont("Segoe UI", 14))
            if hint_text is None:
                hint_text = QCoreApplication.translate(
                    "SelectionRenderer", "拖动鼠标框选截图区域\n ESC 取消")
            painter.drawText(target, Qt.AlignCenter, hint_text)

        # 十字线：仅普通截图手动拖拽框选时显示（OCR 模式不绘制；
        # 空闲/智能框选悬停均不绘制；可在设置中关闭）
        if (state.selecting and not self._ocr_mode
                and self._config.crosshair_enabled):
            _c = QColor(self._config.crosshair_color)
            _c.setAlpha(150)
            painter.setPen(QPen(_c, self._config.crosshair_width, Qt.DashLine))
            painter.drawLine(state.current_pos.x(), 0, state.current_pos.x(), widget_h)
            painter.drawLine(0, state.current_pos.y(), widget_w, state.current_pos.y())

    # ── 内部 ──────────────────────────────────
    # 双色相间虚线单段长度（QPen dash pattern 以线宽为单位）
    DASH_UNITS = 4

    def _draw_pending_rect(self, p: QPainter, r: QRect, scale: float) -> None:
        """智能框选候选框：双色相间边框。

        主色虚线先铺一遍，副色以半周期偏移再铺一遍，恰好补满主色的
        空隙；必须用 FlatCap —— 默认 SquareCap 会把每个虚线段两端
        各延伸半个线宽，两遍无法互补。段长/偏移均以线宽为单位。
        """
        pen_w = max(1, round(self._config.smart_select_width * scale))
        dash = float(self.DASH_UNITS)
        p1 = QPen(self._config.smart_select_color, pen_w,
                  Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.FlatCap)
        p1.setDashPattern([dash, dash])
        p.setPen(p1)
        p.drawRect(r)
        p2 = QPen(self._config.smart_select_color2, pen_w,
                  Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.FlatCap)
        p2.setDashPattern([dash, dash])
        p2.setDashOffset(dash)  # 偏移半个周期（实段长度），补在主色空隙
        p.setPen(p2)
        p.drawRect(r)

    def _draw_resize_handles(self, p: QPainter, r: QRect) -> None:
        hs = self._config.handle_size
        half = hs // 2
        p.setPen(QPen(
            self._config.handle_outline_color, self._config.handle_outline_width,
        ))
        p.setBrush(QBrush(self._config.handle_color))
        pts = [
            r.topLeft(),
            QPoint(r.right(), r.top()),
            QPoint(r.left(), r.bottom()),
            r.bottomRight(),
            QPoint(r.center().x(), r.top()),
            QPoint(r.center().x(), r.bottom()),
            QPoint(r.left(), r.center().y()),
            QPoint(r.right(), r.center().y()),
        ]
        for pt in pts:
            p.drawRect(QRect(pt.x() - half, pt.y() - half, hs, hs))

    def _draw_size_label(self, p: QPainter, r: QRect, scale: float) -> None:
        w = round(r.width() * scale)
        h = round(r.height() * scale)
        text = f"{w} × {h}"
        p.setPen(Qt.white)
        p.setFont(QFont("Segoe UI", 11))
        y = r.top() - 10 if r.top() > 30 else r.top() + 22
        p.drawText(r.left(), y, text)

    def _draw_hint(self, p: QPainter, r: QRect) -> None:
        p.setPen(QColor(200, 200, 200))
        p.setFont(QFont("Segoe UI", 9))
        p.drawText(r.left(), r.bottom() + 20,
                   QCoreApplication.translate("SelectionRenderer","Enter/双击: 确认  |  ESC: 取消"))

    def _draw_pending_hint(self, p: QPainter, r: QRect, widget_h: int) -> None:
        p.setPen(Qt.white)
        p.setFont(QFont("Segoe UI", 11))
        text = QCoreApplication.translate("SelectionRenderer","单击选中该窗口")
        if r.bottom() + 22 <= widget_h:
            p.drawText(r.left(), r.bottom() + 20, text)
        else:
            p.drawText(r.left(), r.top() - 8, text)
