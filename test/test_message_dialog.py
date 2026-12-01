# test/test_message_dialog.py
"""通用自定义弹窗（MessageDialog）回归测试。

守护点：
1. 弹窗使用窗口级模态，而不是会阻塞截图遮罩的应用级模态；
2. 确认弹窗主按钮返回 True，取消/关闭返回 False；
3. 错误弹窗把完整错误放进只读文本框：可选中、可 Ctrl+C；
4. 「复制」按钮把错误全文写入剪贴板，并给出“已复制”反馈；
5. 危险操作主按钮带 danger 属性（主题中渲染为红色）。

运行：python test/test_message_dialog.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QLabel, QPlainTextEdit, QPushButton,
)

from pixocr.ui.styles import style
from pixocr.ui.widgets import message_dialog


def _click_active(object_name: str):
    dlg = QApplication.activeModalWidget()
    assert dlg is not None, "确认弹窗未进入模态事件循环"
    btn = dlg.findChild(QPushButton, object_name)
    assert btn is not None, f"找不到按钮 {object_name}"
    btn.click()


def case_properties(app, problems):
    dlg = message_dialog.MessageDialog(
        None, "测试标题", "测试正文", mode="info")
    try:
        if dlg.windowModality() != Qt.WindowModal:
            problems.append("弹窗应为 Qt.WindowModal")
        if dlg.windowTitle() != "测试标题":
            problems.append("窗口标题未设置")
        text = dlg.findChild(QLabel, "msgText")
        if text is None:
            problems.append("通知弹窗缺少正文标签")
        elif not text.textInteractionFlags() & Qt.TextSelectableByMouse:
            problems.append("通知正文应可鼠标选中")
    finally:
        dlg.deleteLater()


def case_confirm_true(app, problems):
    QTimer.singleShot(50, lambda: _click_active("msgPrimary"))
    if not message_dialog.confirm(None, "确认", "继续吗？"):
        problems.append("点击主按钮应返回 True")


def case_confirm_false(app, problems):
    QTimer.singleShot(50, lambda: _click_active("msgSecondary"))
    if message_dialog.confirm(None, "确认", "继续吗？"):
        problems.append("点击取消应返回 False")


def case_danger(app, problems):
    dlg_seen = {}

    def remember():
        dlg = QApplication.activeModalWidget()
        dlg_seen["kind"] = (
            dlg.findChild(QPushButton, "msgPrimary").property("kind"))
        _click_active("msgSecondary")

    QTimer.singleShot(50, remember)
    message_dialog.confirm(None, "删除", "确定删除吗？", danger=True)
    if dlg_seen.get("kind") != "danger":
        problems.append("危险操作主按钮应带 kind=danger")


def case_error_copy(app, problems):
    detail = "模型 xxx 下载失败：\nHTTPSConnectionPool(host='example.com'): 超时"
    dlg = message_dialog.MessageDialog(
        None, "下载失败", detail, mode="error")
    try:
        title = dlg.findChild(QLabel, "msgTitle")
        if title is None or title.property("state") != "error":
            problems.append("错误弹窗标题应带 state=error（主题中显示为红色）")
        edit = dlg.findChild(QPlainTextEdit, "msgErrorText")
        if edit is None:
            problems.append("错误弹窗缺少只读文本框")
            return
        if not edit.isReadOnly():
            problems.append("错误文本框应为只读")
        if edit.toPlainText() != detail:
            problems.append("错误文本框内容不完整")
        if not edit.textInteractionFlags() & Qt.TextSelectableByMouse:
            problems.append("错误文本应可鼠标选中")
        btn = dlg.findChild(QPushButton, "msgCopy")
        if btn is None:
            problems.append("错误弹窗缺少复制按钮")
            return
        QApplication.clipboard().clear()
        btn.click()
        app.processEvents()
        if QApplication.clipboard().text() != detail:
            problems.append("复制按钮未把完整错误写入剪贴板")
        if btn.text() != "已复制":
            problems.append("复制后缺少“已复制”反馈")
    finally:
        dlg.deleteLater()


def case_styles(app, problems):
    old = style.ACTIVE_STYLE
    try:
        for theme in ("light", "dark"):
            style.set_active(theme)
            if not style.get_component("message_dialog"):
                problems.append(f"{theme} 主题缺少 message_dialog 样式")
    finally:
        style.set_active(old)


def case_error_height(app, problems):
    """长错误日志应放宽高度，短错误仍保持紧凑。"""
    long_text = "\n".join(
        f"  [modelscope] line {i}: " + "x" * 60 for i in range(30))
    long_dlg = message_dialog.MessageDialog(
        None, "下载失败", long_text, mode="error")
    short_dlg = message_dialog.MessageDialog(
        None, "下载失败", "connection timed out", mode="error")
    try:
        long_dlg.show()
        short_dlg.show()
        app.processEvents()
        long_edit = long_dlg.findChild(QPlainTextEdit, "msgErrorText")
        short_edit = short_dlg.findChild(QPlainTextEdit, "msgErrorText")
        if long_edit.height() < 300:
            problems.append("长错误日志的弹窗高度未放宽")
        if short_edit.height() > 150:
            problems.append("短错误的弹窗不应被撑高")
    finally:
        long_dlg.close()
        short_dlg.close()
        long_dlg.deleteLater()
        short_dlg.deleteLater()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    problems = []

    case_properties(app, problems)
    case_styles(app, problems)
    case_confirm_true(app, problems)
    case_confirm_false(app, problems)
    case_danger(app, problems)
    case_error_copy(app, problems)
    case_error_height(app, problems)

    if problems:
        for p in problems:
            print(f"FAIL: {p}")
        return 1
    print("全部通过：MessageDialog 模态/确认/错误复制正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
