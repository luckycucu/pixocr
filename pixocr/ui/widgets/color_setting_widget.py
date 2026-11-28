# pixocr/ui/widgets/color_setting_widget.py
"""颜色设置控件（颜色按钮 + 常用色快捷选择）。"""

from typing import Callable

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QPushButton, QColorDialog, QGridLayout,
    QSpinBox, QFrame,
)
from PySide6.QtGui import QColor
from PySide6.QtCore import Signal

from pixocr.ui.styles import style
from pixocr.ui.widgets._common import BTN_SIZE, colors
from pixocr.ui.app_icon import app_icon


class ColorSettingWidget(QWidget):
    """颜色设置控件：左侧颜色按钮（点击弹出颜色选择器）+ 右侧两排常用色快捷设置。

    Parameters
    ----------
    color : QColor
        初始颜色。
    parent : QWidget | None
        父控件。
    dialog_parent : QWidget | None
        颜色选择器弹窗的父窗口；传宿主窗口可避免继承设置栏样式（文字变白），
        同时确保弹窗显示在遮罩之上。
    dialog_closed_cb : Callable[[], None] | None
        颜色选择器关闭后（无论选色或取消）调用的回调，
        用于恢复被模态对话框隐藏的编辑栏（Qt.Tool 窗口失活自动隐藏）。
    """

    color_changed = Signal(QColor)

    # 两排常用色：每排 6 个，共 12 种
    _COMMON_COLORS = (
        "#FF0000", "#FF6B00", "#FFF700", "#4CAF50", "#00BCD4", "#10AEFF",
        "#3F51B5", "#9C27B0", "#FB7299", "#FFFFFF", "#000000", "#9E9E9E",
    )
    _ROWS = 2
    _COLS = 6
    _SWATCH_SIZE = 14
    _GAP = 2

    def __init__(
        self,
        color: QColor = QColor("#FF0000"),
        parent: QWidget | None = None,
        dialog_parent: QWidget | None = None,
        dialog_closed_cb: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self._color = QColor(color)
        self._dialog_parent = dialog_parent
        self._dialog_closed_cb = dialog_closed_cb

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._btn = QPushButton("", self)
        self._btn.setToolTip(self.tr("颜色（点击弹出颜色选择器）"))
        self._btn.setFixedSize(BTN_SIZE, BTN_SIZE)
        self._btn.clicked.connect(self._pick_color)
        layout.addWidget(self._btn)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(self._GAP)
        for i, hex_str in enumerate(self._COMMON_COLORS):
            row, col = divmod(i, self._COLS)
            grid.addWidget(self._make_swatch(hex_str), row, col)
        layout.addLayout(grid)

        self.setFixedHeight(BTN_SIZE)
        self._update_button()

    # ── 属性 ──
    @property
    def color(self) -> QColor:
        return QColor(self._color)

    def set_color(self, color: QColor) -> None:
        color = QColor(color)
        if color == self._color:
            return
        self._color = color
        self._update_button()
        self.color_changed.emit(color)

    def set_color_display(self, color: QColor) -> None:
        """仅更新显示（不发 color_changed），用于设置栏样式同步/恢复。"""
        color = QColor(color)
        if color == self._color:
            return
        self._color = color
        self._update_button()

    # ── 内部 ──
    def _make_swatch(self, hex_str: str) -> QPushButton:
        btn = QPushButton("", self)
        btn.setFixedSize(self._SWATCH_SIZE, self._SWATCH_SIZE)
        btn.setToolTip(hex_str)
        border = colors("swatch_white_border") if hex_str.upper() == "#FFFFFF" else "transparent"
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {hex_str};
                border: 1px solid {border};
                border-radius: 2px;
            }}
            QPushButton:hover {{
                border: 1px solid {colors("swatch_hover_border")};
            }}
        """)
        btn.clicked.connect(lambda _=False, c=hex_str: self.set_color(QColor(c)))
        return btn

    def _pick_color(self) -> None:
        dialog = QColorDialog(self._color, self._dialog_parent)
        dialog.setWindowTitle(self.tr("选择颜色"))
        dialog.setWindowIcon(app_icon())
        dialog.setStyleSheet(style.get_component("color_dialog"))
        # 数值控件固定窄条（上下箭头已由样式表移除，仅剩数值输入）
        for sb in dialog.findChildren(QSpinBox):
            sb.setFixedSize(50, 20)
        # 显示当前颜色的控件收窄为竖条（面板/盒状边框且尺寸小的 QFrame）
        for frame in dialog.findChildren(QFrame):
            if frame.frameShape() in (QFrame.Shape.Panel, QFrame.Shape.Box):
                if frame.sizeHint().width() < 100:
                    frame.setFixedWidth(38)
        accepted = dialog.exec() == QColorDialog.Accepted
        if self._dialog_closed_cb is not None:
            self._dialog_closed_cb()
        if accepted:
            self.set_color(dialog.selectedColor())

    def _update_button(self) -> None:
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
