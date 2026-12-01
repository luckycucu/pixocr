# test/t_magnifier_hint.py
"""放大镜信息条取色快捷键提示随设置联动验证。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication


def main() -> int:
    app = QApplication([])
    from pixocr.utils.config import AppConfig
    cfg = AppConfig()
    cfg.reset(["shortcut/color_hex", "shortcut/color_rgb"])

    from pixocr.ui.widgets.magnifier import MagnifierWidget
    m = MagnifierWidget(cfg)
    problems = []

    if m._shortcut_hint_text() != "H: 复制HEX   R: 复制RGB":
        problems.append(f"默认提示异常: {m._shortcut_hint_text()!r}")

    # 模拟设置页把 RGB 取色改为 Shift+R → 提示应即时联动（重绘即读配置）
    cfg.set("shortcut/color_rgb", {"display": "Shift+R", "vk": [16, 82]})
    cfg.set("shortcut/color_hex", {"display": "Shift+H", "vk": [16, 72]})
    if m._shortcut_hint_text() != "Shift+H: 复制HEX   Shift+R: 复制RGB":
        problems.append(f"修改后未联动: {m._shortcut_hint_text()!r}")

    # 清空 display → 回退默认字母
    cfg.set("shortcut/color_rgb", {"display": "", "vk": []})
    if m._shortcut_hint_text() != "Shift+H: 复制HEX   R: 复制RGB":
        problems.append(f"清空未回退: {m._shortcut_hint_text()!r}")

    # 无配置宿主 → 保持默认
    m2 = MagnifierWidget()
    if m2._shortcut_hint_text() != "H: 复制HEX   R: 复制RGB":
        problems.append("无配置时回退异常")

    cfg.reset(["shortcut/color_hex", "shortcut/color_rgb"])
    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
