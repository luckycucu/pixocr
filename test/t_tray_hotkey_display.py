# test/t_tray_hotkey_display.py
"""回归验证：托盘右键菜单快捷键实时显示（OCR/区域截图/全屏截图/剪贴板记录右侧显示快捷键）。

验证点：
1. set_hotkey_displays 后四项菜单 action 的 shortcutDisplayString 实时更新；
2. 显示为空（未设置快捷键）时不显示任何内容；
3. 仅展示不注册按键：action.shortcut() 保持为空，避免与 pynput 全局热键重复触发；
4. retranslate() 重建菜单后显示串按存储值重新应用（语言切换场景）；
5. 重建菜单后四项 action 的触发信号连接保持有效；
6. set_hotkey_displays 同步刷新托盘提示（tooltip 含区域截图快捷键）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication


def display_of(tray) -> dict:
    """读取托盘菜单四项 action 的快捷键显示串（文本 '\\t' 右侧）"""
    acts = {
        "screenshot": tray._act_shot,
        "fullscreen": tray._act_full,
        "ocr": tray._act_ocr,
        "clipboard": tray._act_clipboard,
    }
    return {k: a.text().split("\t", 1)[1] if "\t" in a.text() else ""
            for k, a in acts.items()}


def main() -> int:
    app = QApplication([])
    from pixocr.ui.tray import TrayIcon

    problems = []
    tray = TrayIcon()

    # ── 1. 设置快捷键显示 → 菜单项右侧实时显示 ──
    tray.set_hotkey_displays("F2", "F3", "F4", "Alt+V")
    got = display_of(tray)
    if got != {"screenshot": "F2", "fullscreen": "F3", "ocr": "F4",
               "clipboard": "Alt+V"}:
        problems.append(f"快捷键显示不正确: {got}")

    # ── 3. 仅展示：不注册按键（避免与全局热键重复触发） ──
    for name, act in (("screenshot", tray._act_shot),
                      ("fullscreen", tray._act_full),
                      ("ocr", tray._act_ocr),
                      ("clipboard", tray._act_clipboard)):
        if not act.shortcut().isEmpty():
            problems.append(f"{name} 注册了快捷键，可能与全局热键重复触发")
        if not display_of(tray)[name]:
            problems.append(f"{name} 未设置显示串")

    # ── 2. 快捷键变更 → 立即刷新；未设置（空串）→ 不显示 ──
    tray.set_hotkey_displays("Ctrl+Alt+A", "", "F8", "Ctrl+Shift+V")
    got = display_of(tray)
    if got != {"screenshot": "Ctrl+Alt+A", "fullscreen": "", "ocr": "F8",
               "clipboard": "Ctrl+Shift+V"}:
        problems.append(f"变更后快捷键显示不正确: {got}")

    # ── 6. 托盘提示同步刷新（OCR 为核心动作，tooltip 显示 OCR 热键） ──
    if "F8" not in tray.toolTip() or "识别" not in tray.toolTip():
        problems.append(f"tooltip 未同步OCR快捷键: {tray.toolTip()!r}")

    # ── 4. retranslate 重建菜单 → 显示串按存储值重新应用 ──
    tray.retranslate()
    got = display_of(tray)
    if got != {"screenshot": "Ctrl+Alt+A", "fullscreen": "", "ocr": "F8",
               "clipboard": "Ctrl+Shift+V"}:
        problems.append(f"retranslate 后快捷键显示丢失: {got}")

    # ── 5. 重建菜单后触发信号连接保持有效 ──
    fired = []
    tray.screenshot_requested.connect(lambda: fired.append("shot"))
    tray.fullscreen_requested.connect(lambda: fired.append("full"))
    tray.ocr_requested.connect(lambda: fired.append("ocr"))
    tray.clipboard_requested.connect(lambda: fired.append("clipboard"))
    tray._act_shot.trigger()
    tray._act_full.trigger()
    tray._act_ocr.trigger()
    tray._act_clipboard.trigger()
    if fired != ["shot", "full", "ocr", "clipboard"]:
        problems.append(f"重建菜单后触发信号断开: {fired}")

    # ── 空白输入归一化为空显示（clipboard 参数缺省时同样置空） ──
    tray.set_hotkey_displays("  ", None, "F4")
    got = display_of(tray)
    if got != {"screenshot": "", "fullscreen": "", "ocr": "F4",
               "clipboard": ""}:
        problems.append(f"空白/None 输入未归一化: {got}")

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
