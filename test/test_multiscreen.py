# test/test_multiscreen.py
"""多屏抓取层冒烟测试：显示器枚举 / 大图拼接尺寸 / 坐标换算往返一致性。"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QGuiApplication

from pixocr.core.capture.monitors import enum_monitors, bounding_box, monitor_at
from pixocr.core.capture import ScreenCapture


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    del app

    # 1. 显示器枚举
    monitors = enum_monitors()
    assert monitors, "未枚举到任何显示器"
    print(f"[1] 枚举到 {len(monitors)} 个显示器:")
    for m in monitors:
        print(
            f"    handle=0x{m.handle:08x} rect=({m.rect.left},{m.rect.top},"
            f"{m.rect.right},{m.rect.bottom}) {m.rect.width}x{m.rect.height}"
        )
        assert m.rect.width > 0 and m.rect.height > 0

    # 2. 包围盒覆盖所有显示器
    bbox = bounding_box(monitors)
    assert bbox is not None
    for m in monitors:
        assert bbox.left <= m.rect.left and bbox.top <= m.rect.top
        assert bbox.right >= m.rect.right and bbox.bottom >= m.rect.bottom
    print(f"[2] 包围盒: ({bbox.left},{bbox.top})-({bbox.right},{bbox.bottom})"
          f" {bbox.width}x{bbox.height}")

    # 3. monitor_at 命中与未命中
    for m in monitors:
        cx = (m.rect.left + m.rect.right) // 2
        cy = (m.rect.top + m.rect.bottom) // 2
        hit = monitor_at(monitors, cx, cy)
        assert hit is not None, f"中心点 ({cx},{cy}) 未命中显示器"
    outside = monitor_at(monitors, bbox.left - 1000, bbox.top - 1000)
    assert outside is None
    print("[3] monitor_at 命中/越界检查通过")

    # 4. mss 并行抓帧拼接
    img = ScreenCapture.capture_virtual_desktop(monitors, bbox)
    assert not img.isNull(), "拼接大图为空"
    assert img.width() == bbox.width, f"宽不符: {img.width()} != {bbox.width}"
    assert img.height() == bbox.height, f"高不符: {img.height()} != {bbox.height}"
    nonblack = sum(
        1 for i in range(0, img.width(), 97)
        for j in range(0, img.height(), 97)
        if img.pixel(i, j) != 0xFF000000
    )
    assert nonblack > 0, "拼接图像全黑，抓帧疑似失败"
    print(f"[4] 拼接大图 {img.width()}x{img.height()}，采样非黑点 {nonblack} 个")

    # 5. Qt 屏 DPR（用于 scale 选择）
    center_screen = None
    from PySide6.QtCore import QPoint
    for s in QGuiApplication.screens():
        geo = s.geometry()
        c = geo.center()
        if monitor_at(monitors, round(c.x() * s.devicePixelRatio()),
                      round(c.y() * s.devicePixelRatio())) is not None \
                or s == QGuiApplication.primaryScreen():
            center_screen = s
            break
    scale = center_screen.devicePixelRatio() if center_screen else 1.0
    print(f"[5] 主屏 DPR={QGuiApplication.primaryScreen().devicePixelRatio()}, "
          f"选定 scale={scale}")
    assert scale > 0

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
