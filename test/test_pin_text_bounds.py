# test/test_pin_text_bounds.py
"""贴图态文字编辑框边界回归测试：
内容区原点（阴影边距）应成为文字框移动/创建的钳制基准——
既不进入阴影区，也不距图像边缘差一个边距宽度。截图态行为不变。
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QPixmap, QMouseEvent, QFontMetrics, QFont, QPointingDevice

from pixocr.utils.config import AppConfig
from pixocr.core.editing.tools.editor import DrawTool
from pixocr.ui.pin_window import PinWindow


_DEVICE = QPointingDevice.primaryPointingDevice()


def _mouse_event(etype, local: QPoint, button=Qt.LeftButton):
    return QMouseEvent(etype, QPointF(local), QPointF(local),
                       button, button, Qt.NoModifier, _DEVICE)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # ── 贴图态 ────────────────────────────────
    pm = QPixmap(200, 150)
    pm.fill()
    win = PinWindow(pm, pos=QPoint(100, 100), config=AppConfig())
    m = PinWindow.SHADOW_SIZE
    ctrl = win.edit_ctrl
    try:
        ctrl.enter_edit_mode()
        ctrl.set_tool(DrawTool.TEXT)

        # 1. 新建文本：画布点击 (5,20) → 视图位置 = 原点+点击×缩放；
        #    y 向因上移字高越界被钳制回原点（验证钳制路径）
        ctrl.on_mouse_press(QPoint(5, 20))
        tm = ctrl.text_mgr
        assert len(tm._items) == 1, "文本框未创建"
        item = tm._items[0]
        ascent = QFontMetrics(QFont(tm.font_family, tm.font_size)).ascent()
        exp_x = m + 5
        exp_y = max(m, m + 20 - ascent - 5)
        assert item.x() >= m, f"新建 x={item.x()} 落入阴影区"
        assert item.x() == exp_x, f"新建 x={item.x()} != {exp_x}"
        assert item.y() == exp_y, f"新建 y={item.y()} != {exp_y}（y 钳制未生效）"
        print(f"[1] 新建文本位置 ({item.x()},{item.y()}) 在内容区内且 y 钳制生效")

        # 2. 拖拽边界：直接驱动处理器，向左上拖出屏幕 → 钳在内容区左上
        item._set_editing(True)
        item.mousePressEvent(_mouse_event(QEvent.MouseButtonPress, QPoint(2, 2)))
        assert getattr(item, "_dragging", False), "拖拽未启动"
        item.mouseMoveEvent(_mouse_event(
            QEvent.MouseMove, QPoint(2, 2)))
        # globalPosition 相同 → 无位移；改用大位移事件
        ev_far_left = QMouseEvent(
            QEvent.MouseMove, QPointF(2, 2), QPointF(-99999, -99999),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier, _DEVICE)
        item.mouseMoveEvent(ev_far_left)
        assert item.x() == m and item.y() == m, \
            f"左上钳制失败: ({item.x()},{item.y()}) != ({m},{m})"
        print(f"[2] 左上拖拽钳制 ({item.x()},{item.y()}) == 内容区原点")

        # 3. 向右下拖出 → 右/下缘贴齐图像边缘（不再差一个边距宽度）
        bw, bh = item.width(), item.height()
        max_x = m + round(win.canvas_size().width() * win.edit_zoom()) - bw
        max_y = m + round(win.canvas_size().height() * win.edit_zoom()) - bh
        ev_far_right = QMouseEvent(
            QEvent.MouseMove, QPointF(2, 2), QPointF(99999, 99999),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier, _DEVICE)
        item.mouseMoveEvent(ev_far_right)
        assert item.x() == max_x and item.y() == max_y, \
            f"右下钳制失败: ({item.x()},{item.y()}) != ({max_x},{max_y})"
        print(f"[3] 右下拖拽钳制 ({item.x()},{item.y()}) == 图像右下缘")

        item.mouseReleaseEvent(_mouse_event(
            QEvent.MouseButtonRelease, QPoint(2, 2)))

        # 4. 提交后 shape 记录画布坐标；重建控件仍落在内容区内
        item.focus_editor()  # 进入编辑态以写入文本
        item._editor.setPlainText("测试")
        tm.commit_input()
        shapes = [s for s in ctrl.shapes if s.get("tool") == DrawTool.TEXT]
        assert shapes, "提交后未生成 TEXT shape"
        sp = shapes[-1]
        assert sp["rect"].left() >= 0 and sp["rect"].top() >= 0
        tm.sync_all_widgets()
        it2 = tm._widget_by_shape.get(id(sp))
        assert it2 is not None and it2.x() >= m and it2.y() >= m, \
            f"重建控件越界 ({it2.x()},{it2.y()})"
        print(f"[4] shape 画布坐标 {sp['rect'].topLeft()}，重建控件 "
              f"({it2.x()},{it2.y()}) 在内容区内")
        print("[PIN] 贴图态全部通过")

        # 清理贴图部分，避免影响后续 overlay 检查
        ctrl.text_mgr.clear_widgets()
    finally:
        win.edit_ctrl.text_mgr.clear_widgets()

    del win

    # ── 截图态回归：origin=(0,0)，新建位置与旧逻辑一致 ──
    from pixocr.core.capture.monitors import enum_monitors, bounding_box
    from pixocr.core.capture import ScreenCapture
    from pixocr.ui.overlay import ScreenshotOverlay

    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    scale = ScreenCapture.pick_desktop_scale(bbox)
    image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
    ov = ScreenshotOverlay(AppConfig(), image, bbox, scale, monitors)
    try:
        ov.selection.start_select(QPoint(50, 50))
        ov.selection.update_select(QPoint(450, 350))
        ov.selection.finish_select()
        octrl = ov.edit_ctrl
        octrl.enter_edit_mode()
        octrl.set_tool(DrawTool.TEXT)
        fm_ascent = QFontMetrics(
            QFont(octrl.text_mgr.font_family, octrl.text_mgr.font_size)).ascent()
        octrl.on_mouse_press(QPoint(30, 40))
        items = octrl.text_mgr._items
        assert len(items) == 1
        assert items[0].x() == 30, f"截图态新建 x={items[0].x()} != 30"
        assert items[0].y() == 40 - fm_ascent - 5, \
            f"截图态新建 y={items[0].y()} 异常"
        print(f"[OVERLAY] 截图态回归通过 新建位置 "
              f"({items[0].x()},{items[0].y()})")
        octrl.text_mgr.clear_widgets()
    finally:
        ov.edit_ctrl.text_mgr.clear_widgets()
        ov.close()

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
