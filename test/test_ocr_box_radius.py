# test/test_ocr_box_radius.py
"""验证左侧 OCR 文本框 QFrame#ocrBox 圆角是否生效（离屏渲染检查四角像素）。

模拟真实结构：translucent 顶层窗口 → 布局边距 → QFrame#ocrBox（内含 FixedTextEdit）。
圆角生效时，box 四角外侧像素应为完全透明；中心应为白色。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QVBoxLayout,
)

from pixocr.ui.ocr_dialog import FixedTextEdit, LEFT_CONTENT_W
from pixocr.ui.styles import style

app = QApplication(sys.argv)

win = QWidget()
win.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
win.setAttribute(Qt.WA_TranslucentBackground)
win.setStyleSheet(style.get_component("ocr_dialog"))
outer = QVBoxLayout(win)
outer.setContentsMargins(8, 8, 8, 8)

box = QFrame()
box.setObjectName("ocrBox")
lay = QVBoxLayout(box)
lay.setContentsMargins(0, 0, 0, 0)
lay.setSpacing(0)
edit = FixedTextEdit("测试文本", lines=5)
edit.setObjectName("ocrEdit")
vp = edit.viewport()
vp.setPalette(QPalette(Qt.transparent))
vp.setAutoFillBackground(False)
lay.addWidget(edit)
outer.addWidget(box)

win.setFixedSize(LEFT_CONTENT_W + 16, 260)
win.show()
app.processEvents()

img = win.grab().toImage()
cx, cy = img.width() // 2, img.height() // 2


def probe(x, y):
    c = img.pixelColor(x, y)
    return f"{c.name()} a={c.alpha()}"


print("center(白):", probe(cx, cy))
print("box TL(0,0):", probe(8, 8))
print("box TL(0,0)外:", probe(2, 2))
print("box TR:", probe(img.width() - 9, 8))
print("box BL:", probe(8, img.height() - 9))
print("box BR:", probe(img.width() - 9, img.height() - 9))

center = img.pixelColor(cx, cy)
assert center.name() == "#ffffff", "中心应为白色"

tl = img.pixelColor(8, 8)
tr = img.pixelColor(img.width() - 9, 8)
bl = img.pixelColor(8, img.height() - 9)
br = img.pixelColor(img.width() - 9, img.height() - 9)
square = [n for n, c in zip(("TL", "TR", "BL", "BR"), (tl, tr, bl, br))
          if c.name() == "#ffffff" and c.alpha() == 255]
if square:
    print("FAIL: 圆角未生效（角上仍为不透明白色）->", square)
    sys.exit(1)
print("PASS: 圆角已生效")
