# test/test_editbar_placement.py
"""编辑栏/子栏定位回归测试（真实窗口原生矩形断言）：
框选后编辑栏应贴选区下缘、右缘对齐选区，越界时翻转到上方。
覆盖：主屏右部（用户报告的缩进选区内场景）、副屏左部、底部翻转。
"""
import sys
import os
import time
import ctypes
import ctypes.wintypes as wt

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

import pixocr.utils.utils

pixocr.utils.utils.save_history = lambda *a, **k: None  # 隔离副作用

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint, QRect

from pixocr.main import PixOCRApp

user32 = ctypes.windll.user32


def native_rect(widget):
    rc = wt.RECT()
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect(int(widget.winId()), ctypes.byref(rc))
    return rc.left, rc.top, rc.right, rc.bottom


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    ctrl = PixOCRApp()

    try:
        ctrl.start_region_screenshot()
        deadline = time.time() + 15
        ov = None
        while time.time() < deadline:
            app.processEvents()
            if ctrl.overlay is not None:
                try:
                    if ov is None and ctrl.overlay.isVisible():
                        ov = ctrl.overlay
                        break
                except RuntimeError:
                    pass
            time.sleep(0.05)
        assert ov is not None, "遮罩未出现"
        for _ in range(20):
            app.processEvents()
            time.sleep(0.02)

        bbox = ov._bbox
        s = ov.scale_factor()
        b = ov.canvas_rect_in_view()
        gap = 5  # edit_bar._OFFSET_Y

        # 子栏本地定位标志 + 钳制边界 = 画布本地矩形
        assert ov.is_child_bars_local is True
        pb = ov.placement_bounds()
        assert pb == b, f"placement_bounds {pb} != 画布 {b}"

        def to_native(lx, ly):
            return (bbox.left + round(lx * s), bbox.top + round(ly * s))

        cases = [
            ("主屏右部-下方有空间", (2200, 700), (3200, 1000)),
            ("副屏左部",           (100, 150),  (700, 500)),
            ("副屏深左缘",         (20, 300),   (400, 600)),
            ("主屏底部-触发上翻",   (2200, 1050), (3200, 1220)),
        ]
        for name, a, bb in cases:
            sel = ov.selection
            sel.reset()
            ov.edit_bar_mgr.hide_editbar()
            ov.edit_ctrl.reset_edit_state()
            # 与生产 _reset_selection 一致：重置后恢复标注底图
            ov.edit_ctrl.edit_pixmap = ov._base_pixmap
            sel.start_select(QPoint(*a))
            sel.update_select(QPoint(*bb))
            assert sel.finish_select()
            ov._enter_capture_state()
            for _ in range(15):
                app.processEvents()
                time.sleep(0.02)

            bar = ov.edit_bar_mgr._editbar
            assert bar is not None and bar.isVisible(), f"{name}: 编辑栏未显示"
            bl, bt_, br, bbm = native_rect(bar)

            sel_nr_x, sel_nb_y = to_native(bb[0], bb[1])
            sel_nt_y = to_native(a[0], a[1])[1]
            bar_h_native = round(bar.height() * s)

            # 复算与实现一致的预期本地位置（右缘对齐 + 左/上钳制 + 下翻）
            bar_w_l, bar_h_l = bar.width(), bar.height()
            ex = bb[0] - bar_w_l
            if ex + bar_w_l > b.right():
                ex = b.right() - bar_w_l
            if ex < b.left():
                ex = b.left()
            ey = bb[1] + gap
            if ey + bar_h_l > b.bottom():
                ey = a[1] - bar_h_l - gap
            if ey < b.top():
                ey = b.top()
            en_l, en_t = to_native(ex, ey)
            en_r = en_l + round(bar_w_l * s)
            en_b = en_t + round(bar_h_l * s)

            assert abs(bl - en_l) <= 3 and abs(bt_ - en_t) <= 3 \
                and abs(br - en_r) <= 3 and abs(bbm - en_b) <= 3, \
                f"{name}: native=({bl},{bt_})-({br},{bbm}) " \
                f"!= 预期=({en_l},{en_t})-({en_r},{en_b})"
            # 整体在虚拟桌面内
            assert bbox.left <= bl and br <= bbox.right
            assert bbox.top <= bt_ and bbm <= bbox.bottom
            print(f"[OK] {name}: native=({bl},{bt_})-({br},{bbm})")

            ov.selection.reset()
            ov.edit_bar_mgr.hide_editbar()
            ov.edit_ctrl.reset_edit_state()
            ov.edit_ctrl.edit_pixmap = ov._base_pixmap
            app.processEvents()

        # ── 拖动选框期间子栏挂起、松开按新位置恢复 ──
        from PySide6.QtCore import Qt, QPointF, QEvent
        from PySide6.QtGui import QMouseEvent, QPointingDevice
        sel = ov.selection
        sel.start_select(QPoint(300, 200))
        sel.update_select(QPoint(900, 600))
        assert sel.finish_select()
        ov._enter_capture_state()
        for _ in range(10):
            app.processEvents()
            time.sleep(0.02)
        bar = ov.edit_bar_mgr._editbar
        assert bar.isVisible(), "拖动前编辑栏应显示"

        # 走真实鼠标处理路径（直调处理器，与 e2e 同款）
        dev = QPointingDevice.primaryPointingDevice()

        def evt(etype, p):
            gp = QPointF(ov.mapToGlobal(p))
            return QMouseEvent(etype, QPointF(p), gp,
                               Qt.LeftButton, Qt.LeftButton,
                               Qt.NoModifier, dev)

        ov.mousePressEvent(evt(QEvent.MouseButtonPress, QPoint(500, 350)))
        ov.mouseMoveEvent(evt(QEvent.MouseMove, QPoint(700, 400)))
        for _ in range(6):
            app.processEvents()
        assert sel.moving, "未进入移动状态"
        assert not bar.isVisible(), "拖动中编辑栏未隐藏"

        ov.mouseReleaseEvent(evt(QEvent.MouseButtonRelease, QPoint(700, 400)))
        for _ in range(10):
            app.processEvents()
            time.sleep(0.02)
        assert not sel.moving and sel.selected
        assert bar.isVisible(), "松开后编辑栏未恢复"
        # 恢复后贴新位置（右缘对齐 + 下缘 gap）
        bl, bt_, br, bbm = native_rect(bar)
        exp_r = to_native(sel.rect.right(), 0)[0]
        exp_t = to_native(0, sel.rect.bottom() + 5)[1]
        assert abs(br - exp_r) <= 3 and abs(bt_ - exp_t) <= 3, \
            f"恢复位置错误: 右缘 {br}!={exp_r} 上缘 {bt_}!={exp_t}"
        print(f"[OK] 拖动挂起/恢复: 拖后 native=({bl},{bt_})-({br},{bbm})")

        print("\n编辑栏定位全部通过")
        return 0
    finally:
        ctrl.cleanup()


if __name__ == "__main__":
    sys.exit(main())
