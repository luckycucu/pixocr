# test/test_capture_page.py
"""CapturePage 十字线默认值与联动冒烟测试：
- 默认加载：启用十字线未勾选（默认不显示十字线），颜色/宽度行随禁用
- 勾选复选框 → 配置写回 True，颜色/宽度行恢复可用
- 配置 reset → 回退默认关闭
"""
import sys
import os
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication

# 页面构建/勾选会写配置，重定向到临时目录避免污染真实 ~/.pixocr/config.json
from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

from pixocr.ui.settings.capture_page import CapturePage

COLOR_KEY = "capture/crosshair_color"
WIDTH_KEY = "capture/crosshair_width"


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    cfg = AppConfig()
    assert cfg.crosshair_enabled is False, "十字线默认应为关闭"

    page = CapturePage(cfg)

    # ── 1. 默认加载：未勾选，颜色/宽度行禁用 ──
    assert page.check_crosshair.isChecked() is False, "十字线复选框默认应未勾选"
    assert not page._color_widgets[COLOR_KEY].isEnabled(), \
        "默认关闭时十字线颜色行应禁用"
    assert not page._width_spins[WIDTH_KEY].isEnabled(), \
        "默认关闭时十字线宽度行应禁用"
    print("[1] 默认加载：未勾选，颜色/宽度行禁用")

    # ── 2. 勾选 → 配置写回 True，颜色/宽度行恢复可用 ──
    page.check_crosshair.setChecked(True)
    assert cfg.crosshair_enabled is True, "勾选未写回配置"
    assert page._color_widgets[COLOR_KEY].isEnabled(), "勾选后颜色行应可用"
    assert page._width_spins[WIDTH_KEY].isEnabled(), "勾选后宽度行应可用"
    print("[2] 勾选联动：配置写回 + 颜色/宽度行可用")

    # ── 3. reset 后回退默认关闭 ──
    cfg.reset(["capture/crosshair_enabled"])
    assert cfg.crosshair_enabled is False, "reset 后应回退默认关闭"
    page2 = CapturePage(cfg)
    assert page2.check_crosshair.isChecked() is False, "重建页面后应未勾选"
    assert not page2._color_widgets[COLOR_KEY].isEnabled(), \
        "重建页面后颜色行应禁用"
    print("[3] reset 回退默认关闭")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
