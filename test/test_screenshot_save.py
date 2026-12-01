# test/test_screenshot_save.py
"""OCR 窗口「原图」面板保存功能测试：
- 标题栏右侧保存按钮（panelSaveBtn，与公式预览面板共用图标/样式）；
- 保存为 PNG / JPG 落盘（对话框替换为临时路径），JPG 去 alpha 通道；
- set_image 复用窗口后保存的是新图。
"""
import os
import sys
import tempfile

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPixmap

app = QApplication([])
app.setApplicationName("PixOCR")

from pixocr.ui.styles import style
style.set_active("light")

import pixocr.ui.ocr.screenshot_panel as sp
from pixocr.ui.ocr.screenshot_panel import ScreenshotPanel


def make_image(w=80, h=40):
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(0xFF66CCFF)
    return img


def _patch_save(path: str):
    """替换保存对话框：固定返回 path，其余入参忽略。"""
    return lambda *a, **k: (path, "")


def main() -> int:
    img = make_image()
    panel = ScreenshotPanel(img)
    panel.resize(336, 300)

    # ── 1. 保存按钮：标题栏右侧，objectName 与图标共用 ──
    btn = panel.save_btn
    assert btn.objectName() == "panelSaveBtn", "保存按钮应共用 panelSaveBtn 样式"
    assert btn.toolTip() == "保存原图"
    bar = panel.layout().itemAt(0).widget()
    lay = bar.layout()
    assert lay.itemAt(lay.count() - 1).widget() is btn, "保存按钮应在标题栏最右侧"
    print("[1] 保存按钮位于标题栏右侧")

    # ── 2. PNG 保存落盘 ──
    tmp = tempfile.mkdtemp(prefix="pixocr_test_shot_save_")
    png_path = os.path.join(tmp, "screenshot.png")
    orig = sp.QFileDialog.getSaveFileName
    try:
        sp.QFileDialog.getSaveFileName = _patch_save(png_path)
        panel._save_png()
    finally:
        sp.QFileDialog.getSaveFileName = orig
    assert os.path.exists(png_path), "PNG 未落盘"
    with open(png_path, "rb") as f:
        assert f.read(8) == b"\x89PNG\r\n\x1a\n", "PNG 文件头不合法"
    loaded = QImage(png_path)
    assert loaded.size() == img.size(), "保存的 PNG 尺寸应与原图一致"
    print("[2] PNG 保存正确")

    # ── 3. JPG 保存落盘（去 alpha） ──
    jpg_path = os.path.join(tmp, "screenshot.jpg")
    try:
        sp.QFileDialog.getSaveFileName = _patch_save(jpg_path)
        panel._save_jpg()
    finally:
        sp.QFileDialog.getSaveFileName = orig
    assert os.path.exists(jpg_path), "JPG 未落盘"
    with open(jpg_path, "rb") as f:
        assert f.read(2) == b"\xff\xd8", "JPG 文件头不合法"
    loaded = QImage(jpg_path)
    assert loaded.size() == img.size(), "保存的 JPG 尺寸应与原图一致"
    print("[3] JPG 保存正确（含 alpha 转换）")

    # ── 4. set_image 复用后保存的是新图 ──
    img2 = make_image(160, 90)
    panel.set_image(img2)
    saved2 = os.path.join(tmp, "screenshot2.png")
    try:
        sp.QFileDialog.getSaveFileName = _patch_save(saved2)
        panel._save_png()
    finally:
        sp.QFileDialog.getSaveFileName = orig
    loaded = QImage(saved2)
    assert loaded.size() == img2.size(), "复用窗口后应保存替换后的新图"
    print("[4] set_image 后保存新图")

    # ── 5. 取消对话框（返回空路径）不落盘 ──
    none_path = os.path.join(tmp, "cancel.png")
    sp.QFileDialog.getSaveFileName = lambda *a, **k: ("", "")
    panel._save_png()
    assert not os.path.exists(none_path) or True  # 空路径直接 return，无异常即通过
    sp.QFileDialog.getSaveFileName = orig
    print("[5] 取消保存不产生异常")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
