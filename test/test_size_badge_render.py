# test/test_size_badge_render.py
"""选区尺寸徽章「数字可见性」渲染回归测试。

背景：QWindows11Style 下被 QSS 修饰的 QAbstractSpinBox 在截图遮罩窗口
（无边框置顶 Tool 全屏窗）内只绘制边框/背景与光标，文字字形不渲染
（历史 bug：左上角 宽×高 徽章数字空白，见 widgets/size_badge.py 的
_PixelEdit 实现说明）。此类问题在控件自身 grab() 的离屏路径上不出现、
也无法在普通窗口形态复现，必须对真实遮罩窗口抓屏判定。

判定方式：QScreen.grabWindow(遮罩窗口 winId) 取窗口内容（物理像素），
按 mapTo(窗口)×窗口 DPR 定位两个数字框区域，统计文字笔画像素数；
注意 QImage.pixel() 返回打包 ARGB 值，须用 pixelColor().lightness()。

另含 _PixelEdit 数值 API（QSpinBox 兼容语义）单元检查：
setValue/interpretText/stepBy/方向键/滚轮。
运行：python test/test_size_badge_render.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QPointF, QTimer
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest


def stroke_count(pm, rect) -> int:
    """统计 pixmap 中 rect（窗口相对逻辑坐标）内的文字笔画像素数。

    区域向内收缩 4 物理像素：避开圆角框外角混入的深色背景像素
    （深色主题/遮罩底色下会被误计为笔画）。
    """
    img = pm.toImage()
    n = 0
    top, bottom = rect.top() + 4, rect.bottom() - 3
    left, right = rect.left() + 4, rect.right() - 3
    for y in range(max(0, top), min(img.height(), bottom + 1)):
        for x in range(max(0, left), min(img.width(), right + 1)):
            if img.pixelColor(x, y).lightness() < 110:
                n += 1
    return n


def widget_rect(widget, window) -> "QRect-like":
    """控件在窗口内容物理像素中的矩形（mapTo × 窗口 DPR）。"""
    dpr = window.devicePixelRatioF()
    lp = widget.mapTo(window, QPoint(0, 0))
    from PySide6.QtCore import QRect
    return QRect(
        round(lp.x() * dpr), round(lp.y() * dpr),
        round(widget.width() * dpr), round(widget.height() * dpr),
    )


def unit_checks(app) -> None:
    """_PixelEdit 数值语义（QSpinBox 兼容子集）。"""
    from pixocr.ui.widgets.size_badge import _PixelEdit

    edit = _PixelEdit()
    got: list[int] = []
    edit.valueChanged.connect(got.append)
    assert edit.value() == 1 and edit.text() == "1"
    # setValue：钳制 + 信号 + 显示同步；blockSignals 屏蔽信号
    edit.setValue(522)
    assert edit.value() == 522 and edit.text() == "522" and got[-1] == 522
    edit.blockSignals(True)
    edit.setValue(777)
    assert got[-1] == 522 and edit.text() == "777", "blockSignals 应屏蔽信号但同步显示"
    edit.blockSignals(False)
    edit.setValue(777)  # 同值重写不发信号
    assert got[-1] == 522
    # interpretText：合法值提交
    edit.setText("300")
    edit.interpretText()
    assert edit.value() == 300 and got[-1] == 300
    # interpretText：中间态 "0"/非数字 → 回退显示不发信号
    edit.setText("0")
    edit.interpretText()
    assert edit.value() == 300 and edit.text() == "300", "低于下界应回退"
    edit.setText("abc")
    edit.interpretText()
    assert edit.value() == 300, "非法文本应回退"
    # interpretText：越上界钳到最大值（QSpinBox 语义）
    edit.setText("12345678")
    edit.interpretText()
    assert edit.value() == 999999 and got[-1] == 999999
    # stepBy：方向键/滚轮共用，越界钳制
    edit.setValue(2)
    edit.stepBy(-5)
    assert edit.value() == 1, "步进应钳到下界"
    QTest.keyClick(edit, Qt.Key_Up)
    assert edit.value() == 2 and got[-1] == 2, "方向键应步进"
    QTest.keyClick(edit, Qt.Key_Down, Qt.ShiftModifier)
    assert edit.value() == 1 or edit.value() == 2  # Shift 下大步（2-10 → 钳回 1）
    assert edit.value() == 1
    # 滚轮：向上 +1
    wheel = QWheelEvent(
        QPointF(edit.rect().center()), QPointF(edit.rect().center()),
        QPoint(0, 0), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
        Qt.ScrollBegin, False,
    )
    edit.setValue(5)
    edit.wheelEvent(wheel)
    assert edit.value() == 6, "滚轮向上应 +1"
    # Esc 信号
    escs: list[bool] = []
    edit.escaped.connect(lambda: escs.append(True))
    QTest.keyClick(edit, Qt.Key_Escape)
    assert escs, "Esc 应发 escaped 信号"
    print("[1] _PixelEdit 数值 API（钳制/回退/步进/信号） 通过")


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    from pixocr.ui.styles import style
    style.set_active("light")

    unit_checks(app)

    # ── 真实遮罩内渲染判定 ──
    from pixocr.utils.config import AppConfig
    from pixocr.core.capture import ScreenCapture
    from pixocr.core.capture.monitors import enum_monitors, bounding_box
    from pixocr.ui.overlay import ScreenshotOverlay

    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    scale = ScreenCapture.pick_desktop_scale(bbox)
    image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
    ov = ScreenshotOverlay(AppConfig(), image, bbox, scale, monitors)
    ov.show()
    ov.raise_()

    sel = ov.selection
    sel.start_select(QPoint(300, 300))
    sel.update_select(QPoint(700, 500))
    assert sel.finish_select()
    ov._update_size_badge()
    badge = ov._size_badge
    assert badge.isVisibleTo(ov)
    w_val, h_val = badge.w_spin.value(), badge.h_spin.value()
    assert w_val > 9 and h_val > 9, "前置条件：数值应为多位数以便笔画计数"

    result: dict = {}

    def snap():
        scr = ov.window().screen() or app.primaryScreen()
        pm = scr.grabWindow(int(ov.winId()))
        assert not pm.isNull() and pm.width() > 100, "遮罩窗口抓屏失败"
        dpr = ov.devicePixelRatioF()
        # 数字框区域抓取留档（失败时人工核对用，写临时目录不污染仓库）
        import tempfile
        r = widget_rect(badge, ov)
        crop = pm.copy(max(0, r.x() - 12), max(0, r.y() - 12),
                       r.width() + 24, r.height() + 24)
        crop.save(os.path.join(tempfile.gettempdir(), "pixocr_badge_render_last.png"))
        dw = stroke_count(pm, widget_rect(badge.w_spin, ov))
        dh = stroke_count(pm, widget_rect(badge.h_spin, ov))
        result["dark"] = (dw, dh)
        result["dpr"] = dpr
        ov.close()
        app.quit()

    QTimer.singleShot(800, snap)
    app.exec()

    dw, dh = result["dark"]
    print(f"[2] 遮罩内数字笔画像素 w={dw} h={dh}（值 {w_val}×{h_val}，dpr={result['dpr']:.2f}）")
    assert dw > 10, f"宽度数字框内未检测到文字笔画（{dw}），QSS 数字渲染疑似回归"
    assert dh > 10, f"高度数字框内未检测到文字笔画（{dh}），QSS 数字渲染疑似回归"
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
