# test/test_size_badge.py
"""选区尺寸徽章（框选完成后左上角可编辑 宽×高）回归测试：
- 徽章数值 ↔ 选区物理像素尺寸 双向同步
- 编辑提交：左上角锚定 + 桌面边界/最小选区钳制 + 回写实际值
- 拖动/拉伸/重选期间隐藏，渲染文本标签接管
- 贴顶时徽章转入选区内侧
- Esc 回退未提交输入
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint

from pixocr.utils.config import AppConfig
from pixocr.core.capture import ScreenCapture
from pixocr.core.capture.monitors import enum_monitors, bounding_box
from pixocr.core.selection.selection_state import MIN_SELECTION_SIZE


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # ── 1. 徽章单元：键入提交 / 范围钳制 / Esc 回退 ──
    from pixocr.ui.widgets.size_badge import SizeBadgeWidget
    badge = SizeBadgeWidget()
    got: list[tuple[int, int]] = []
    badge.size_edited.connect(lambda w, h: got.append((w, h)))
    badge.set_values(100, 50)
    assert (badge.w_spin.value(), badge.h_spin.value()) == (100, 50)
    # 模拟键入 320 → interpretText（Enter / 失焦提交路径）
    badge.w_spin.lineEdit().setText("320")
    badge.w_spin.interpretText()
    assert got and got[-1] == (320, 50), got
    # 中间态输入（"0" 不构成合法值）→ interpret 回退旧值，不发信号
    badge.h_spin.lineEdit().setText("0")
    badge.h_spin.interpretText()
    assert badge.h_spin.value() == 50, badge.h_spin.value()
    assert got[-1] == (320, 50), got
    # Esc 回退到最近回写的基准值
    badge.revert()
    assert (badge.w_spin.value(), badge.h_spin.value()) == (100, 50)
    badge.hide()
    print("[1] 徽章单元：键入提交/范围钳制/Esc 回退 通过")

    # ── 2. 集成：真实遮罩 + 框选完成后显示徽章 ──
    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    scale = ScreenCapture.pick_desktop_scale(bbox)
    image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
    assert not image.isNull()
    config = AppConfig()
    from pixocr.ui.overlay import ScreenshotOverlay
    ov = ScreenshotOverlay(config, image, bbox, scale, monitors)
    s = ov._scale
    W, H = ov.width(), ov.height()

    sel = ov.selection
    sel.start_select(QPoint(60, 80))
    sel.update_select(QPoint(260, 230))
    assert sel.finish_select()
    assert not ov._size_badge.isVisibleTo(ov), "框选拖拽期间不应显示徽章"
    ov._update_size_badge()
    bd = ov._size_badge
    assert bd.isVisibleTo(ov)
    assert bd.w_spin.value() == round(sel.rect.width() * s)
    assert bd.h_spin.value() == round(sel.rect.height() * s)
    # 位置：选区上方放得下 → 徽章底缘与选区顶缘留 6px 间距
    assert bd.y() + bd.height() <= sel.rect.top(), \
        f"徽章位置 ({bd.x()},{bd.y()}) 未在选区上方"
    print(f"[2] 显示/数值/上方定位 通过（scale={s:.2f}）")

    # ── 3. 编辑提交：左上角锚定 + 钳制 + 回写实际值 ──
    left, top = sel.rect.left(), sel.rect.top()
    bd.w_spin.lineEdit().setText("500")
    bd.w_spin.interpretText()
    exp_w = min(max(round(500 / s), MIN_SELECTION_SIZE), W - left)
    assert sel.rect.width() == exp_w, \
        f"宽 {sel.rect.width()} != 预期 {exp_w}"
    assert sel.rect.left() == left and sel.rect.top() == top, "左上角应保持锚定"
    assert bd.w_spin.value() == round(sel.rect.width() * s), "应回写实际值"

    # 超宽 → 钳到桌面右边界
    bd.w_spin.lineEdit().setText(str(W * 3))
    bd.w_spin.interpretText()
    assert sel.rect.right() == W - 1, f"右缘 {sel.rect.right()} 应钳到 {W - 1}"
    assert bd.w_spin.value() == round(sel.rect.width() * s)

    # 过小 → 钳到最小选区
    bd.h_spin.lineEdit().setText("1")
    bd.h_spin.interpretText()
    exp_h = min(max(round(1 / s), MIN_SELECTION_SIZE), H - top)
    assert sel.rect.height() == exp_h
    assert bd.h_spin.value() == round(sel.rect.height() * s)
    print("[3] 编辑提交/锚定/边界与最小值钳制/回写 通过")

    # ── 4. 拖动期间隐藏，结束恢复 ──
    sel.begin_move(sel.rect.topLeft())
    ov._update_size_badge()
    assert not ov._size_badge.isVisibleTo(ov), "拖动中应隐藏徽章"
    sel.end_move()
    ov._update_size_badge()
    assert ov._size_badge.isVisibleTo(ov), "拖动结束应恢复徽章"

    sel.begin_resize(2)  # TOP
    ov._update_size_badge()
    assert not ov._size_badge.isVisibleTo(ov), "拉伸中应隐藏徽章"
    sel.end_resize()
    ov._update_size_badge()
    assert ov._size_badge.isVisibleTo(ov), "拉伸结束应恢复徽章"
    print("[4] 拖动/拉伸挂起与恢复 通过")

    # ── 5. 重选隐藏 + 离屏渲染（文本标签路径）不崩溃 ──
    ov._reset_selection()
    assert not ov._size_badge.isVisibleTo(ov)
    sel.start_select(QPoint(30, 25))
    sel.update_select(QPoint(230, 165))
    assert sel.finish_select()
    ov._update_size_badge()
    pm = ov.grab()
    assert not pm.isNull(), "离屏渲染失败"
    print("[5] 重选隐藏 + 离屏渲染 通过")

    # ── 6. 贴顶：徽章转入选区内侧 ──
    ov._reset_selection()
    sel.start_select(QPoint(200, 5))
    sel.update_select(QPoint(400, 105))
    assert sel.finish_select()
    ov._update_size_badge()
    assert ov._size_badge.isVisibleTo(ov)
    assert ov._size_badge.y() == sel.rect.top() + 8, \
        f"贴顶应转入内侧 y={ov._size_badge.y()}"
    pm = ov.grab()
    assert not pm.isNull()
    ov._reset_selection()
    ov.close()
    print("[6] 贴顶内侧翻转 通过")

    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
