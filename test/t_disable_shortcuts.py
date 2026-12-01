# test/t_disable_shortcuts.py
"""回归验证：托盘「禁用快捷键」总开关（勾选后所有快捷键不生效）。

验证点：
1. 配置默认值 False（默认取消勾选），注册表默认启用；
2. 禁用前：窗口内快捷键经宿主直达 / 应用级分发器两条路径均正常触发；
3. 禁用后：注册表不命中、分发器不消费按键（放大镜 M 键无效），
   滚轮快捷键（含空修饰键的缩放）一律不命中；
4. 恢复后：快捷键重新生效；
5. 托盘菜单：勾选项默认未选中，用户点击回发信号，
   set_shortcuts_disabled 同步勾选态但不回发信号（无环路）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QKeyEvent
from PySide6.QtCore import Qt, QPoint


def key_event(key: Qt.Key) -> QKeyEvent:
    text = chr(key.value) if Qt.Key_A <= key <= Qt.Key_Z else ""
    return QKeyEvent(QKeyEvent.KeyPress, key,
                     Qt.KeyboardModifier.NoModifier, text)


def main() -> int:
    app = QApplication([])
    from pixocr.core.hotkey import (
        HostShortcutDispatcher, ShortcutRegistry, spec_wheel_matches,
    )
    from pixocr.ui.tray import TrayIcon
    from pixocr.ui.pin_window import PinWindow
    from pixocr.utils.config import AppConfig

    problems = []

    # ── 默认状态：未禁用 ──
    cfg = AppConfig()
    cfg.reset(["hotkey/disabled"])
    if cfg.shortcuts_disabled:
        problems.append("hotkey/disabled 默认值应为 False")
    if ShortcutRegistry.is_disabled():
        problems.append("注册表默认应为启用状态")

    # ── 禁用前：快捷键正常触发 ──
    cfg.set("edit/magnifier", {"display": "M", "vk": [77]})
    pm = QPixmap(200, 150)
    pm.fill(Qt.red)
    win = PinWindow(pm, pos=QPoint(10, 10), opacity=100, config=cfg)
    win.show()
    app.processEvents()
    win._enter_edit()
    app.processEvents()

    dispatcher = HostShortcutDispatcher()
    app.installEventFilter(dispatcher)
    btn = next(iter(win.edit_bar_mgr.tool_buttons.values()))

    if not app.notify(btn, key_event(Qt.Key_M)):
        problems.append("禁用前分发器未消费 M 键")
    if not win.edit_ctrl.edit_magnifier_on:
        problems.append("禁用前 M 键未开启放大镜")
    app.notify(btn, key_event(Qt.Key_M))   # 复位：关闭放大镜

    if not spec_wheel_matches({"vk": [18]}, Qt.AltModifier, need_modifier=True):
        problems.append("禁用前 Alt+滚轮（透明度）应命中")

    # ── 禁用：所有窗口内快捷键不生效 ──
    ShortcutRegistry.set_disabled(True)
    if dispatcher.eventFilter(btn, key_event(Qt.Key_M)) is not False:
        problems.append("禁用后分发器仍消费了 M 键")
    app.notify(btn, key_event(Qt.Key_M))
    if win.edit_ctrl.edit_magnifier_on:
        problems.append("禁用后 M 键仍开启了放大镜")
    if ShortcutRegistry.match_window(PinWindow, key_event(Qt.Key_M), win) is not None:
        problems.append("禁用后注册表仍命中快捷键")
    if spec_wheel_matches({"vk": [18]}, Qt.AltModifier, need_modifier=True):
        problems.append("禁用后 Alt+滚轮（透明度）仍命中")
    if spec_wheel_matches({"vk": []}, Qt.NoModifier):
        problems.append("禁用后滚轮缩放（空快捷键=直接生效）仍命中")

    # ── 恢复：快捷键重新生效 ──
    ShortcutRegistry.set_disabled(False)
    if not app.notify(btn, key_event(Qt.Key_M)):
        problems.append("恢复后分发器未消费 M 键")
    if not win.edit_ctrl.edit_magnifier_on:
        problems.append("恢复后 M 键未开启放大镜")

    # ── 托盘菜单：勾选项状态与信号 ──
    tray = TrayIcon()
    act = tray._act_disable_shortcuts
    if act is None or act not in tray.contextMenu().actions():
        problems.append("托盘菜单缺少「禁用快捷键」勾选项")
    else:
        if not act.isCheckable():
            problems.append("「禁用快捷键」应为可勾选")
        if act.isChecked():
            problems.append("「禁用快捷键」默认应未勾选")
        fired = []
        tray.shortcuts_disabled_changed.connect(fired.append)
        act.setChecked(True)                 # 模拟用户点击勾选
        if fired != [True]:
            problems.append(f"勾选未回发信号: {fired}")
        tray.set_shortcuts_disabled(False)   # 代码同步：不回发
        if fired != [True]:
            problems.append("set_shortcuts_disabled 回发了信号（环路）")
        if act.isChecked():
            problems.append("set_shortcuts_disabled(False) 未同步勾选态")
        tray.set_shortcuts_disabled(True)
        if not act.isChecked():
            problems.append("set_shortcuts_disabled(True) 未同步勾选态")

    win.close()
    ShortcutRegistry.set_disabled(False)
    cfg.reset(["hotkey/disabled", "edit/magnifier"])

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
