# test/t_latex_preview_ui.py
"""LaTeX 公式预览视觉检查（真实识别 + 整窗截图）。

用案例图 examples/latex2img/image-001.png 走真实识别（模型
pix2text_mfr_quantized，需已下载），自动展开「公式预览」面板并抓窗到 build/：
- latex_preview_light.png（浅色主题，公式渲染态）
- latex_preview_dark.png（深色主题）
- latex_preview_error.png（非法公式提示态）
"""
import os
import sys
import tempfile
import time

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build")
os.makedirs(OUT, exist_ok=True)

app = QApplication([])
app.setApplicationName("PixOCR")

from pixocr.ui.styles import style
style.set_active("light")

from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_t_latex_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

from pixocr.ui.ocr_dialog import OcrToolWindow

IMG = os.path.join(ROOT, "examples", "latex2img", "image-001.png")


def grab(win: OcrToolWindow, name: str):
    pm = win.grab()
    pm.save(os.path.join(OUT, name))
    print("saved", name)


def main() -> int:
    cfg = AppConfig()
    cfg.ocr_model = "pix2text_mfr_quantized"
    cfg.ocr_history_dir = os.path.join(AppConfig._dir, "ocr_history")

    win = OcrToolWindow(QPixmap(IMG), config=cfg)
    deadline = time.time() + 180
    while win._running and time.time() < deadline:
        app.processEvents()
        time.sleep(0.05)
    text = win.left_panel.ocr_text.toPlainText().strip()
    assert text, "真实识别结果为空"
    print("识别结果:", text)

    # 展开公式预览（浅色主题）
    win.preview_btn.click()
    app.processEvents()
    grab(win, "latex_preview_light.png")

    # 深色主题（重挂窗口样式表模拟全局换肤）
    style.set_active("dark")
    win.setStyleSheet(style.get_component("ocr_dialog"))
    app.processEvents()
    grab(win, "latex_preview_dark.png")

    # 非法公式提示态
    style.set_active("light")
    win.setStyleSheet(style.get_component("ocr_dialog"))
    win.latex_panel.set_latex(r"\frac{")
    app.processEvents()
    grab(win, "latex_preview_error.png")

    # 展开「原图」面板（标题栏保存按钮与公式面板共用组件的核验）
    win.show_screenshot()
    app.processEvents()
    grab(win, "image_panel_light.png")

    win.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
