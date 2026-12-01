# test/test_overlay_multiscreen.py
"""跨屏遮罩集成冒烟测试：
构造 ScreenshotOverlay（真实抓帧数据）→ 几何/坐标换算 → 离屏渲染 → 选区裁剪输出。
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint, QRect

from pixocr.utils.config import AppConfig
from pixocr.core.capture import ScreenCapture
from pixocr.core.capture.monitors import enum_monitors, bounding_box


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. 抓取虚拟桌面（与 main.py 后台线程相同的调用链）
    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    assert monitors and bbox is not None
    scale = ScreenCapture.pick_desktop_scale(bbox)
    image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
    assert not image.isNull()
    print(f"[1] 桌面大图 {image.width()}x{image.height()} scale={scale:.3f}")

    config = AppConfig()
    from pixocr.ui.overlay import ScreenshotOverlay
    ov = ScreenshotOverlay(config, image, bbox, scale, monitors)

    # 2. 窗口几何 = 包围盒 / 缩放系数
    geo = ov.desktop_geo()
    assert ov.width() == geo.width() and ov.height() == geo.height()
    assert geo.width() > 0 and geo.height() > 0
    print(f"[2] 覆盖窗几何 ({geo.x()},{geo.y()}) {geo.width()}x{geo.height()}")

    # 3. 坐标换算往返一致性（本地 → 物理 → 本地，允许 ±1px 舍入）
    for lx, ly in [(0, 0), (geo.width() - 1, geo.height() - 1),
                   (geo.width() // 2, geo.height() // 3),
                   (17, 409)]:
        px, py = ov.local_to_physical(QPoint(lx, ly))
        back = ov.phys_rect_to_local(QRect(px, py, 1, 1)).topLeft()
        assert abs(back.x() - lx) <= 1 and abs(back.y() - ly) <= 1, \
            f"往返失败 ({lx},{ly}) -> ({px},{py}) -> ({back.x()},{back.y()})"
        assert bbox.left <= px < bbox.right and bbox.top <= py < bbox.bottom
    print("[3] 坐标往返一致（±1px）")

    # 4. 物理矩形 → 本地：显示器矩形映射后应覆盖对应屏幕区域且不出界
    m0 = monitors[0]
    local_m0 = ov.phys_rect_to_local(
        QRect(m0.rect.left, m0.rect.top, m0.rect.width, m0.rect.height))
    assert local_m0.isValid() and not local_m0.isNull()
    print(f"[4] 显示器0 映射本地 {local_m0}")

    # 5. 离屏渲染（触发 paintEvent / SelectionRenderer / 预烘焙暗图）
    pm = ov.grab()
    assert not pm.isNull(), "离屏渲染失败"
    dpr = pm.devicePixelRatio() or 1.0
    assert round(pm.width() / dpr) == ov.width()
    print(f"[5] 离屏渲染 {pm.width()}x{pm.height()} dpr={dpr:.2f}")

    # 6. 选区状态 + 裁剪输出尺寸（物理像素）
    sel = ov.selection
    a, b = QPoint(30, 25), QPoint(230, 165)
    sel.start_select(a)
    sel.update_select(b)
    assert sel.finish_select(), "选区无效"
    out = ov.capture_svc.crop_selection()
    assert not out.isNull()
    exp_w, exp_h = round(200 * scale), round(140 * scale)
    got_w, got_h = out.width(), out.height()
    assert abs(got_w - exp_w) <= 2 and abs(got_h - exp_h) <= 2, \
        f"裁剪尺寸 {got_w}x{got_h} != 预期≈{exp_w}x{exp_h}"
    print(f"[6] 选区裁剪 {got_w}x{got_h}（物理像素，dpr={out.devicePixelRatio():.3f}）")

    # 7. 编辑画布 = 整桌面，视图坐标 == 画布坐标
    cs = ov.canvas_size()
    assert cs.width() == ov.width() and cs.height() == ov.height()
    assert ov.edit_ctrl.edit_pixmap.devicePixelRatio() == scale
    print(f"[7] 编辑画布 {cs.width()}x{cs.height()} dpr={scale:.3f}")

    # 8. 智能框选悬停检测代码路径（不假设结果）
    ov._update_pending(QPoint(cs.width() // 2, cs.height() // 2))
    ov.selection.reset()
    print("[8] _update_pending 执行无异常")

    # 9. native_to_qt_global 模型自洽：反解可还原物理点（±1px）。
    # 注：Qt 的 mapToGlobal 状态依赖（离屏/在线行为不同），不作比对基准；
    # 定位正确性由 test_magnifier_multiscreen.py 真实光标端到端验证。
    checked = 0
    s = scale
    for m in monitors:
        for fx, fy in [(0.1, 0.1), (0.5, 0.5), (0.9, 0.9)]:
            px_c = m.rect.left + int(m.rect.width * fx)
            py_c = m.rect.top + int(m.rect.height * fy)
            g = ov.native_to_qt_global(px_c, py_c)
            # 前向模型还原：g 落在所属屏表矩形内，且 (g-origin)*S+origin == P
            mon = min(
                monitors,
                key=lambda mm: (abs(g.x() - (mm.rect.left + mm.rect.width // 2))
                                + abs(g.y() - (mm.rect.top + mm.rect.height // 2))),
            )
            nx = mon.rect.left + round((g.x() - mon.rect.left) * s)
            ny = mon.rect.top + round((g.y() - mon.rect.top) * s)
            assert abs(nx - px_c) <= 1 and abs(ny - py_c) <= 1, \
                f"模型不自洽 屏({m.rect.left},{m.rect.top}): ({px_c},{py_c})->{g}->({nx},{ny})"
            checked += 1
    assert checked >= len(monitors)
    print(f"[9] native/Qt全局 反解模型自洽（{checked} 点，±1px）")

    # 10. 初始提示文字居中于主屏：_hint_rect == 物理原点(0,0)显示器的本地矩形
    prim = next((m for m in monitors
                 if m.rect.left == 0 and m.rect.top == 0), None)
    if prim is not None:
        expect = ov.phys_rect_to_local(
            QRect(prim.rect.left, prim.rect.top,
                  prim.rect.width, prim.rect.height))
        assert ov._hint_rect == expect, \
            f"_hint_rect {ov._hint_rect} != 主屏本地矩形 {expect}"
        full_c = QPoint(ov.width() // 2, ov.height() // 2)
        print(f"[10] 提示区=主屏本地 {ov._hint_rect} "
              f"（画布中心 {full_c.x()},{full_c.y()} 不再用于提示）")
    else:
        print("[10] 无主屏（跳过）")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
