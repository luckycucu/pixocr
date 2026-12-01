# test/t_translate_ui.py
"""翻译 UI 渲染冒烟：设置→翻译 页 + OCR 窗口翻译面板，输出 PNG 供人工检查。

运行：python test/t_translate_ui.py
输出：test/__tmp_translate_ui/*.png
"""
import os
import sys
import time
import tempfile

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication([])

OUT = os.path.join(os.path.dirname(__file__), "__tmp_translate_ui")
os.makedirs(OUT, exist_ok=True)

_tmp_cfg = tempfile.mkdtemp(prefix="pixocr_translate_ui_cfg_")
from pixocr.utils.config import AppConfig
AppConfig._dir = _tmp_cfg
AppConfig._path = os.path.join(_tmp_cfg, "config.json")

from pixocr.ui.styles import style
import pixocr.ui.ocr_dialog as m
from pixocr.ui.ocr_dialog import OcrToolWindow
from pixocr.ui.settings_dialog import SettingsDialog

# ── 伪识别线程：不加载真实 OCR 引擎 ──
all_workers = []


class FakeWorker(QThread):
    ok = Signal(object)
    err = Signal(str)

    def __init__(self, image, params=None, force_pad=False, parent=None):
        super().__init__(parent)
        all_workers.append(self)

    def run(self):
        time.sleep(0.2)


m.OcrWorker = FakeWorker


def grab(widget, name):
    pm = widget.grab()
    path = os.path.join(OUT, name)
    pm.save(path)
    print("saved", path)


def render_theme(theme):
    style.set_active(theme)
    cfg = AppConfig()
    cfg.translate_auto_translate = True  # 截图需覆盖「打开即翻译」的自动请求路径

    # 设置 → 翻译 页
    dlg = SettingsDialog(cfg)
    dlg.list_nav.setCurrentRow(6)  # 翻译页
    app.processEvents()
    grab(dlg, f"settings_{theme}.png")
    dlg.close()
    dlg.deleteLater()

    # OCR 窗口：展开翻译面板并发起真实翻译请求
    pm = QPixmap(64, 48)
    pm.fill(Qt.red)
    win = OcrToolWindow(pm, config=cfg)
    win.left_panel.ocr_text.setPlainText(
        "The quick brown fox jumps over the lazy dog.")
    win.show_translation()
    app.processEvents()
    grab(win, f"ocr_{theme}_loading.png")

    t0 = time.time()
    while win.translation_panel._jobs and time.time() - t0 < 300:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    grab(win, f"ocr_{theme}_result.png")

    import shiboken6
    for w in all_workers:
        if shiboken6.isValid(w) and w.isRunning():
            w.wait(2000)
    win.close()
    win.deleteLater()


render_theme("light")
render_theme("dark")
print("done")
