# test/test_clipboard_title_bar.py
"""剪贴板记录窗口标题栏回归测试：标题移到左侧图标旁。

- 头部布局为「Logo + 标题（同 OCR 窗口顶栏） + 弹性空白 + 置顶/最小化/关闭」，
  标题不再绝对居中而是紧跟左侧 Logo（间距 6px，同 OCR 窗口图标与名称间距）；
- 三枚按钮仍靠右对齐，间距 2px 不变；
- 浅/深主题 grab 渲染标题文字均可见（文字像素采样）。

store 用最小桩，不触碰真实用户配置。

平台说明：标题文字像素采样依赖真实字体渲染，offscreen 平台无字体可用
（QFontDatabase 为空），故用 windows 平台 + WA_DontShowOnScreen 渲染
（不上屏，无窗口闪现）。
"""
import os
import sys

from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton

app = QApplication([])

from pixocr.ui.styles import style

from pixocr.ui.clipboard_window import ClipboardWindow


class _FakeStore:
    """最小 store 桩：load/remove 与 ClipboardStore 同签名。"""

    def __init__(self, entries):
        self._entries = list(entries)

    def load(self):
        return list(self._entries)

    def remove(self, text):
        self._entries = [e for e in self._entries if e.get("text") != text]
        return True


def show_hidden(w):
    """WA_DontShowOnScreen + show：完成布局/polish 但窗口不上屏。"""
    w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.show()
    app.processEvents()
    app.processEvents()


def header_widgets(win):
    """取标题栏三件套：图标标签（16px Logo）、标题标签、右侧按钮。"""
    container = win.findChild(QFrame, "mainCard")
    assert container is not None, "未找到 mainCard 容器"
    icon = title = None
    for lbl in container.findChildren(QLabel):
        if lbl.parentWidget() is not container:
            continue
        if lbl.text():
            title = lbl
        elif not lbl.pixmap().isNull() and lbl.width() == 16:
            icon = lbl
    btns = [win.findChild(QPushButton, n)
            for n in ("ocrPinBtn", "ocrMinBtn", "ocrCloseBtn")]
    return icon, title, btns


def pos_in(win, w):
    return w.mapTo(win, QPoint(0, 0))


def text_pixels(img, host, w, dpr, dark_text):
    """统计部件矩形内文字颜色像素数（浅色主题找深字，深色主题找亮字）。"""
    geo = w.mapTo(host, QPoint(0, 0))
    hit = 0
    for x in range(geo.x(), geo.x() + w.width()):
        for y in range(geo.y(), geo.y() + w.height()):
            l = img.pixelColor(int(x * dpr), int(y * dpr)).lightness()
            if (dark_text and l < 120) or (not dark_text and l > 160):
                hit += 1
    return hit


def check_layout(win, tag):
    icon, title, btns = header_widgets(win)
    assert all(b is not None for b in btns), f"[{tag}] 置顶/最小化/关闭按钮缺失"
    assert icon is not None and title is not None, f"[{tag}] 图标/标题标签缺失"
    assert title.text() == "剪贴板记录", f"[{tag}] 标题文本不符: {title.text()!r}"

    ip, tp = pos_in(win, icon), pos_in(win, title)
    pin, btn_min, close = (pos_in(win, b) for b in btns)

    # 标题紧跟图标右侧（间距 6px），同一行垂直居中
    gap = tp.x() - (ip.x() + icon.width())
    assert abs(gap - 6) <= 2, f"[{tag}] 标题与图标间距应为 6px: {gap}"
    icon_cy = ip.y() + icon.height() / 2
    title_cy = tp.y() + title.height() / 2
    assert abs(icon_cy - title_cy) <= 3, f"[{tag}] 标题应与图标垂直居中"
    # 标题不再居中：应落在窗口左侧 40% 区域内
    title_cx = tp.x() + title.width() / 2
    assert title_cx < win.width() * 0.4, \
        f"[{tag}] 标题应靠左（中心 {title_cx:.0f} / 窗宽 {win.width()}）"

    # 三枚按钮靠右且间距 2px
    assert pin.x() < btn_min.x() < close.x(), f"[{tag}] 按钮顺序应为 置顶→最小化→关闭"
    g1 = btn_min.x() - (pin.x() + btns[0].width())
    g2 = close.x() - (btn_min.x() + btns[1].width())
    assert abs(g1 - 2) <= 1 and abs(g2 - 2) <= 1, \
        f"[{tag}] 按钮间距应为 2px: {g1}/{g2}"
    assert close.x() + btns[2].width() > win.width() - 24, \
        f"[{tag}] 按钮组应贴右缘"
    # 标题与按钮组之间有弹性空白，不重叠
    assert tp.x() + title.width() < pin.x(), f"[{tag}] 标题不应挤压右侧按钮"
    print(f"[{tag}] 布局（Logo+标题靠左，按钮靠右）OK")


def check_title_visible(win, tag, dark_text):
    icon, title, _ = header_widgets(win)
    img = win.grab().toImage()
    dpr = img.devicePixelRatio()
    n = text_pixels(img, win, title, dpr, dark_text)
    assert n > 20, f"[{tag}] 标题文字不可见（命中 {n} 像素）"
    print(f"[{tag}] 标题文字渲染可见 OK（命中 {n} 像素）")


store = _FakeStore([
    {"time": "12:00", "text": "第一条剪贴板记录 hello"},
    {"time": "12:01", "text": "second entry world"},
])

# ── 浅色主题 ──
style.set_active("light")
win = ClipboardWindow(store=store)
win.reload()
show_hidden(win)
check_layout(win, "light")
check_title_visible(win, "light", dark_text=True)
win.close()

# ── 深色主题 ──
style.set_active("dark")
dwin = ClipboardWindow(store=store)
dwin.reload()
show_hidden(dwin)
check_layout(dwin, "dark")
check_title_visible(dwin, "dark", dark_text=False)
dwin.close()
style.set_active("light")

print("\n全部通过")
