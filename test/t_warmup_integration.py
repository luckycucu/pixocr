# test/t_warmup_integration.py
"""启动预热集成测试：走真实的 PixOCRApp 预热链路（t_warmup.py 只测组件本身）。

守护四点：
1. 预热确实被触发并跑完（真实控制器链路，而非直接 new CaptureWarmup）；
2. 预热全程不留下任何顶层窗口 / 遮罩 / 贴图（WA_DontShowOnScreen 生效，
   用户看不到闪烁，会话互斥不被污染）；
3. 预热完成后真实截图路径仍正常（遮罩能弹出、可取消）；
4. 预热期间若出现真实会话，预热**主动让路**而非抢占。

运行：python test/t_warmup_integration.py
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "Passsthrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEvent

import pixocr.main as app_main
from pixocr.ui.overlay import ScreenshotOverlay
from pixocr.ui.pin_window import PinWindow


def spin(app, pred, timeout=20.0, step=0.002):
    """转事件循环直到 pred() 为真（或超时）。"""
    t0 = time.perf_counter()
    while not pred():
        app.processEvents()
        time.sleep(step)
        if time.perf_counter() - t0 > timeout:
            return False
    app.processEvents()
    return True


def drain(app, rounds=8):
    for _ in range(rounds):
        app.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def count_leftovers(app):
    return [w for w in QApplication.topLevelWidgets()
            if isinstance(w, ScreenshotOverlay)]


def scenario_warmup_completes(app):
    """1~3：预热跑完且不留痕，随后真实截图正常。"""
    ctrl = app_main.PixOCRApp()
    ctrl._start_warmup()
    warm = ctrl._warmup
    assert warm is not None, "_start_warmup 未创建预热任务"

    # 静默守卫：预热全程任何顶层窗口都不得映射到真实屏幕（如放大镜闪现回归）。
    # visible 且未挂 WA_DontShowOnScreen 即上屏；不能复用 spin()——它也服务
    # 真实截图场景，那里遮罩上屏是预期行为。
    from PySide6.QtCore import Qt as _Qt

    def mapped():
        return [w for w in QApplication.topLevelWidgets()
                if w.isVisible()
                and not w.testAttribute(_Qt.WidgetAttribute.WA_DontShowOnScreen)]

    t_warm0 = time.perf_counter()
    ok = False
    while time.perf_counter() - t_warm0 < 25.0:
        app.processEvents()
        time.sleep(0.002)
        assert not mapped(), "预热期间有窗口被映射到真实屏幕: %s" % mapped()
        if warm.done:
            ok = True
            break
    assert ok, "预热未在 25s 内完成"
    assert not warm.cancelled, "空闲环境下预热被意外取消"

    assert ctrl.overlay is None, "预热污染了会话互斥状态（overlay 非 None）"
    assert not count_leftovers(app), \
        "预热残留 %d 个 ScreenshotOverlay" % len(count_leftovers(app))

    # 预热完成后真实截图路径必须照常工作
    t0 = time.perf_counter()
    ctrl.start_region_screenshot()
    assert spin(app, lambda: ctrl.overlay is not None, timeout=15.0), \
        "预热后真实截图未弹出遮罩"
    latency_ms = (time.perf_counter() - t0) * 1000
    print("[e2e] 预热后「触发→遮罩出现」%.1f ms" % latency_ms)

    ov = ctrl.overlay
    assert isinstance(ov, ScreenshotOverlay)
    assert ov.isVisible(), "遮罩未可见"

    ov.close()
    drain(app)
    assert ctrl.overlay is None, (
        "遮罩关闭后 self.overlay 未复位（destroyed 实参是重包装对象，"
        "handler 必须用捕获值，否则留下悬空引用）")

    # 悬空引用会让会话互斥与预热 is_busy 判据恒为真 → 再截一次验证可恢复
    ctrl.start_region_screenshot()
    assert spin(app, lambda: ctrl.overlay is not None, timeout=15.0), \
        "遮罩关闭后无法再次截图（会话互斥被悬空引用卡死）"
    ov2 = ctrl.overlay
    ov2.close()
    drain(app)

    ctrl._cancel_warmup()
    ctrl.cleanup()
    return latency_ms


def scenario_yields_to_real_session(app):
    """4：预热期间出现真实会话时主动让路。"""
    from pixocr.utils.config import AppConfig
    from pixocr.core.capture.monitors import bounding_box, enum_monitors
    from pixocr.core.capture.screen import ScreenCapture

    ctrl = app_main.PixOCRApp()
    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    pixmap = ScreenCapture.grab_screen(ScreenCapture.get_screen_at(
        __import__("PySide6.QtGui", fromlist=["QCursor"]).QCursor.pos()))

    # 先建一个真实贴图，让 is_busy() 成立
    pin = PinWindow(pixmap, config=AppConfig())
    ctrl.pin_windows.append(pin)
    pin.show()

    ctrl._start_warmup()
    warm = ctrl._warmup
    assert warm is not None
    warm.start()
    assert spin(app, lambda: warm.done, timeout=10.0), \
        "预热在有会话时未及时退出"

    assert warm.cancelled, "有真实会话时预热未让路"
    assert not count_leftovers(app), \
        "让路路径残留遮罩：%d" % len(count_leftovers(app))
    assert ctrl.pin_windows == [pin], "让路路径误动了贴图列表"

    pin.close()
    drain(app)
    ctrl.pin_windows.clear()
    ctrl._cancel_warmup()
    ctrl.cleanup()


def main() -> int:
    if not app_main.check_single_instance():
        print("[skip] 已有实例运行")
        return 0

    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    failures = []

    for name, fn in (("预热链路 + 真实截图", scenario_warmup_completes),
                     ("真实会话下让路", scenario_yields_to_real_session)):
        print("\n=== %s ===" % name)
        try:
            fn(app)
            print("[OK] %s" % name)
        except Exception as e:
            import traceback
            traceback.print_exc()
            failures.append("%s: %r" % (name, e))
        drain(app)

    print()
    if failures:
        for f in failures:
            print("[FAIL] %s" % f)
        return 1
    print("预热集成测试通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())