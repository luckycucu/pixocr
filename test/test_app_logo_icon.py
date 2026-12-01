# test/test_app_logo_icon.py
"""应用 Logo 图标（resources/icon/logo.svg）接入点回归测试。

验证点：
1. logo.svg 已编译进 Qt 资源，QIcon 可按多种尺寸渲染出非空位图；
2. 托盘 TrayIcon 图标为 Logo（非空且与 app_icon() 同源渲染）；
3. OcrToolWindow 任务栏窗口图标已设置（Qt.Window 任务栏显示来源）；
4. SettingsDialog 标题栏左上角内嵌 Logo 位图；
5. ColorBlockButton / ColorSettingWidget 弹出的 QColorDialog 带窗口图标。

OCR 识别线程打桩跳过，不加载真实引擎；配置读写均在临时目录。
"""
import os
import sys
import tempfile

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QColorDialog, QLabel

app = QApplication([])

# ── 1) 资源加载与多尺寸渲染 ──
from pixocr.ui.app_icon import app_icon, logo_pixmap, LOGO_PATH

icon = app_icon()
assert not icon.isNull(), f"QIcon 加载失败: {LOGO_PATH}"
for size in (16, 24, 32, 64, 256):
    pm = icon.pixmap(size, size)
    assert not pm.isNull(), f"{size}px 渲染为空"
    assert pm.width() == size and pm.height() == size, \
        f"{size}px 渲染尺寸异常: {pm.width()}x{pm.height()}"
assert not logo_pixmap(16).isNull(), "logo_pixmap(16) 渲染为空"
print("[1] Logo 资源加载与多尺寸渲染 OK")

# ── 2) 托盘图标 ──
from pixocr.ui.tray import TrayIcon

tray = TrayIcon()
tray_pm = tray.icon().pixmap(64, 64)
assert not tray_pm.isNull(), "托盘图标为空"
assert tray_pm.toImage() == icon.pixmap(64, 64).toImage(), \
    "托盘图标与 Logo 渲染不一致"
print("[2] 托盘图标为 Logo OK")

# ── 3) OCR 窗口任务栏图标（识别打桩，不启动引擎） ──
_tmp_cfg_dir = tempfile.mkdtemp(prefix="pixocr_test_cfg_")
from pixocr.utils.config import AppConfig
AppConfig._dir = _tmp_cfg_dir
AppConfig._path = os.path.join(_tmp_cfg_dir, "config.json")

from pixocr.ui.styles import style
style.set_active("light")

from pixocr.ui.ocr_dialog import OcrToolWindow
OcrToolWindow.start_recognition = lambda self: None

win = OcrToolWindow(QPixmap(4, 4))
assert not win.windowIcon().isNull(), "OCR 窗口未设置窗口图标"
assert win.windowIcon().pixmap(32, 32).toImage() == icon.pixmap(32, 32).toImage(), \
    "OCR 窗口图标与 Logo 渲染不一致"
win.deleteLater()
print("[3] OCR 窗口任务栏图标 OK")

# ── 4) 设置窗口左上角 Logo ──
from pixocr.ui.settings_dialog import SettingsDialog

dlg = SettingsDialog(AppConfig())
lbl = dlg.findChild(QLabel, "headerIcon")
assert lbl is not None, "未找到 headerIcon"
assert not lbl.pixmap().isNull(), "设置标题栏 Logo 位图为空"
assert lbl.pixmap().width() == 16, f"Logo 尺寸异常: {lbl.pixmap().width()}"
dlg.deleteLater()
print("[4] 设置窗口左上角 Logo OK")

# ── 5) QColorDialog 窗口图标 ──
from pixocr.ui.widgets.color_block_button import ColorBlockButton
from pixocr.ui.widgets.color_setting_widget import ColorSettingWidget

captured = {}
_real_exec = QColorDialog.exec


def _fake_exec(self):
    captured["icon"] = self.windowIcon()
    return QColorDialog.Rejected


QColorDialog.exec = _fake_exec
try:
    btn = ColorBlockButton(dialog_parent=None)
    btn._pick_color()
    assert not captured.get("icon", QIcon()).isNull(), \
        "ColorBlockButton 颜色框无窗口图标"

    w = ColorSettingWidget()
    w._pick_color()
    assert not captured["icon"].isNull(), "ColorSettingWidget 颜色框无窗口图标"
finally:
    QColorDialog.exec = _real_exec
btn.deleteLater()
w.deleteLater()
print("[5] QColorDialog 窗口图标 OK")

print("\n全部通过 ✔")
