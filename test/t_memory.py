# test/t_memory.py
"""截图/贴图内存回归测试：
程序化执行完整生命周期并采样 Windows 工作集，验证三项指标：

[1] 放大镜取色正确性 + 高频取色无整图级内存churn
    （历史实现每次鼠标移动对整桌面底图 toImage()，~33MB/次）
[2] merge_region 与 merge+裁剪 两步法像素级等价（确认截图路径优化不改变输出）
[3] N 轮「建遮罩 → 选区 → 确认贴图 → 关闭贴图」：
    - 每轮净增长低于阈值（泄漏检测）
    - 全部关闭 + 工作集修剪后接近基线（回收检测）

运行：python test/t_memory.py  （Windows + 真实显示器环境）
"""
import sys
import os
import gc
import ctypes
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPixmap, QColor, QPainter
from PySide6.QtCore import QPoint, QRect, QEvent


# ── 工作集采样 ──────────────────────────────

class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def rss_mb() -> float:
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    k32 = ctypes.windll.kernel32
    h = wintypes.HANDLE(k32.GetCurrentProcess())
    # Win10 2004+ 推荐 K32 前缀；回退 psapi
    fn = getattr(k32, "K32GetProcessMemoryInfo", None)
    if fn is None:
        fn = ctypes.windll.psapi.GetProcessMemoryInfo
    fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
    fn.restype = wintypes.BOOL
    if not fn(h, ctypes.byref(pmc), pmc.cb):
        return -1.0
    return pmc.WorkingSetSize / (1024 * 1024)


def flush(app) -> None:
    """冲掉延迟删除与事件队列，让 WA_DeleteOnClose 的销毁真正落地。"""
    for _ in range(5):
        app.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


# ── 合成桌面大图（模拟 worker 抓帧输出） ─────────────────

