# test/t_magnifier_settings_text.py
"""放大镜设置子框回归测试：
1. 「全屏」为图标切换按钮（attr="screen"、可勾选），tooltip 说明两种模式行为；
2. 勾选联动 host.set_magnifier_outside(True/False)。
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication, QWidget

from pixocr.ui.widgets.edit_tool_settings_bar import MagnifierSettingsBar


class _StubHost(QWidget):
    """最小宿主协议：仅提供 MagnifierSettingsBar 依赖的接口。"""

    is_child_bars_local = False

    def __init__(self):
        super().__init__()
        self._magnifier_outside = False
        self.set_magnifier_calls: list[bool] = []

    def host_widget(self) -> QWidget:
        return self

    def install_event_filter(self, target) -> None:
        # 宿主统一走自定义过滤：Qt 事件过滤器挂到自身即可（冒烟测试无需真实路由）
        self.installEventFilter(target)

    def placement_bounds(self):
        from PySide6.QtCore import QRect
        return QRect(0, 0, 1920, 1080)

    @property
    def magnifier_outside(self) -> bool:
        return self._magnifier_outside

    def set_magnifier_outside(self, checked: bool) -> None:
        self._magnifier_outside = checked
        self.set_magnifier_calls.append(checked)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    host = _StubHost()
    bar = MagnifierSettingsBar(host, parent_to_host=True)
    bar.show()
    app.processEvents()

    btn = bar.btn_outside
    assert btn is not None, "全屏切换按钮未创建"
    assert btn.isCheckable(), "全屏应为可勾选的图标切换按钮"
    assert btn.property("attr") == "screen", "QSS 属性 attr 应为 screen"
    assert not btn.text(), "图标切换按钮不应有文字"
    assert not btn.isChecked(), "默认应为未选中（贴图内）"
    # 方案A 状态直述：提示随切换动态更新
    assert "仅贴图" in btn.toolTip() and "全屏" not in btn.toolTip(), (
        f"关态提示应为「仅贴图」：{btn.toolTip()}"
    )

    btn.setChecked(True)
    app.processEvents()
    assert host.set_magnifier_calls == [True], f"勾选未联动：{host.set_magnifier_calls}"
    assert host.magnifier_outside is True
    assert "全屏" in btn.toolTip(), f"开态提示应为「全屏」：{btn.toolTip()}"

    btn.setChecked(False)
    app.processEvents()
    assert host.set_magnifier_calls == [True, False]
    assert "仅贴图" in btn.toolTip(), f"关态提示应恢复「仅贴图」：{btn.toolTip()}"

    bar.hide()
    print("放大镜设置子框文案测试全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
