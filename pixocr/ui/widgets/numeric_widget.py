# pixocr/ui/widgets/numeric_widget.py
"""通用数值控件（滚轮 ±step）。"""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel
from PySide6.QtCore import Qt, Signal, QSize, QEvent
from PySide6.QtGui import QIcon

from pixocr.ui.styles import style
from pixocr.ui.widgets._common import BTN_SIZE, colors

# 图标模式下的图标渲染尺寸（与设置栏下拉图标一致）
ICON_SIZE = 24


class NumericWidget(QWidget):
    """通用数值设置控件：左侧标签文字或图标，右侧数值显示，滚轮按步长调节。

    Parameters
    ----------
    label_text : str
        左侧标签文字，如 "圆角"、"大小"；传入 icon 时不再显示，
        仅用于自动生成滚轮提示文案。
    initial : int
        初始值。
    min_val : int
        最小值（含）。
    max_val : int
        最大值（含）。
    step : int
        滚轮每格的变化量，默认 1。
    tooltip : str | None
        鼠标悬停提示；为 None 时自动生成。
    icon : str | None
        图标资源路径（如 style.neutral_icon_path("tool_corner")）。
        传入后左侧以图标代替文字标签。
    tip_name : str | None
        提示文案中的参数全称（如 "圆角大小"、"起始数字"）；
        为 None 时回退 label_text。
    parent : QWidget | None
        父控件。
    """

    value_changed = Signal(int)

    def __init__(
        self,
        label_text: str,
        initial: int = 0,
        *,
        min_val: int = 0,
        max_val: int = 50,
        step: int = 1,
        tooltip: str | None = None,
        icon: str | None = None,
        tip_name: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._min_val = min_val
        self._max_val = max_val
        self._step = max(1, step)
        self._value = max(self._min_val, min(self._max_val, initial))
        self._icon_path = icon

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)

        if icon:
            # 图标模式：左侧图标代替文字标签
            self._label = QLabel()
            self._label.setPixmap(QIcon(icon).pixmap(ICON_SIZE, QIcon.Normal))
            self._label.setFixedHeight(BTN_SIZE)
            self._label.setAlignment(Qt.AlignCenter)
        else:
            self._label = QLabel(label_text)
            self._label.setStyleSheet(style.get_component("widget_label"))
        layout.addWidget(self._label)

        self._value_label = QLabel(str(self._value))
        self._value_label.setStyleSheet(style.get_component("widget_value"))
        self._value_label.setFixedHeight(22)
        self._value_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._value_label)

        self.setFixedHeight(BTN_SIZE)

        if tooltip is not None:
            self.setToolTip(tooltip)
        else:
            self.setToolTip(self.tr(
                "{0}，滚轮调节（{1}-{2}，步长{3}）"
            ).format(tip_name or label_text, self._min_val, self._max_val, self._step))

    # ── 属性 ──
    @property
    def value(self) -> int:
        return self._value

    @value.setter
    def value(self, v: int) -> None:
        v = max(self._min_val, min(self._max_val, v))
        if v != self._value:
            self._value = v
            self._value_label.setText(str(v))
            self.value_changed.emit(v)

    @property
    def value_size(self) -> QSize:
        """数值显示框的尺寸（用于布局对齐其它等宽控件）。"""
        return self._value_label.sizeHint()

    @property
    def step(self) -> int:
        return self._step

    @step.setter
    def step(self, s: int) -> None:
        self._step = max(1, s)

    # ── 滚轮事件 ──
    def wheelEvent(self, event):
        delta = 1 if event.angleDelta().y() > 0 else -1
        self.value = self._value + delta * self._step
        event.accept()

    # ── 禁用时变暗 ──
    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange:
            self._refresh_disabled_style()

    def _refresh_disabled_style(self):
        disabled = not self.isEnabled()
        if self._icon_path:
            # 图标模式：禁用时用 QIcon.Disabled 生成灰化图
            mode = QIcon.Disabled if disabled else QIcon.Normal
            self._label.setPixmap(QIcon(self._icon_path).pixmap(ICON_SIZE, mode))
            return
        label = colors("text_disabled") if disabled else colors("text_enabled")
        self._label.setStyleSheet(f"color: {label}; font-size: 12px;")
        value = (colors("value_text_disabled") if disabled
                 else f"{colors('text_enabled')}; background: {colors('value_bg')}; "
                      f"border: 1px solid {colors('value_border')}")
        self._value_label.setStyleSheet(
            f"color: {value}; font-size: 12px;"
            " border-radius: 3px; padding: 2px 6px;"
        )
