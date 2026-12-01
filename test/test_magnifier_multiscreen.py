# test/test_magnifier_multiscreen.py
"""放大镜多屏精确模式回归测试（真实光标驱动）：
OS 级 SetCursorPos 移动物理光标 → 遮罩收到真实 mouseMove →
验证放大镜采样点 == 光标正下方底图像素，窗口原生落点 == 预期位置。
覆盖副屏 / 主屏 / 翻转边界多种目标点。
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
from PySide6.QtCore import QPoint

from pixocr.main import PixOCRApp

user32 = ctypes.windll.user32


def set_cursor_phys(x: int, y: int) -> None:
    assert user32.SetCursorPos(int(x), int(y))


def get_cursor_phys():
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def native_rect(widget) -> tuple[int, int, int, int]:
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
        scale = ov.scale_factor()

        # 拦截精确更新调用，记录最近一次参数
        recorded = {}
        orig = ov.magnifier_ctrl.update_screen_position_exact

        def spy(sample_xy, place_pos, pixmap, pos_text):
            recorded["args"] = (tuple(sample_xy),
                                (place_pos.x(), place_pos.y()), pos_text)
            return orig(sample_xy, place_pos, pixmap, pos_text)

        ov.magnifier_ctrl.update_screen_position_exact = spy

        # 预热：先在主屏中心建立悬停态，避免首个目标偶发丢事件
        set_cursor_phys(1280, 700)
        deadline = time.time() + 3
        while time.time() < deadline:
            app.processEvents()
            time.sleep(0.02)
            if "args" in recorded:
                break

        # 目标物理点：副屏三处 + 主屏两处（含右下翻转边界附近）
        targets = [
            (-2000, 300),   # 副屏中部
            (-2500, 120),   # 副屏左上角附近
            (-1000, 1350),  # 副屏下部（垂直翻转触发区）
            (500, 400),     # 主屏左上区
            (2400, 1380),   # 主屏右下角（双翻转触发区）
        ]
        for tx, ty in targets:
            recorded.clear()
            set_cursor_phys(tx, ty)
            deadline = time.time() + 3
            while time.time() < deadline and "args" not in recorded:
                app.processEvents()
                time.sleep(0.02)
            if "args" not in recorded:
                # 偶发事件丢失：重发一次光标位置再等待
                set_cursor_phys(tx, ty)
                deadline = time.time() + 3
                while time.time() < deadline and "args" not in recorded:
                    app.processEvents()
                    time.sleep(0.02)
            assert "args" in recorded, f"未捕获放大镜更新 ({tx},{ty})"
            time.sleep(0.1)
            for _ in range(8):
                app.processEvents()

            # 以实测物理光标为基准（SetCursorPos/事件量化存在 ±1 舍入）
            cx, cy = get_cursor_phys()
            sample, place_qt, pos_text = recorded["args"]

            # 1. 采样点 == 光标正下方底图像素（±1 舍入）
            exp_sample = (cx - bbox.left, cy - bbox.top)
            assert abs(sample[0] - exp_sample[0]) <= 1 \
                and abs(sample[1] - exp_sample[1]) <= 1, \
                f"采样偏移 ({cx},{cy}): {sample} != {exp_sample}"

            # 2. 坐标文本 == 实际采样点物理坐标（事件量化允许 ±1）
            import re
            m = re.fullmatch(r"\((-?\d+),(-?\d+)\)", pos_text)
            assert m, f"坐标文本格式错误: {pos_text}"
            assert abs(int(m.group(1)) - cx) <= 1 \
                and abs(int(m.group(2)) - cy) <= 1, \
                f"坐标文本 {pos_text} 偏离实测光标 ({cx},{cy})"

            # 3. 放大镜窗口原生落点 == 预期（翻转+钳制后）
            px, py = ov._magnifier_place_native(cx, cy)
            l, t, r, b = native_rect(ov.magnifier)
            assert abs(l - px) <= 2 and abs(t - py) <= 2, \
                f"窗口落点 ({cx},{cy}): native=({l},{t}) != ({px},{py})"

            print(f"[OK] req=({tx},{ty}) cur=({cx},{cy}) sample={sample} "
                  f"native=({l},{t}) text={pos_text}")

        print("\n放大镜多屏精确模式全部通过")
        return 0
    finally:
        ctrl.cleanup()


if __name__ == "__main__":
    sys.exit(main())
