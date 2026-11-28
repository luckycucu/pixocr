# pixocr/ui/widgets/pen_width_widget.py
"""笔画粗细调节控件：圆点直径示意粗细 + 数值标签。"""

import math

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtCore import Qt, Signal, QRect, QPointF

from pixocr.ui.widgets._common import colors


class PenWidthWidget(QWidget):
    """粗细调节控件：圆点直径示意粗细 + 数值标签，悬浮后滚轮调节"""
    width_changed = Signal(int)

    def __init__(self, value: int = 3, parent=None):
        super().__init__(parent)
        # ★ 宽度
        self.setFixedSize(40, 30)
        self.setToolTip(self.tr("笔画粗细，滚轮调节（1-100，步长1）"))
        self._min = 1
        # ★ 范围扩大到 100
        self._max = 100
        self._value = max(self._min, min(self._max, value))

    def value(self) -> int:
        return self._value

    def set_value(self, v: int):
        """外部同步设置数值（画布滚轮调节后刷新显示）。"""
        self._set_value(v)

    def _set_value(self, v: int):
        v = max(self._min, min(self._max, v))
        if v != self._value:
            self._value = v
            self.width_changed.emit(v)
            self.update()

    def wheelEvent(self, event):
        # 鼠标滚轮调节粗细：上滚变粗，下滚变细
        step = 1 if event.angleDelta().y() > 0 else -1
        self._set_value(self._value + step)
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # ★ 圆点：使用 sqrt 映射，范围 1~100 时视觉变化均匀
        #   直径范围 3px ~ 16px；颜色随主题（深色白点/浅色黑点）
        ratio = (self._value - self._min) / (self._max - self._min)
        diameter = 3 + math.sqrt(ratio) * 13  # 3px → 16px
        cx = 11  # ★ 圆心左移（原 15）
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(colors("pen_dot")))
        painter.drawEllipse(QPointF(cx, self.height() / 2), diameter / 2, diameter / 2)

        # ★ 数值标签紧跟圆点（起始 x 从 30 左移到 21）
        painter.setPen(QColor(colors("pen_text")))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(
            QRect(21, 0, self.width() - 21, self.height()),
            Qt.AlignVCenter | Qt.AlignLeft, str(self._value)
        )
        painter.end()
