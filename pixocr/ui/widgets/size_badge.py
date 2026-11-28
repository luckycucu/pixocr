# pixocr/ui/widgets/size_badge.py
"""选区尺寸徽章：框选完成后左上角的「宽 × 高」可编辑输入框。

交互（综合 PixPin / ShareX 等主流截图工具）：
- 单击数字框全选文本，直接键入新值；Enter 提交并退出编辑，失焦同样提交。
- 滚轮 / 上下方向键实时 ±1（Shift ±10），即时预览。
- Esc 撤销未提交输入并退出编辑。
- 点击徽章以外任意处（画布 / 编辑栏 / 其他软件）自动退出编辑态。
- 数值为物理像素；宿主收到 size_edited 后按左上角锚定应用并钳制到桌面边界。

焦点实现说明：Qt 点击 NoFocus 区域不会清除已有焦点，遮罩本身也是 NoFocus，
因此失焦由本控件在可见期间挂的应用级事件过滤器主动完成；数字框用
ClickFocus 而非 StrongFocus，避免遮罩窗口激活时 Qt 把焦点自动发给它而凭空
进入编辑态。

控件为截图遮罩的子部件（与文字编辑器同机制），拖动/拉伸选区期间由
宿主隐藏，改由 SelectionRenderer 绘制纯文本标签做实时反馈。
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QLineEdit, QApplication,
)
from PySide6.QtGui import QIntValidator
from PySide6.QtCore import Qt, Signal, QSize, QEvent, QPoint

from pixocr.ui.styles import style


class _PixelEdit(QLineEdit):
    """无按钮数字编辑框：Enter 提交并退出、Esc 回退、滚轮/方向键步进（Shift ×10）。

    实现说明：不用 QSpinBox——QWindows11Style 下被 QSS 修饰的 QAbstractSpinBox
    在无边框置顶遮罩窗口内只绘制边框/背景与光标，文字字形不渲染（同款 QSS 的
    QLineEdit 渲染正常），故以 QLineEdit + 校验器自行实现数值编辑语义；
    对外保留 QSpinBox 风格的 value/setValue/interpretText/stepBy 接口。
    """

    valueChanged = Signal(int)
    escaped = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._min = 1
        self._max = 999999
        self._value = self._min
        self.setText(str(self._value))
        # 键入不即时触发 valueChanged（Enter/失焦经 interpretText 才提交），
        # 滚轮/方向键直接改值 → 即时应用（与原 QSpinBox keyboardTracking=False 一致）
        self.setValidator(QIntValidator(self._min, self._max, self))
        self.setAlignment(Qt.AlignCenter)
        self.setFixedWidth(52)
        self.setFixedHeight(22)
        # ClickFocus 而非 StrongFocus：窗口激活时 Qt 只会把焦点发给带 TabFocus
        # 位的孩子，用 ClickFocus 才不会没点就进入编辑态
        self.setFocusPolicy(Qt.ClickFocus)
        self._select_on_press = False

    # ── 数值 API（QSpinBox 同名接口的最小子集） ──
    def value(self) -> int:
        return self._value

    def setValue(self, v: int) -> None:
        v = max(self._min, min(self._max, int(v)))
        if v != self._value:
            self._value = v
            self.valueChanged.emit(v)   # blockSignals 期间由 Qt 自动屏蔽
        if self.text() != str(v):
            self.setText(str(v))

    def interpretText(self) -> None:
        """提交当前文本：越上界钳到最大值；非法/低于下界回退已提交值（不发信号）。"""
        try:
            n = int(self.text().strip())
        except ValueError:
            n = None
        if n is None or n < self._min:
            if self.text() != str(self._value):
                self.setText(str(self._value))
            return
        self.setValue(min(n, self._max))

    def stepBy(self, steps: int) -> None:
        self.setValue(self._value + steps)

    def lineEdit(self) -> "QLineEdit":
        """兼容旧 QSpinBox 调用面（测试/宿主对内部编辑器的操作直接作用于自身）。"""
        return self

    # ── 事件处理 ──
    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self.interpretText()
            self.clearFocus()   # Enter 即确认：提交后退出编辑态
            event.accept()
            return
        if key == Qt.Key_Escape:
            self.escaped.emit()
            event.accept()
            return
        if key in (Qt.Key_Up, Qt.Key_Down):
            step = 10 if event.modifiers() & Qt.ShiftModifier else 1
            self.stepBy(step if key == Qt.Key_Up else -step)
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            event.ignore()
            return
        step = 10 if event.modifiers() & Qt.ShiftModifier else 1
        self.stepBy(step if delta > 0 else -step)
        event.accept()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        # 点入即全选：先标记，mousePressEvent 里再补一次——鼠标按下定位光标
        # 会清掉 focusIn 阶段做的全选（QLineEdit 与 QSpinBox 内建行为不同）
        self._select_on_press = True
        self.selectAll()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if self._select_on_press:
            self._select_on_press = False
            self.selectAll()

    def focusOutEvent(self, event):
        self.interpretText()  # 失焦提交未回车的输入
        self.deselect()
        super().focusOutEvent(event)


class SizeBadgeWidget(QWidget):
    """「宽 × 高」可编辑徽章；size_edited(物理宽, 物理高) 由宿主应用。"""

    size_edited = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sizeBadge")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(style.get_component("size_badge"))
        self._committed = QSize(0, 0)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(4)

        self.w_spin = _PixelEdit(self)
        self.h_spin = _PixelEdit(self)
        self.w_spin.setToolTip(self.tr("宽度（像素），滚轮微调，Shift 加速"))
        self.h_spin.setToolTip(self.tr("高度（像素），滚轮微调，Shift 加速"))
        self.setToolTip(self.tr("编辑选区尺寸（像素）：键入后 Enter，滚轮微调"))

        layout.addWidget(self.w_spin)
        layout.addWidget(QLabel("×", self))
        layout.addWidget(self.h_spin)

        self.w_spin.valueChanged.connect(self._on_value_changed)
        self.h_spin.valueChanged.connect(self._on_value_changed)
        self.w_spin.escaped.connect(self.revert)
        self.h_spin.escaped.connect(self.revert)

        # 可见期间挂在 QApplication 上的事件过滤器（点外部主动退出编辑态）
        self._app_filtering = False

    # ── 数值同步 ────────────────────────────────
    def set_values(self, w: int, h: int) -> None:
        """宿主回写实际值（不发 size_edited），并记录为 Esc 回退基准。"""
        self._committed = QSize(w, h)
        for spin, v in ((self.w_spin, w), (self.h_spin, h)):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)

    def revert(self) -> None:
        """Esc：放弃未提交输入，退出编辑态。"""
        w, h = self._committed.width(), self._committed.height()
        self.set_values(w, h)
        self.blur_editor()

    def blur_editor(self) -> None:
        """退出编辑态：clearFocus 会触发 focusOutEvent → interpretText 提交。"""
        # 全局焦点 + 本窗记住的焦点部件都要清：窗口失活时 Qt 只清掉前者，
        # 重新激活会把后者原样还给数字框，看上去就是“焦点一直没丢”
        win = self.window()
        targets = [QApplication.focusWidget()]
        if win is not self:
            targets.append(win.focusWidget())
        for focused in targets:
            if focused is not None and self.isAncestorOf(focused):
                focused.clearFocus()

    def _on_value_changed(self) -> None:
        self.size_edited.emit(self.w_spin.value(), self.h_spin.value())

    # ── 编辑态生命周期（可见期间全局监听鼠标按下，点外部即退出） ──
    def showEvent(self, event):
        super().showEvent(event)
        app = QApplication.instance()
        if app is not None and not self._app_filtering:
            app.installEventFilter(self)
            self._app_filtering = True
        self.blur_editor()  # 显示时不带残留编辑态（如宿主隐藏前焦点未交回）

    def hideEvent(self, event):
        self.blur_editor()  # 宿主收起徽章（开始拖动/拉伸）前先提交并退出
        app = QApplication.instance()
        if app is not None and self._app_filtering:
            app.removeEventFilter(self)
            self._app_filtering = False
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.MouseButtonPress:
            # 只按按下点是否落在数字框上判定退出编辑态：Qt 会把未被接受的
            # 鼠标按下沿父链重发（数字框→徽章→遮罩），只看事件接收者会把
            # “点了数字框”误判成“点了徽章空白”
            if not self._hit_spin(event.globalPosition().toPoint()):
                self.blur_editor()
        elif etype in (QEvent.WindowActivate, QEvent.WindowDeactivate):
            # 失活（点到别的软件）与重新激活（从别的软件回来）都退出编辑态，
            # 避免 Qt 把记住的焦点还回数字框，让人以为还在输入
            if obj is self.window():
                self.blur_editor()
        return super().eventFilter(obj, event)

    def _hit_spin(self, global_pos: QPoint) -> bool:
        """全局坐标是否命中某个数字框（含其内部编辑器区域）。"""
        for spin in (self.w_spin, self.h_spin):
            if spin.isVisible() and \
                    spin.rect().contains(spin.mapFromGlobal(global_pos)):
                return True
        return False

    # ── 吞掉徽章空白处的鼠标事件，防止穿透为画布操作（重选/取消） ──
    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()

    def mouseMoveEvent(self, event):
        event.accept()

    def mouseDoubleClickEvent(self, event):
        event.accept()

    def wheelEvent(self, event):
        event.accept()

    def contextMenuEvent(self, event):
        event.accept()
