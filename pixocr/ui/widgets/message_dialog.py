# pixocr/ui/widgets/message_dialog.py
"""设置页/OCR 窗口通用弹窗：确认、通知、错误。

统一替代 QMessageBox：外观与「模型信息」弹窗一致（frameless 圆角 +
自绘标题栏），并使用 **窗口级模态**。窗口级模态只阻塞弹窗的父窗口
层级；截图遮罩、OCR 窗口等独立顶层窗口仍可正常交互，因此弹窗打开时
按 F4 不会出现「遮罩可见但无法框选」的卡死。

错误模式把完整错误文本放进只读文本框：支持鼠标选中、Ctrl+C，并额外
提供「复制」按钮，便于用户把下载/删除等失败信息粘贴到 issue。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (
    QGuiApplication, QIcon, QTextDocument, QTextOption,
)
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QToolButton, QVBoxLayout,
)

from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_nav_icons

_WIDTH = 440
_ERROR_MIN_H = 92
_ERROR_MAX_H = 340
_COPY_FEEDBACK_MS = 1200


class MessageDialog(QDialog):
    """通用弹窗：`mode` 为 ``confirm`` / ``info`` / ``error``。

    - confirm：取消 + 主按钮，返回是否确认；
    - info：正文标签，仅「确定」；
    - error：正文放在只读文本框中，可选中复制，并提供「复制」按钮。
    """

    def __init__(self, parent, title: str, text: str, *,
                 mode: str = "info", danger: bool = False,
                 ok_text: str | None = None,
                 cancel_text: str | None = None):
        super().__init__(parent)
        if mode not in ("confirm", "info", "error"):
            raise ValueError(f"未知弹窗模式: {mode!r}")
        self._mode = mode
        self._text = text
        self._danger = danger
        self._ok_text = ok_text
        self._cancel_text = cancel_text
        self._centered = False
        self._copy_btn: QPushButton | None = None
        self._ok_btn: QPushButton | None = None

        # frameless 后标题由自绘标题栏展示，windowTitle 供辅助功能等场景
        self.setWindowTitle(title)
        self.setObjectName("messageDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        # 窗口级模态：只锁父窗口层级，不阻塞截图遮罩等独立顶层窗口。
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(_WIDTH)
        self.setStyleSheet(style.get_component("message_dialog"))
        self._build(title)

    # ── 构建 ──
    def _build(self, title: str):
        root = QFrame()
        root.setObjectName("msgRoot")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(10)

        # ── 标题栏 ──
        title_bar = QFrame()
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(0, 0, 0, 0)
        lbl_title = QLabel(title)
        lbl_title.setObjectName("msgTitle")
        # 错误弹窗标题用红色；info/confirm 保持正常文字色
        lbl_title.setProperty("state", self._mode)
        btn_close = QToolButton()
        btn_close.setObjectName("msgClose")
        btn_close.setIcon(QIcon(get_nav_icons()["setting_action_close"]))
        btn_close.setFixedSize(26, 26)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.reject)
        tb.addWidget(lbl_title)
        tb.addStretch(1)
        tb.addWidget(btn_close)
        outer.addWidget(title_bar)

        # ── 正文 ──
        if self._mode == "error":
            outer.addWidget(self._error_text())
        else:
            text = QLabel(self._text)
            text.setObjectName("msgText")
            text.setWordWrap(True)
            text.setTextFormat(Qt.PlainText)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            outer.addWidget(text)

        # ── 底部按钮 ──
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addStretch(1)
        if self._mode == "confirm":
            btn_cancel = QPushButton(
                self._cancel_text or self.tr("取消"))
            btn_cancel.setObjectName("msgSecondary")
            btn_cancel.setCursor(Qt.PointingHandCursor)
            btn_cancel.clicked.connect(self.reject)
            btns.addWidget(btn_cancel)

        if self._mode == "error" and self._text:
            self._copy_btn = QPushButton(self.tr("复制"))
            self._copy_btn.setObjectName("msgCopy")
            self._copy_btn.setCursor(Qt.PointingHandCursor)
            self._copy_btn.clicked.connect(self._copy_text)
            btns.addWidget(self._copy_btn)

        self._ok_btn = QPushButton(self._ok_text or self.tr("确定"))
        self._ok_btn.setObjectName("msgPrimary")
        self._ok_btn.setCursor(Qt.PointingHandCursor)
        self._ok_btn.setDefault(True)
        if self._danger:
            self._ok_btn.setProperty("kind", "danger")
        self._ok_btn.clicked.connect(self.accept)
        btns.addWidget(self._ok_btn)
        outer.addLayout(btns)

        if self._ok_btn is not None:
            self._ok_btn.setFocus()

    def _error_text(self) -> QPlainTextEdit:
        """只读错误文本框：可选中、Ctrl+C，超长内容滚动。"""
        edit = QPlainTextEdit()
        edit.setObjectName("msgErrorText")
        edit.setReadOnly(True)
        edit.setPlainText(self._text)
        edit.setFrameShape(QFrame.NoFrame)
        edit.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        edit.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        edit.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        # 按实际换行（含超长 URL 任意位置断行）估算高度，限高滚动。
        # QPlainTextEdit.document() 的 QPlainTextDocumentLayout 不做像素级
        # 换行高度统计，故用独立 QTextDocument 测量；ensurePolished() 让
        # QSS 中的 12px 字号先生效。
        edit.ensurePolished()
        doc = QTextDocument()
        doc.setDefaultFont(edit.font())
        option = doc.defaultTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(option)
        doc.setPlainText(self._text)
        doc.setTextWidth(_WIDTH - 52)
        height = int(doc.size().height()) + 18
        edit.setFixedHeight(
            max(_ERROR_MIN_H, min(_ERROR_MAX_H, height)))
        return edit

    # ── 交互 ──
    def _copy_text(self):
        """复制完整错误文本，并给出短暂按钮反馈。"""
        QGuiApplication.clipboard().setText(self._text)
        btn = self._copy_btn
        if btn is None:
            return
        btn.setText(self.tr("已复制"))
        btn.setEnabled(False)
        QTimer.singleShot(_COPY_FEEDBACK_MS, self._reset_copy_btn)

    def _reset_copy_btn(self):
        btn = self._copy_btn
        if btn is None:
            return
        try:
            btn.setText(self.tr("复制"))
            btn.setEnabled(True)
        except RuntimeError:      # 弹窗已销毁（防御）
            pass

    def showEvent(self, event):
        super().showEvent(event)
        if not self._centered:
            self._centered = True
            self._center_on_parent()

    def _center_on_parent(self):
        parent = self.parentWidget()
        if parent is None:
            return
        try:
            geo = parent.window().frameGeometry()
            self.move(geo.center() - self.rect().center())
        except RuntimeError:      # 父窗口已销毁（防御）
            pass


def _run(parent, title: str, text: str, mode: str) -> None:
    dlg = MessageDialog(parent, title, text, mode=mode)
    try:
        dlg.exec()
    finally:
        dlg.deleteLater()


def confirm(parent, title: str, text: str, *,
            danger: bool = False) -> bool:
    """窗口级模态确认框，返回是否点击了主按钮。"""
    dlg = MessageDialog(parent, title, text, mode="confirm", danger=danger)
    try:
        return dlg.exec() == QDialog.Accepted
    finally:
        dlg.deleteLater()


def show_info(parent, title: str, text: str):
    """窗口级模态普通通知。"""
    _run(parent, title, text, "info")


def show_error(parent, title: str, text: str):
    """窗口级模态错误通知；错误全文可选中并一键复制。"""
    _run(parent, title, text, "error")
