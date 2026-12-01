# test/test_ocr_overlay.py
"""OCR 框选模式端到端测试：
托盘入口 → OCR 专用遮罩（智能选框/放大镜默认关闭）→ 手动拖拽 →
自动弹出识别对话框。鼠标事件以直接调用处理器方式驱动（与
test_e2e_screenshot 同理，绕开 sendEvent 的原生崩溃怪癖）。
save_history 被替换为空操作隔离副作用。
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

pixocr.utils.utils.save_history = lambda *a, **k: None  # 隔离副作用

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent, QTimer
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QMouseEvent, QPointingDevice

import pixocr.main as app_main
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
    app.setQuitOnLastWindowClosed(False)
    ctrl = PixOCRApp()

    try:
        # ── 1. 托盘「文字识别」→ OCR 遮罩出现 ──
        ctrl.tray.ocr_requested.emit()
        ov = _wait_overlay(app, ctrl)
        assert ov is not None, "OCR 遮罩未出现"
        assert ov._ocr_mode, "遮罩未进入 OCR 模式"
        print(f"[1] OCR 遮罩出现 ({ov.x()},{ov.y()}) {ov.width()}x{ov.height()}")

        # ── 2. 空闲悬停：无智能选框候选；放大镜默认关闭不显示 ──
        ov.mouseMoveEvent(_evt(QEvent.MouseMove, ov, QPoint(500, 400)))
        app.processEvents()
        assert not ov.selection.pending_rect.isValid(), \
            "OCR 模式默认不应启用智能选框"
        assert not ov.magnifier.isVisible(), "OCR 模式放大镜默认应关闭"
        print("[2] 智能选框/放大镜默认关闭（悬停无候选、无放大镜）")

        # ── 2b. 临时开启放大镜 → 悬停显示 → 恢复配置原状 ──
        had_key = "ocr/magnifier_enabled" in ov.config._data
        prev_val = ov.config.ocr_magnifier_enabled
        try:
            ov.config.ocr_magnifier_enabled = True
            ov.mouseMoveEvent(_evt(QEvent.MouseMove, ov, QPoint(600, 420)))
            app.processEvents()
            assert ov.magnifier.isVisible(), "开启放大镜后悬停应显示"
        finally:
            if had_key:
                ov.config.ocr_magnifier_enabled = prev_val
            else:
                ov.config.reset(["ocr/magnifier_enabled"])
            ov.magnifier.hide()
        print("[2b] 开启放大镜后悬停正常显示")

        # ── 3. 拖拽框选完成 → 自动弹出 OCR 对话框 ──
        got = {"pixmap": None}
        ov.ocr_region_captured.connect(lambda pm: got.__setitem__("pixmap", pm))
        a, b = QPoint(300, 250), QPoint(900, 550)
        ov.mousePressEvent(_evt(QEvent.MouseButtonPress, ov, a, Qt.LeftButton))
        steps = [(a.x() + (b.x() - a.x()) * i // 8,
                  a.y() + (b.y() - a.y()) * i // 8) for i in range(1, 9)]
        for x, y in steps:
            ov.mouseMoveEvent(_evt(QEvent.MouseMove, ov, QPoint(x, y),
                                   Qt.LeftButton))
        ov.mouseReleaseEvent(_evt(QEvent.MouseButtonRelease, ov, b,
                                  Qt.LeftButton))
        app.processEvents()
        time.sleep(0.3)
        app.processEvents()

        pm = got["pixmap"]
        assert pm is not None and not pm.isNull(), "框选完成未发出 OCR 图像"
        exp_w = round(600 * ov.scale_factor())
        assert abs(pm.width() - exp_w) <= 4, \
            f"裁剪宽度 {pm.width()} != ≈{exp_w}"
        print(f"[3] 选区图像已交付 {pm.width()}x{pm.height()} "
              f"(dpr={pm.devicePixelRatio():.3f})")
        assert ctrl.overlay is None, "OCR 框选完成后遮罩未关闭"

        # 工具窗口自动弹出并开始识别
        deadline = time.time() + 10
        while time.time() < deadline and not ctrl._ocr_dialogs:
            app.processEvents()
            time.sleep(0.05)
        assert ctrl._ocr_dialogs, "OCR 工具窗口未自动弹出"
        win = ctrl._ocr_dialogs[0]
        while win.is_busy():
            app.processEvents()
            time.sleep(0.05)
        text = win.ocr_text.toPlainText().replace(" ", "")
        print(f"[4] 识别结果文本 {len(text)} 字符")

        # 关闭窗口：deleteLater 需要真实事件循环才能派发，
        # 故收尾阶段交由 exec 内的定时器链驱动（与生产环境一致）
        outcome = {"removed": False}

        def _check_removed():
            outcome["removed"] = not ctrl._ocr_dialogs
            app.quit()

        def _close_dialog():
            win.close()
            QTimer.singleShot(250, _check_removed)

        QTimer.singleShot(0, _close_dialog)
        app.exec()
        assert outcome["removed"], "窗口关闭后引用未释放"

        print("\nOCR 框选模式端到端测试通过")
        return 0
    finally:
        ctrl.cleanup()


if __name__ == "__main__":
    sys.exit(main())