def synth_desktop(w: int, h: int) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.fillRect(img.rect(), QColor(40, 60, 90))
    for i in range(0, w, 200):
        p.fillRect(i, 0, 100, h, QColor(90, 110, 140))
    p.end()
    return img


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    from pixocr.utils.config import AppConfig
    from pixocr.core.capture.monitors import enum_monitors, bounding_box
    from pixocr.core.capture.screen import ScreenCapture

    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    assert monitors and bbox is not None
    scale = ScreenCapture.pick_desktop_scale(bbox)
    print(f"虚拟桌面 {bbox.width}x{bbox.height} scale={scale:.3f}")

    config = AppConfig()
    # 测试期间禁止写盘（history_enabled 为只读属性，改打桩 save_history）
    import pixocr.utils.utils as _uu
    _uu.save_history = lambda *a, **k: ""

    # ══ [1] 放大镜取色 ══════════════════════════
    from pixocr.ui.widgets.magnifier import MagnifierWidget

    W, H = bbox.width, bbox.height
    big = QPixmap(W, H)
    big.fill(QColor(200, 30, 30))
    p = QPainter(big)
    p.fillRect(W // 2 - 8, H // 2 - 8, 16, 16, QColor(20, 220, 60))
    p.end()

    mag = MagnifierWidget(config)
    mag._update_color_at(big, W // 2, H // 2)
    c = mag._color
    assert c is not None and (c.red(), c.green(), c.blue()) == (20, 220, 60), \
        f"取色错误: {c}"
    mag._update_color_at(big, 10, 10)
    c = mag._color
    assert c is not None and (c.red(), c.green(), c.blue()) == (200, 30, 30), \
        f"取色错误: {c}"
    # 边界：出界不崩溃、贴边取到颜色
    mag._update_color_at(big, W + 50, 0)
    assert mag._color is None
    mag._update_color_at(big, 0, 0)
    assert mag._color is not None
    print("[1] 取色正确性通过")

    base_rss = rss_mb()
    for i in range(400):
        mag._update_color_at(big, (W // 2 + i) % W, (H // 2 + i) % H)
    churn = rss_mb() - base_rss
    assert churn < 25.0, f"高频取色内存churn异常: {churn:+.1f}MB"
    print(f"[1] 400 次取色 churn {churn:+.1f}MB（阈值 <25MB）")

    del big
    gc.collect()

    # ══ [2] merge_region 与 merge+裁剪 等价 ══════════════
    from pixocr.ui.overlay import ScreenshotOverlay
    from pixocr.core.editing.edit_renderer import EditRenderer
    from pixocr.core.editing.tools.editor import DrawTool, DrawCommand
    from pixocr.core.editing.tools.shape import ShapeDrawer

    image = synth_desktop(W, H)
    ov = ScreenshotOverlay(config, image, bbox, scale, monitors)
    assert not hasattr(ov, "_image"), "overlay 不应再持有亮图 QImage 常驻"

    sel = ov.selection
    sel.start_select(QPoint(120, 90))
    sel.update_select(QPoint(520, 380))
    assert sel.finish_select()

    ctrl = ov.edit_ctrl
    shape = ShapeDrawer.create_shape(
        QPoint(180, 130), QPoint(430, 300), QColor(255, 120, 0), 6,
    )
    shape["tool"] = DrawTool.SHAPE
    ctrl.undo_stack.push(DrawCommand(ctrl, shape))

    region_out = EditRenderer.merge_region(ctrl, ov, sel.rect)
    full_out = EditRenderer.merge(ctrl, ov)
    dpr = full_out.devicePixelRatio()
    phys = QRect(
        round(sel.rect.x() * dpr), round(sel.rect.y() * dpr),
        round(sel.rect.width() * dpr), round(sel.rect.height() * dpr),
    ).intersected(full_out.rect())
    ref = full_out.copy(phys)
    ref.setDevicePixelRatio(dpr)

    assert region_out.size() == ref.size(), \
        f"尺寸不一致 {region_out.size()} vs {ref.size()}"
    im_a = region_out.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    im_b = ref.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    assert im_a == im_b, "merge_region 输出与两步法像素不一致"
    print("[2] merge_region 与 merge+裁剪 像素级一致 "
          f"({region_out.width()}x{region_out.height()} @dpr={dpr:.2f})")

    del region_out, full_out, ref, im_a, im_b

    # ══ [3] 生命周期循环（泄漏 / 回收） ══════════════════
    from shiboken6 import isValid
    from pixocr.utils.utils import trim_working_set

    CYCLES = 5
    baseline = rss_mb()
    print(f"[3] 基线工作集 {baseline:.1f}MB，开始 {CYCLES} 轮截图→贴图→关闭")

    samples = []
    for i in range(CYCLES):
        pins = []

        def on_captured(pm: QPixmap, pos: QPoint):
            from pixocr.ui.pin_window import PinWindow
            win = PinWindow(pm, pos=pos)
            win.show()
            pins.append(win)

        img = synth_desktop(W, H)
        ov = ScreenshotOverlay(config, img, bbox, scale, monitors)
        ov.captured.connect(on_captured)

        sel = ov.selection
        sel.start_select(QPoint(150 + 20 * i, 110))
        sel.update_select(QPoint(650, 470))
        assert sel.finish_select()
        ov.capture_svc.confirm_capture()   # → captured → 建贴图 → 关遮罩

        flush(app)
        assert not isValid(ov), "遮罩应已销毁"
        for win in pins:
            win.close()
        flush(app)
        for win in pins:
            assert not isValid(win), "贴图应已销毁"
        pins.clear()

        after = rss_mb()
        samples.append(after)
        print(f"    第{i + 1}轮后 {after:.1f}MB（较基线 {after - baseline:+.1f}MB）")

    growth_per_cycle = (samples[-1] - baseline) / CYCLES
    peak_delta = max(samples) - baseline
    print(f"[3] 平均每轮净增长 {growth_per_cycle:+.1f}MB，峰值偏移 {peak_delta:+.1f}MB")

    # 回收：释放测试自身引用 → GC → 冲销毁队列 → 工作集修剪
    ov = None
    pins = None
    del img, image
    gc.collect()
    flush(app)
    trim_working_set()
    final = rss_mb()
    rebound = final - baseline
    print(f"[3] 关闭+修剪后 {final:.1f}MB（较基线 {rebound:+.1f}MB）")

    ok = True
    if growth_per_cycle > 45.0:
        print(f"[FAIL] 每轮净增长 {growth_per_cycle:.1f}MB > 45MB（存在泄漏）")
        ok = False
    else:
        warn = "（警告）" if growth_per_cycle > 15.0 else ""
        print(f"[PASS]{warn} 泄漏检测通过")
    if rebound > 120.0:
        print(f"[FAIL] 回收后仍高于基线 {rebound:.1f}MB > 120MB")
        ok = False
    else:
        print("[PASS] 回收检测通过")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
