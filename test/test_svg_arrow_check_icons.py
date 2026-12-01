# test/test_svg_arrow_check_icons.py
"""端到端验证：arrow_*.svg / check.svg 在 QSS 中能正常渲染。

覆盖 white（深色主题）与 black（浅色主题）两组箭头，以及勾选框白勾。
运行：
    python test/test_svg_arrow_check_icons.py
"""
import os
import sys
import unittest

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QSpinBox,
)

from pixocr import resources_rc  # noqa: E402,F401  注册 Qt 资源
from pixocr.ui.styles import dark, light  # noqa: E402

_DARK = dark.STYLES["settings_dialog"]
_LIGHT = light.STYLES["settings_dialog"]


def _app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv)


def _opaque(widget, rect) -> int:
    """统计控件截图中指定区域内非背景像素数量"""
    img = QImage(widget.size(), QImage.Format_RGBA8888)
    img.fill(Qt.transparent)
    widget.render(img)
    img = img.convertToFormat(QImage.Format_ARGB32)
    bg = widget.palette().window().color().name()
    n = 0
    for y in range(rect.top(), min(rect.bottom(), img.height())):
        for x in range(rect.left(), min(rect.right(), img.width())):
            c = img.pixelColor(x, y)
            if c.alpha() > 40 and c.name() != bg:
                n += 1
    return n


class SvgIconRenderTest(unittest.TestCase):
    def setUp(self):
        self.app = _app()

    def test_resources_exist(self):
        from PySide6.QtCore import QFile

        for path in (
            ":/resources/icon/white/arrow_up.svg",
            ":/resources/icon/white/arrow_down.svg",
            ":/resources/icon/white/check.svg",
            ":/resources/icon/black/arrow_up.svg",
            ":/resources/icon/black/arrow_down.svg",
        ):
            self.assertTrue(QFile.exists(path), f"资源缺失: {path}")

    def test_old_png_removed(self):
        from PySide6.QtCore import QFile

        for path in (
            ":/resources/icon/white/arrow_up.png",
            ":/resources/icon/white/arrow_down.png",
            ":/resources/icon/white/check.png",
            ":/resources/icon/black/arrow_up.png",
            ":/resources/icon/black/arrow_down.png",
        ):
            self.assertFalse(QFile.exists(path), f"旧 PNG 仍在资源中: {path}")

    def _combo_arrow(self, qss):
        box = QComboBox()
        box.addItems(["a", "b"])
        box.setStyleSheet(qss)
        box.resize(180, 28)
        box.show()
        # 下拉箭头区域（右侧 30px）
        w, h = box.width(), box.height()
        return _opaque(box, box.rect().adjusted(w - 26, h // 2 - 5, w - 6, h // 2 + 5))

    def _spin_arrows(self, qss):
        spin = QSpinBox()
        spin.setStyleSheet(qss)
        spin.resize(120, 28)
        spin.show()
        w, h = spin.width(), spin.height()
        up = _opaque(spin, spin.rect().adjusted(w - 24, 1, w, h // 2))
        down = _opaque(spin, spin.rect().adjusted(w - 24, h // 2, w, h - 1))
        return up, down

    def _checkbox(self, qss):
        cb = QCheckBox("选项")
        cb.setChecked(True)
        cb.setStyleSheet(qss)
        cb.resize(120, 28)
        cb.show()
        return _opaque(cb, cb.rect().adjusted(0, 0, 22, 22))

    def test_dark_icons_visible(self):
        self.assertGreater(self._combo_arrow(_DARK), 15, "深色主题下拉箭头未渲染")
        up, down = self._spin_arrows(_DARK)
        self.assertGreater(up, 8, "深色主题 SpinBox 上箭头未渲染")
        self.assertGreater(down, 8, "深色主题 SpinBox 下箭头未渲染")
        self.assertGreater(self._checkbox(_DARK), 20, "深色主题复选框勾未渲染")

    def test_light_icons_visible(self):
        self.assertGreater(self._combo_arrow(_LIGHT), 15, "浅色主题下拉箭头未渲染")
        up, down = self._spin_arrows(_LIGHT)
        self.assertGreater(up, 8, "浅色主题 SpinBox 上箭头未渲染")
        self.assertGreater(down, 8, "浅色主题 SpinBox 下箭头未渲染")
        self.assertGreater(self._checkbox(_LIGHT), 20, "浅色主题复选框勾未渲染")

    def test_screenshot_bar_styles_still_parse(self):
        """整套 QSS（含 border-image svg）能被 Qt 接受"""
        for mod in (dark, light):
            for name, qss in mod.STYLES.items():
                w = QComboBox()
                w.setStyleSheet(qss)
                w.resize(200, 30)
                w.show()
                img = QImage(w.size(), QImage.Format_ARGB32)
                img.fill(Qt.transparent)
                w.render(img)
                w.deleteLater()
                self.assertGreater(img.width(), 0, f"{name} 渲染失败")


if __name__ == "__main__":
    unittest.main(verbosity=2)
