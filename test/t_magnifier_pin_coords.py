# test/t_magnifier_pin_coords.py
"""贴图态编辑栏放大镜「贴图内」模式坐标显示验证。

贴图内放大：坐标条显示贴图底图物理像素坐标（贴图左上角为 (0,0)），
与贴图窗口所在屏幕位置、滚轮缩放比例无关；全屏模式保持全局坐标不变。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication


def make_pixmap(w: int, h: int, dpr: float = 1.0) -> QPixmap:
    pm = QPixmap(w, h)
    pm.fill(QColor(255, 0, 0))
    pm.setDevicePixelRatio(dpr)
    return pm


def main() -> int:
    app = QApplication([])
    from pixocr.core.magnifier.magnifier_controller import MagnifierController
    from pixocr.ui.widgets.magnifier import MagnifierWidget

    problems = []

    mag = MagnifierWidget()
    ctrl = MagnifierController(mag, QRect(0, 0, 3000, 2000))

    # ── 贴图内：scale=1, dpr=1 → 坐标 = 贴图内物理像素，原点为贴图左上角 ──
    pm = make_pixmap(40, 30)
    tl = QPoint(500, 400)
    ctrl.set_edit_region(pm, tl, 1.0)
    ctrl.update_edit_position(tl + QPoint(10, 5), pm, tl, 1.0)
    if mag._pos_text != "(10,5)":
        problems.append(f"scale=1 坐标异常: {mag._pos_text!r} != '(10,5)'")
    if mag._sample_xy != (10, 5):
        problems.append(f"scale=1 采样点异常: {mag._sample_xy!r}")
    if not mag._color_text:
        problems.append("贴图内模式未取到颜色")

    # ── 贴图内：窗口缩放 scale=2 → 全局偏移 20px = 贴图内 10px ──
    ctrl.update_edit_position(tl + QPoint(20, 10), pm, tl, 2.0)
    if mag._pos_text != "(10,5)":
        problems.append(f"scale=2 坐标异常: {mag._pos_text!r} != '(10,5)'")

    # ── 贴图内：底图 dpr=2（物理 40x30，逻辑 20x15）→ 显示物理像素 ──
    pm2 = make_pixmap(40, 30, dpr=2.0)
    ctrl.update_edit_position(tl + QPoint(10, 5), pm2, tl, 1.0)
    if mag._pos_text != "(20,10)":
        problems.append(f"dpr=2 坐标异常: {mag._pos_text!r} != '(20,10)'")

    # ── 右下边缘（逻辑 20x15 的最后一个包含点）→ 物理 (38,28) ──
    ctrl.update_edit_position(tl + QPoint(19, 14), pm2, tl, 1.0)
    if mag._pos_text != "(38,28)":
        problems.append(f"边缘坐标异常: {mag._pos_text!r} != '(38,28)'")

    # ── 鼠标移出编辑区 → 放大镜隐藏 ──
    mag.show()
    ctrl.update_edit_position(tl + QPoint(100, 100), pm, tl, 1.0)
    if mag.isVisible():
        problems.append("移出编辑区未隐藏放大镜")

    # ── set_edit_region：可见矩形 = 画布逻辑尺寸 × 缩放（跟随钳制用） ──
    ctrl.set_edit_region(pm, tl, 2.0)
    if mag._screen_geo != QRect(tl, QSize(80, 60)):
        problems.append(f"编辑区矩形异常: {mag._screen_geo!r}")

    # ── 全屏模式（传统路径）不变：显示全局坐标 ──
    ctrl.restore_to_screen()
    ctrl.update_screen_position(QPoint(123, 77), pm)
    if mag._pos_text != "(123,77)":
        problems.append(f"全屏模式坐标异常: {mag._pos_text!r} != '(123,77)'")
    if mag._sample_xy is not None:
        problems.append("全屏模式不应使用直传采样点")

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
