# test/test_app_startup.py
"""应用启动冒烟测试：真实事件循环 + 托盘 + 全局热键 + 启动预热 + 清理退出。"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

import pixocr.main as app_main
from pixocr.ui.overlay import ScreenshotOverlay


def main() -> int:
    if not app_main.check_single_instance():
        print("[skip] 已有实例运行")
        return 0
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    controller = app_main.PixOCRApp()
    result = {"ok": True, "warm_ok": False}

    # main() 里就是这一行把预热挂上事件循环的，这里手动复现以便断言
    QTimer.singleShot(app_main.WARMUP_DELAY_MS, controller._start_warmup)

    def verify():
        try:
            assert controller.tray is not None
            assert controller.hotkey is not None
            print("[startup] 托盘与热键初始化正常")

            warm = controller._warmup
            assert warm is not None, "预热任务未被调度"
            t0 = time.perf_counter()
            while not warm.done and time.perf_counter() - t0 < 20.0:
                app.processEvents()
                time.sleep(0.005)
            assert warm.done, "预热未在 20s 内完成"
            assert not warm.cancelled, "空闲环境下预热被意外取消"
            assert controller.overlay is None, "预热污染了会话互斥状态"
            leftover = [w for w in QApplication.topLevelWidgets()
                        if isinstance(w, ScreenshotOverlay)]
            assert not leftover, "预热残留 %d 个遮罩" % len(leftover)
            result["warm_ok"] = True
            print("[startup] 预热完成且无残留")
        except Exception as e:
            result["ok"] = False
            print(f"[startup] 异常: {e}")
        controller.cleanup()

    QTimer.singleShot(3000, verify)
    QTimer.singleShot(26000, app.quit)
    app.exec()
    assert result["ok"], "启动校验失败"
    assert result["warm_ok"], "启动预热校验失败"
    print("启动冒烟通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
