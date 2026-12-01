# test/test_size_badge_focus.py
"""选区尺寸徽章编辑态（焦点）回归测试：
- 窗口激活不会自动把焦点发给数字框（不点就不进编辑态）
- 点数字框 → 进入编辑态并全选；点画布/徽章空白 → 退出编辑态并提交输入
- Enter 提交并退出；Esc 回退未提交输入并退出
- 宿主隐藏徽章时不残留编辑态
依赖合成鼠标事件（QTest）走 QApplication::notify，故应用级事件过滤器路径
与真实点击一致；用独立小宿主窗口模拟 NoFocus 遮罩，不抓屏、不弹全屏。
运行：python test/test_size_badge_focus.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication, QWidget, QLabel
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest

from pixocr.ui.widgets.size_badge import SizeBadgeWidget


def _focus(app):
    return app.focusWidget()


def _click(widget, pos=QPoint(10, 10)):
    QTest.mousePress(widget, Qt.LeftButton, Qt.NoModifier, pos)
    QTest.mouseRelease(widget, Qt.LeftButton, Qt.NoModifier, pos)


def _make_host():
    """模拟遮罩：无边框 Tool 顶层窗口 + NoFocus（与 ScreenshotOverlay 一致）。"""
    host = QWidget()
    host.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
    host.resize(420, 300)
    host.setFocusPolicy(Qt.NoFocus)
    badge = SizeBadgeWidget(host)
    badge.set_values(200, 120)
    badge.move(20, 20)
    badge.show()
    host.show()
    host.activateWindow()
    QApplication.processEvents()
    return host, badge


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # ── 1. 窗口激活不抢焦点 ──
    host, badge = _make_host()
    assert host.isActiveWindow(), "前置条件：宿主窗口应已激活"
    assert _focus(app) is None, \
        f"未点击数字框就进入了编辑态：{_focus(app)}"
    print("[1] 窗口激活不自动聚焦 通过")

    # ── 2. 点入编辑 + 点画布空白退出 ──
    _click(badge.w_spin)
    assert _focus(app) is badge.w_spin, f"点击数字框应获得焦点：{_focus(app)}"
    assert badge.w_spin.lineEdit().hasSelectedText(), "点入应全选文本"
    badge.w_spin.lineEdit().setText("300")
    _click(host, QPoint(380, 270))          # 画布空白（NoFocus 区域）
    assert _focus(app) is None, f"点空白后仍持有焦点：{_focus(app)}"
    assert not badge.w_spin.lineEdit().hasSelectedText(), "退出编辑态应清除选区"
    assert badge.w_spin.value() == 300, \
        f"失焦应提交输入，实际 {badge.w_spin.value()}"
    print("[2] 点画布空白退出编辑态并提交 通过")

    # ── 3. 点另一个数字框：焦点平移，旧值提交 ──
    _click(badge.h_spin)
    assert _focus(app) is badge.h_spin, "点另一个数字框应移焦"
    _click(badge.w_spin)
    assert _focus(app) is badge.w_spin, "来回切框应正常移焦"
    assert badge.h_spin.value() == 120, f"移焦后高应保留 120，实际 {badge.h_spin.value()}"
    print("[3] 两框之间移焦 通过")

    # ── 4. Enter 提交并退出；徽章空白同样退出 ──
    badge.w_spin.lineEdit().setText("250")
    QTest.keyClick(badge.w_spin, Qt.Key_Return)
    assert badge.w_spin.value() == 250, "Enter 应提交"
    assert _focus(app) is None, f"Enter 后应退出编辑态：{_focus(app)}"
    sep = badge.findChildren(QLabel)[0]
    _click(badge.h_spin)
    badge.h_spin.lineEdit().setText("180")
    _click(sep, sep.rect().center())                 # 徽章内空白（× 标签）
    assert _focus(app) is None, "点徽章空白也应退出编辑态"
    assert badge.h_spin.value() == 180, "徽章空白点击前应提交输入"
    print("[4] Enter / 徽章空白 退出编辑态 通过")

    # ── 5. Esc 回退未提交输入并退出 ──
    badge.set_values(250, 180)   # 模拟宿主回写（Esc 回退基准）
    _click(badge.w_spin)
    badge.w_spin.lineEdit().setText("999")
    QTest.keyClick(badge.w_spin, Qt.Key_Escape)
    assert badge.w_spin.value() == 250, f"Esc 应回退到 250，实际 {badge.w_spin.value()}"
    assert _focus(app) is None, "Esc 后应退出编辑态"
    print("[5] Esc 回退并退出 通过")

    # ── 6. 宿主隐藏徽章（拖动/拉伸期间）不残留编辑态 ──
    _click(badge.h_spin)
    assert _focus(app) is badge.h_spin
    badge.h_spin.lineEdit().setText("160")
    badge.hide()
    QApplication.processEvents()
    assert _focus(app) is None, "隐藏后不应残留焦点"
    assert badge.h_spin.value() == 160, "隐藏触发失焦，应提交输入"
    badge.show()
    QApplication.processEvents()
    assert _focus(app) is None, "重新显示不应自动进入编辑态"
    print("[6] 隐藏/重显不残留编辑态 通过")

    # ── 7. 切到别的窗口再切回来，不应自动回到编辑态 ──
    badge.set_values(200, 120)
    _click(badge.w_spin)
    other = QWidget()
    other.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
    other.resize(200, 120)
    other.show()
    other.activateWindow()
    QApplication.processEvents()
    host.activateWindow()
    QApplication.processEvents()
    assert _focus(app) is None, f"窗口重新激活不应自动回到编辑态：{_focus(app)}"
    other.close()
    other.deleteLater()

    # 已提交过的编辑态：失活即退出，回到本窗后不残留
    _click(badge.w_spin)
    other2 = QWidget()
    other2.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
    other2.resize(200, 120)
    other2.show()
    other2.activateWindow()
    QApplication.processEvents()
    assert _focus(app) is None, f"窗口失活应退出编辑态：{_focus(app)}"
    other2.close()
    other2.deleteLater()
    print("[7] 窗口失活/重激活不残留编辑态 通过")

    host.close()
    host.deleteLater()
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
