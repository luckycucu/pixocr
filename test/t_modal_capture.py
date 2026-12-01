# test/t_modal_capture.py
"""回归验证：应用级模态弹窗存在时，截图/OCR 等快捷键不得卡死。

背景缺陷：设置页「模型信息」等弹窗原使用 QDialog.exec()/setModal(True)，
属于 Qt 应用级模态。其存在期间按 F4 时，后台抓帧与 ScreenshotOverlay
仍会创建并显示，但遮罩被 Qt 禁用输入——全屏可见却无法框选/取消，
表现为卡死；按 ESC 关掉模态弹窗后遮罩才恢复（用户可复现的旁证）。

修复分两层：
1. 模型信息弹窗改为窗口级模态 + 异步 open()（test/test_ocr_model_page.py
   覆盖），弹窗保留且截图遮罩可正常交互；
2. pixocr.main._after_dismissing_modals 在启动新窗口前先关闭其余最上层
   应用级模态弹窗，待其嵌套事件循环退出后再执行动作；窗口级模态
   （模型复制进度框等）只阻塞父窗口，不影响遮罩，不处理。

验证点：
1. 应用级模态弹窗（exec）：弹窗被关闭，动作在 exec 退出后执行一次，
   执行时已无模态弹窗；
2. 窗口级模态弹窗：动作立即执行，弹窗保持打开；
3. 无弹窗：动作同步执行，不增加延迟；
4. 多层应用级模态：全部关闭后动作执行一次；
5. 拒绝关闭的弹窗：重试有上限，不进入截图、不出现死循环；
6. 通用 MessageDialog（exec + 窗口级模态）：F4 动作执行时弹窗仍可见。

运行：python test/t_modal_capture.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

import pixocr.main as app_main
from pixocr.ui.widgets import message_dialog


def spin(app, pred, timeout=2.0):
    """转事件循环直到 pred() 为真或超时。"""
    deadline = time.perf_counter() + timeout
    while not pred() and time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
    return pred()


def stub_controller():
    """不跑 PixOCRApp.__init__（避免托盘/热键等副作用），只测入口包装。"""
    ctrl = app_main.PixOCRApp.__new__(app_main.PixOCRApp)
    calls = []

    def record(slot):
        return lambda: calls.append(
            (slot, QApplication.activeModalWidget()))

    ctrl._start_region_screenshot = record("region")
    ctrl._start_ocr_capture = record("ocr")
    ctrl._start_fullscreen_screenshot = record("fullscreen")
    ctrl._start_clipboard_history = record("clipboard")
    return ctrl, calls


def case_app_modal_exec(app, problems):
    """1：QDialog.exec()（应用级模态）→ 先关闭弹窗，再执行截图动作。"""
    ctrl, calls = stub_controller()
    dlg = QDialog()
    dlg.setModal(True)
    finished = []
    dlg.finished.connect(finished.append)

    # 定时器在 exec() 的嵌套事件循环里模拟按 F4
    QTimer.singleShot(30, ctrl.start_ocr_recognition)
    QTimer.singleShot(2000, dlg.reject)          # 兜底：测试不悬挂
    dlg.show()
    dlg.exec()

    if not spin(app, lambda: calls):
        problems.append("应用级模态：exec 退出后动作未执行")
    if dlg.isVisible():
        problems.append("应用级模态：弹窗未被关闭")
    if not finished:
        problems.append("应用级模态：弹窗未结束 exec 事件循环")
    if len(calls) != 1:
        problems.append(f"应用级模态：动作执行次数应为 1，实际 {len(calls)}")
    elif calls[0][1] is not None:
        problems.append("应用级模态：动作执行时仍存在模态弹窗")


def case_window_modal(app, problems):
    """2：窗口级模态（如模型复制进度框）不阻塞遮罩，不应被关闭。"""
    ctrl, calls = stub_controller()
    dlg = QDialog()
    dlg.setWindowModality(Qt.WindowModal)
    dlg.show()
    app.processEvents()

    ctrl.start_ocr_recognition()
    app.processEvents()

    if not calls:
        problems.append("窗口级模态：动作应立即执行")
    if not dlg.isVisible():
        problems.append("窗口级模态：弹窗不应被关闭")
    dlg.reject()
    app.processEvents()


def case_custom_window_modal(app, problems):
    """6：MessageDialog（exec + 窗口级模态）→ 弹窗保留，动作立即执行。"""
    ctrl, calls = stub_controller()
    dlg = message_dialog.MessageDialog(
        None, "确认", "测试窗口级模态", mode="confirm")
    if dlg.windowModality() != Qt.WindowModal:
        problems.append("通用弹窗：应为窗口级模态")
    seen = {}

    def record():
        seen["visible"] = dlg.isVisible()
        seen["modal"] = QApplication.activeModalWidget()
        calls.append(("ocr", QApplication.activeModalWidget()))

    ctrl._start_ocr_capture = record
    QTimer.singleShot(30, ctrl.start_ocr_recognition)
    QTimer.singleShot(300, dlg.reject)      # 兜底：测试不悬挂
    dlg.exec()

    if not calls:
        problems.append("通用弹窗：F4 动作未执行")
    if not seen.get("visible"):
        problems.append("通用弹窗：动作执行时弹窗不应被关闭")
    if seen.get("modal") is not dlg:
        problems.append("通用弹窗：动作执行时活动模态应仍是该弹窗")
    if len(calls) != 1:
        problems.append(f"通用弹窗：动作执行次数应为 1，实际 {len(calls)}")


def case_no_modal(app, problems):
    """3：无弹窗时动作同步执行（不额外延迟）。"""
    ctrl, calls = stub_controller()
    ctrl.start_region_screenshot()      # 不转事件循环
    if len(calls) != 1 or calls[0][0] != "region":
        problems.append("无弹窗：动作应同步执行一次")
    ctrl.start_fullscreen_screenshot()
    ctrl.open_clipboard_history()
    if [c[0] for c in calls] != ["region", "fullscreen", "clipboard"]:
        problems.append(f"无弹窗：入口分发异常 {[c[0] for c in calls]}")


def case_nested_modals(app, problems):
    """4：多层应用级模态 → 逐层关闭后动作执行一次。"""
    ctrl, calls = stub_controller()
    outer = QDialog()
    outer.setModal(True)
    outer.show()
    inner = QDialog()
    inner.setModal(True)
    inner.show()
    app.processEvents()

    ctrl.start_ocr_recognition()
    if not spin(app, lambda: calls):
        problems.append("多层模态：动作未执行")
    if outer.isVisible() or inner.isVisible():
        problems.append("多层模态：弹窗未全部关闭")
    if len(calls) != 1:
        problems.append(f"多层模态：动作执行次数应为 1，实际 {len(calls)}")
    elif calls[0][1] is not None:
        problems.append("多层模态：动作执行时仍存在模态弹窗")


class _StubbornDialog(QDialog):
    def closeEvent(self, event):
        event.ignore()


def case_stubborn_modal(app, problems):
    """5：拒绝关闭的弹窗 → 有界重试，不进入截图、不死循环。"""
    ctrl, calls = stub_controller()
    dlg = _StubbornDialog()
    dlg.setModal(True)
    dlg.show()
    app.processEvents()

    ctrl.start_ocr_recognition()
    # 重试链为 4 次 0ms 定时器，0.3s 足够跑完并触发放弃日志
    spin(app, lambda: False, timeout=0.3)

    if calls:
        problems.append("拒绝关闭：不应继续进入截图")
    if not dlg.isVisible():
        problems.append("拒绝关闭：弹窗不应被强行关闭")
    dlg.reject()
    app.processEvents()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    problems = []

    case_no_modal(app, problems)
    case_app_modal_exec(app, problems)
    case_window_modal(app, problems)
    case_custom_window_modal(app, problems)
    case_nested_modals(app, problems)
    case_stubborn_modal(app, problems)

    if problems:
        for p in problems:
            print(f"FAIL: {p}")
        return 1
    print("全部通过：模态弹窗不再阻塞截图入口")
    return 0


if __name__ == "__main__":
    sys.exit(main())
