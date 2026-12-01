# test/t_ocr_transition_order.py
"""OCR 模式收尾顺序回归测试：遮罩必须先关闭、后 emit。

背景：_finish_ocr_selection 曾是「先 emit 后 cancel」——ocr_region_captured
直连主控制器（同线程同步槽），构建 OCR 窗口（首次还有 numpy/requests 的
秒级惰性导入）期间全屏遮罩仍冻结在屏幕上，用户卡 2-3s 才看到 OCR 窗口。
本测试守护「裁剪 → 关遮罩 → emit」的顺序不被改回去（与 on_bar_ocr 同序）。

运行：python test/t_ocr_transition_order.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from pixocr.utils.config import AppConfig
from pixocr.core.capture import ScreenCapture
from pixocr.core.capture.monitors import enum_monitors, bounding_box


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    scale = ScreenCapture.pick_desktop_scale(bbox)
    image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
    assert not image.isNull(), "屏幕抓帧失败"

    from pixocr.ui.overlay import ScreenshotOverlay

    def make_overlay() -> ScreenshotOverlay:
        ov = ScreenshotOverlay(AppConfig(), image, bbox, scale, monitors,
                               ocr_mode=True)
        # 真实映射但不显示在屏幕上：isVisible() 才能反映 close() 的效果
        ov.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        ov.show()
        sel = ov.selection
        sel.start_select(QPoint(60, 80))
        sel.update_select(QPoint(260, 230))
        assert sel.finish_select()
        return ov

    # ── 1. 正常路径：先关遮罩（cancel），后 emit，且收到正确的裁剪图 ──
    ov = make_overlay()
    order: list[str] = []
    got: list[QPixmap] = []
    orig_cancel = ov.capture_svc.cancel

    def spy_cancel():
        order.append("cancel")
        orig_cancel()

    ov.capture_svc.cancel = spy_cancel
    ov.ocr_region_captured.connect(
        lambda pm: (order.append("emit"), got.append(pm)))

    assert ov.isVisible(), "WA_DontShowOnScreen 显示后应可见"
    ov._finish_ocr_selection()

    assert order == ["cancel", "emit"], f"顺序错误：{order}（cancel 必须先于 emit）"
    assert len(got) == 1, f"ocr_region_captured 应恰好发出一次，实际 {len(got)}"
    pm = got[0]
    assert not pm.isNull(), "发出的裁剪图不应为空"
    sel_rect = ov.selection.rect
    # crop_selection：设备像素 = 选区×dpr，逻辑尺寸 = 选区
    assert pm.width() == round(sel_rect.width() * scale), \
        f"裁剪图设备宽度 {pm.width()} 应为 {round(sel_rect.width() * scale)}"
    assert round(pm.width() / pm.devicePixelRatio()) == sel_rect.width(), \
        "裁剪图逻辑宽度应与选区一致"
    assert not ov.isVisible(), "emit 之前遮罩必须已关闭"
    ov.deleteLater()
    print("[1] 正常路径：cancel 先于 emit，遮罩已关，裁剪图尺寸正确 通过")

    # ── 2. 空选区路径：裁剪为空时不 emit，但遮罩仍必须关闭 ──
    ov2 = make_overlay()
    order2: list[str] = []
    got2: list[QPixmap] = []
    orig_cancel2 = ov2.capture_svc.cancel
    orig_crop = ov2.capture_svc.crop_selection

    def spy_cancel2():
        order2.append("cancel")
        orig_cancel2()

    def empty_crop():
        order2.append("crop")
        return QPixmap()

    ov2.capture_svc.cancel = spy_cancel2
    ov2.capture_svc.crop_selection = empty_crop
    ov2.ocr_region_captured.connect(got2.append)

    ov2._finish_ocr_selection()

    assert order2 == ["crop", "cancel"], f"顺序错误：{order2}"
    assert not got2, "空裁剪图不应发 ocr_region_captured"
    assert not ov2.isVisible(), "空裁剪时遮罩仍必须关闭"
    ov2.deleteLater()
    print("[2] 空选区路径：不发信号但遮罩仍关闭 通过")

    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
