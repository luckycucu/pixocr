# test/test_ocr_settings_page.py
"""OcrPage「框选样式」设置冒烟测试：
- 默认加载：颜色 #4096ff / 宽度 2 / 启用智能选框未勾选
- 控件改值 → 配置即时写回 + changed 信号广播
- 恢复默认值 → 全部回退默认
"""
import sys
import os
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor

# 页面构建/重置会写配置，重定向到临时目录避免污染真实 ~/.pixocr/config.json
from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

from pixocr.ui.settings.ocr_page import OcrPage


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    cfg = AppConfig()
    page = OcrPage(cfg)

    # ── 1. 默认加载 ──
    assert page.check_smart_select.isChecked() is False, "智能选框默认应未勾选"
    assert page.check_magnifier.isChecked() is False, "放大镜默认应未勾选"
    assert page.spin_select_width.value() == 2, "宽度默认 2"
    assert page.color_select.color.name().lower() == "#4096ff", "颜色默认 #4096ff"
    print("[1] 默认加载正确")

    # ── 2. 控件改值 → 配置写回 + changed 广播 ──
    fired = []
    page.changed.connect(lambda: fired.append(1))

    page.check_smart_select.setChecked(True)
    assert cfg.ocr_smart_select_enabled is True, "勾选未写回配置"

    page.check_magnifier.setChecked(True)
    assert cfg.ocr_magnifier_enabled is True, "放大镜勾选未写回配置"

    page.spin_select_width.setValue(5)
    assert cfg.ocr_select_width == 5, "宽度未写回配置"

    page.color_select.set_color(QColor("#123456"))
    assert cfg.ocr_select_color.name().lower() == "#123456", "颜色未写回配置"

    assert len(fired) == 4, f"changed 信号次数 {len(fired)} != 4"
    print("[2] 控件改值即时写回配置并广播 changed")

    # ── 3. 恢复默认值 ──
    page._on_reset()
    assert "ocr/smart_select_enabled" not in cfg._data, "重置后键应删除回退默认"
    assert "ocr/magnifier_enabled" not in cfg._data
    assert "ocr/select_color" not in cfg._data
    assert "ocr/select_width" not in cfg._data
    assert page.check_smart_select.isChecked() is False
    assert page.check_magnifier.isChecked() is False
    assert page.spin_select_width.value() == 2
    assert page.color_select.color.name().lower() == "#4096ff"
    print("[3] 恢复默认值生效")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
