# pixocr/ui/widgets/color_block_button.py
"""紧凑色块按钮（标签或图标 + 小色块，点击弹出颜色选择器）。"""

from typing import Callable

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QColorDialog,
    QSpinBox, QFrame,
)
from PySide6.QtGui import QColor, QIcon
from PySide6.QtCore import Signal, QSize, Qt

from pixocr.ui.styles import style
from pixocr.ui.widgets._common import BTN_SIZE, colors
from pixocr.ui.app_icon import app_icon


class ColorBlockButton(QWidget):
    """紧凑色块按钮：左侧标签文字（或图标）+ 右侧小色块，点击弹出 QColorDialog。

    用于设置栏中多个颜色参数并列（如数字标记的 填充色/边框色/文字色）。
    """

    color_changed = Signal(QColor)

    def __init__(
        self,
        color: QColor = QColor("#e74c3c"),
        label: str = "",
        parent: QWidget | None = None,
        dialog_parent: QWidget | None = None,
        dialog_closed_cb: Callable[[], None] | None = None,
        swatch_size: QSize | None = None,
        icon: str | None = None,
    ):
        super().__init__(parent)
        self._color = QColor(color)
        self._dialog_parent = dialog_parent
        self._dialog_closed_cb = dialog_closed_cb
        if swatch_size is None:
            swatch_size = QSize(BTN_SIZE, BTN_SIZE)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)

        if icon:
            # 图标模式：左侧图标代替文字标签
            self._label = QLabel()
            self._label.setPixmap(QIcon(icon).pixmap(24, 24, QIcon.Normal))
            self._label.setFixedHeight(BTN_SIZE)
            self._label.setAlignment(Qt.AlignCenter)
        else:
            self._label = QLabel(label)
            self._label.setStyleSheet(style.get_component("widget_label"))
        layout.addWidget(self._label)

        self._btn = QPushButton("", self)
        self._btn.setFixedSize(swatch_size)
        self._btn.setToolTip(label)
        self._btn.clicked.connect(self._pick_color)
        layout.addWidget(self._btn)

        self.setFixedHeight(swatch_size.height())
        self.setToolTip(label)
        self._update_swatch()

    # ── 属性 ──
    @property
    def color(self) -> QColor:
        return QColor(self._color)

    def set_swatch_tooltip(self, tooltip: str) -> None:
        """设置控件与色块悬停提示（label 与 tooltip 分离时使用）。"""
        self.setToolTip(tooltip)
        self._btn.setToolTip(tooltip)

    def set_color(self, color: QColor) -> None:
        color = QColor(color)
        if color == self._color:
            return
        self._color = color
        self._update_swatch()
        self.color_changed.emit(color)

    def set_color_display(self, color: QColor) -> None:
        """仅更新显示（不发 color_changed）。"""
        color = QColor(color)
        if color == self._color:
            return
        self._color = color
        self._update_swatch()

    # ── 内部 ──
    def _pick_color(self) -> None:
        dialog = QColorDialog(self._color, self._dialog_parent)
        dialog.setWindowTitle(self.tr("选择颜色"))
        dialog.setWindowIcon(app_icon())
        dialog.setStyleSheet(style.get_component("color_dialog"))
        for sb in dialog.findChildren(QSpinBox):
            sb.setFixedSize(50, 20)
        for frame in dialog.findChildren(QFrame):
            if frame.frameShape() in (QFrame.Shape.Panel, QFrame.Shape.Box):
                if frame.sizeHint().width() < 100:
                    frame.setFixedWidth(38)
        accepted = dialog.exec() == QColorDialog.Accepted
        if self._dialog_closed_cb is not None:
            self._dialog_closed_cb()
        if accepted:
            self.set_color(dialog.selectedColor())

    def _update_swatch(self) -> None:
        name = self._color.name()
        self._btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {name};
                border: 2px solid {colors("color_btn_border")};
                border-radius: 4px;
            }}
            QPushButton:hover {{
                background-color: {name};
            }}
        """)
