# test/t_window_shortcuts.py
"""回归验证：贴图编辑态窗口内快捷键（放大镜开关 / H·R 取色）。

背景缺陷：贴图窗口及其 owned 子窗口（编辑栏等）均为 Qt.Tool 窗口，
焦点落在子窗口或宿主失活后，按键不再进入 PinWindow.keyPressEvent，
放大镜快捷键失效；且 H/R 取色从未在贴图窗口注册。

验证点：
1. 应用级 HostShortcutDispatcher 把编辑栏按钮上的按键路由到宿主注册表；
2. 放大镜开关经子窗口按键可开/关，宿主 keyPressEvent 直接分发仍可用；
3. 编辑态 + 放大镜开时 H 复制 HEX、R 复制 RGB 到剪贴板；
4. 焦点在输入控件（文字编辑器/数值框）时不触发快捷键；
5. 截图遮罩与贴图的取色快捷键均已注册。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication, QTextEdit
from PySide6.QtGui import QPixmap, QKeyEvent, QColor
from PySide6.QtCore import Qt, QPoint


def key_event(key: Qt.Key) -> QKeyEvent:
    text = chr(key.value) if Qt.Key_A <= key <= Qt.Key_Z else ""
    return QKeyEvent(QKeyEvent.KeyPress, key,
                     Qt.KeyboardModifier.NoModifier, text)


def main() -> int:
    app = QApplication([])
    from pixocr.core.hotkey import (
        HostShortcutDispatcher, ShortcutRegistry,
    )
    from pixocr.utils.config import AppConfig
    from pixocr.ui.pin_window import PinWindow
    from pixocr.ui import overlay as overlay_mod

    cfg = AppConfig()
    cfg.reset(["edit/magnifier"])
    cfg.set("edit/magnifier", {"display": "M", "vk": [77]})

    problems = []

    # ── 注册表：两宿主均含取色与放大镜快捷键 ──
    reg_classes = ShortcutRegistry.host_classes()
    for cls, label in ((PinWindow, "PinWindow"),
                       (overlay_mod.ScreenshotOverlay, "ScreenshotOverlay")):
        if cls not in reg_classes:
            problems.append(f"{label} 未注册窗口内快捷键")
    pin_keys = [sc.config_key for sc in ShortcutRegistry._window_map[PinWindow]]
    for k in ("edit/magnifier", "shortcut/color_hex", "shortcut/color_rgb"):
        if k not in pin_keys:
            problems.append(f"PinWindow 缺少 {k} 注册")

    # ── 贴图编辑态：经应用级分发器按键 ──
    dispatcher = HostShortcutDispatcher()
    app.installEventFilter(dispatcher)

    pm = QPixmap(200, 150)
    pm.fill(Qt.red)
    win = PinWindow(pm, pos=QPoint(10, 10), opacity=100, config=cfg)
    win.show()
    app.processEvents()

    win._enter_edit()          # 进入编辑模式（含 activateWindow + setFocus）
    app.processEvents()
    if not win.edit_ctrl.editing:
        problems.append("进入编辑模式失败")

    # 焦点模拟落在编辑栏按钮（owned 子窗口）上
    btn = next(iter(win.edit_bar_mgr.tool_buttons.values()))

    def dbg(tag):
        print(f"[{tag}] magnifier_on={win.edit_ctrl.edit_magnifier_on} "
              f"clip={app.clipboard().text()!r}")

    consumed = app.notify(btn, key_event(Qt.Key_M))
    dbg("M1")
    if not consumed:
        problems.append("编辑栏按钮上的 M 键未被分发器消费")
    if not win.edit_ctrl.edit_magnifier_on:
        problems.append("M 键未开启放大镜（子窗口焦点路径失效）")
    if (win.edit_bar_mgr.btn_magnifier is not None
            and not win.edit_bar_mgr.btn_magnifier.isChecked()):
        problems.append("快捷键开后放大镜按钮选中态未同步")

    # 再按一次关闭
    app.notify(btn, key_event(Qt.Key_M))
    dbg("M2")
    if win.edit_ctrl.edit_magnifier_on:
        problems.append("第二次 M 未关闭放大镜")

    # ── H / R 取色（放大镜开启时） ──
    app.notify(btn, key_event(Qt.Key_M))   # 开启放大镜
    dbg("M3")
    win.magnifier._color = QColor("#1A2B3C")
    app.notify(btn, key_event(Qt.Key_H))
    dbg("H")
    got_hex = app.clipboard().text()
    if got_hex != "#1A2B3C":
        problems.append(f"H 复制 HEX 异常: {got_hex!r}")
    app.notify(btn, key_event(Qt.Key_R))
    dbg("R")
    got_rgb = app.clipboard().text()
    if got_rgb != "(26,43,60)":
        problems.append(f"R 复制 RGB 异常: {got_rgb!r}")
    # 关闭放大镜后不应再复制
    app.notify(btn, key_event(Qt.Key_M))
    dbg("M4")
    if win.edit_ctrl.edit_magnifier_on:
        problems.append("M4 未关闭放大镜")
    win.magnifier._color = QColor("#123456")
    before_clip = app.clipboard().text()
    app.notify(btn, key_event(Qt.Key_H))
    dbg("H-after-off")
    if app.clipboard().text() == "#123456":
        problems.append("放大镜关闭后 H 仍触发取色复制")

    # ── 输入控件守卫：焦点在文字编辑器时不触发 ──
    # （编辑器自身会接受按键完成文字输入，属正常行为；断言只看快捷键未触发）
    editor = QTextEdit(win)
    editor.resize(100, 30)
    editor.show()
    before_clip2 = app.clipboard().text()
    before_mag = win.edit_ctrl.edit_magnifier_on
    app.notify(editor, key_event(Qt.Key_H))
    dbg("H-in-editor")
    if (app.clipboard().text() != before_clip2
            or win.edit_ctrl.edit_magnifier_on != before_mag):
        problems.append("输入控件聚焦时按键仍触发了快捷键")

    # ── 宿主 keyPressEvent 直达路径不双重触发 ──
    before = win.edit_ctrl.edit_magnifier_on
    win.keyPressEvent(key_event(Qt.Key_M))
    if win.edit_ctrl.edit_magnifier_on == before:
        problems.append("宿主直达路径失效")

    editor.deleteLater()
    win.close()
    AppConfig().reset(["edit/magnifier"])

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
