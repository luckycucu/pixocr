# test/test_e2e_screenshot.py
"""端到端截图流程测试：
真实启动应用 → 后台抓帧弹出跨屏遮罩 → 驱动鼠标处理器拖拽框选 → 确认生成贴图 →
二次截图取消路径。
说明：QApplication.sendEvent 合成鼠标事件在本机 PySide6 6.11 对本类窗口存在
原生崩溃怪癖（重构前旧版同样复现，与本次改动无关），故以直接调用事件处理器
的方式驱动，覆盖逻辑等价。

（save_history 被替换为空操作，避免污染真实历史目录）
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

import pixocr.utils.utils
from pixocr.utils import utils

_real_save_history = utils.save_history
utils.save_history = lambda *a, **k: None  # 隔离副作用

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QMouseEvent, QPointingDevice

from pixocr.main import PixOCRApp

_DEVICE = QPointingDevice.primaryPointingDevice()


def _evt(etype, w, pos: QPoint, button=Qt.NoButton):
    gp = QPointF(w.mapToGlobal(pos))
    return QMouseEvent(etype, QPointF(pos), gp,
                       button, button, Qt.NoModifier, _DEVICE)


def _wait_overlay(app, ctrl, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        ov = ctrl.overlay
        if ov is not None:
            try:
                if ov.isVisible():
                    return ov
            except RuntimeError:
                pass
        time.sleep(0.05)
    return None


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    ctrl = PixOCRApp()

    try:
        # ── 1. 触发区域截图，等待跨屏遮罩出现 ──
        ctrl.start_region_screenshot()
        ov = _wait_overlay(app, ctrl)
        assert ov is not None, "遮罩未出现（后台抓帧超时）"
        geo = ov.desktop_geo()
        assert ov.width() == geo.width() and ov.height() == geo.height()
        print(f"[1] 遮罩出现 ({geo.x()},{geo.y()}) {geo.width()}x{geo.height()}")

        # ── 2. 拖拽框选（本地坐标 300,250 → 800,550）──
        a, b = QPoint(300, 250), QPoint(800, 550)
        ov.mouseMoveEvent(_evt(QEvent.MouseMove, ov, a))
        ov.mousePressEvent(_evt(QEvent.MouseButtonPress, ov, a, Qt.LeftButton))
        steps = [(a.x() + (b.x() - a.x()) * i // 8,
                  a.y() + (b.y() - a.y()) * i // 8) for i in range(1, 9)]
        for x, y in steps:
            ov.mouseMoveEvent(_evt(QEvent.MouseMove, ov, QPoint(x, y),
                                   Qt.LeftButton))
        ov.mouseReleaseEvent(_evt(QEvent.MouseButtonRelease, ov, b,
                                  Qt.LeftButton))
        app.processEvents()
        sel = ov.selection
        assert sel.selected, "拖拽后选区未生效"
        r = sel.rect
        assert r.isValid() and abs(r.width() - 500) <= 2 \
            and abs(r.height() - 300) <= 2, f"选区尺寸异常 {r}"
        print(f"[2] 框选生效 {r}（物理≈{round(r.width() * ov.scale_factor())}"
              f"x{round(r.height() * ov.scale_factor())}）")

        # ── 3. 确认 → 贴图窗口创建 ──
        ov.capture_svc.confirm_capture()
        deadline = time.time() + 5
        while time.time() < deadline and not ctrl.pin_windows:
            app.processEvents()
            time.sleep(0.05)
        assert ctrl.pin_windows, "确认后未创建贴图"
        pin = ctrl.pin_windows[0]
        pm = pin.original_pixmap
        exp_w, exp_h = round(r.width() * ov.scale_factor()), \
            round(r.height() * ov.scale_factor())
        assert abs(pm.width() - exp_w) <= 3 and abs(pm.height() - exp_h) <= 3, \
            f"贴图尺寸 {pm.width()}x{pm.height()} != ≈{exp_w}x{exp_h}"
        print(f"[3] 贴图已创建 {pm.width()}x{pm.height()} "
              f"(dpr={pm.devicePixelRatio():.3f})")

        # ── 4. 二次截图 → 拖拽后 Esc 取消路径 ──
        ctrl.start_region_screenshot()
        ov2 = _wait_overlay(app, ctrl)
        assert ov2 is not None, "二次遮罩未出现"
        a2 = QPoint(100, 100)
        ov2.mousePressEvent(_evt(QEvent.MouseButtonPress, ov2, a2,
                                 Qt.LeftButton))
        ov2.mouseMoveEvent(_evt(QEvent.MouseMove, ov2, QPoint(400, 300),
                                Qt.LeftButton))
        ov2.mouseReleaseEvent(_evt(QEvent.MouseButtonRelease, ov2,
                                   QPoint(400, 300), Qt.LeftButton))
        app.processEvents()
        assert ov2.selection.selected, "二次框选未生效"
        # Esc 取消（与 shortcut/cancel 注册表同一入口）
        ov2.capture_svc.cancel_screenshot()
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        assert ctrl.overlay is None, "取消后 overlay 引用未清空"
        print("[4] 取消路径正常")

        # ── 5. 无选区右键取消路径 ──
        ctrl.start_region_screenshot()
        ov3 = _wait_overlay(app, ctrl)
        assert ov3 is not None
        ov3.capture_svc.cancel()
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        assert ctrl.overlay is None
        print("[5] 右键取消路径正常")

        print("\n端到端测试通过")
        return 0
    finally:
        ctrl.cleanup()


if __name__ == "__main__":
    sys.exit(main())
