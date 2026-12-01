# test/t_clipboard_theme.py
"""验证剪贴板记录窗口跟随外观主题：
1. dark 主题下窗口为深色卡片（mainCard #1A1A1A、卡片 #222222）+ 白色图标；
2. light 主题下恢复白底 + 黑色图标；
3. 常驻实例切主题后调用 apply_theme() 立即生效（模拟 main.py 切主题路径）。
通过 grab() 实渲染采样像素断言，不依赖样式串匹配。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

WIN_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "__tmp_clipboard_theme")


class _FakeStore:
    """最小 store 桩：load/remove 与 ClipboardStore 同签名。"""

    def __init__(self, entries):
        self._entries = list(entries)

    def load(self):
        return list(self._entries)

    def remove(self, text):
        self._entries = [e for e in self._entries if e.get("text") != text]
        return True


def _sample(img, x, y) -> QColor:
    return img.pixelColor(QPoint(x, y)).name().upper()


def _close(actual: str, expected: str, tol: int = 12) -> bool:
    a, e = QColor(actual), QColor(expected)
    return (abs(a.red() - e.red()) <= tol
            and abs(a.green() - e.green()) <= tol
            and abs(a.blue() - e.blue()) <= tol)


def _card_of(win):
    from pixocr.ui.ocr.base import HistoryCard
    cards = win._scroll.widget().findChildren(HistoryCard)
    return cards[0] if cards else None


def main() -> int:
    app = QApplication([])
    import pixocr.resources_rc  # noqa: F401
    from pixocr.ui.styles import style
    from pixocr.ui.clipboard_window import ClipboardWindow

    os.makedirs(WIN_OUT, exist_ok=True)
    store = _FakeStore([
        {"time": "12:00", "text": "第一条剪贴板记录 hello"},
        {"time": "12:01", "text": "second entry world"},
    ])
    problems = []

    # ── dark 主题：窗口应为深色 ──
    style.set_active("dark")
    win = ClipboardWindow(store=store)
    win.reload()
    win.show()
    app.processEvents()

    img = win.grab().toImage()
    img.save(os.path.join(WIN_OUT, "dark.png"))

    # mainCard 底色：列表底部空白区（stretch 区域）
    c = _sample(img, win.width() - 30, win.height() - 40)
    if not _close(c, "#1A1A1A"):
        problems.append(f"dark mainCard 底色异常: {c} (期望 #1A1A1A)")
    # 卡片底色：首张卡片底部空白角
    card = _card_of(win)
    if card is None:
        problems.append("dark 主题下未找到历史卡片")
    else:
        pt = card.mapTo(win, QPoint(card.width() - 10, card.height() - 6))
        c = _sample(img, pt.x(), pt.y())
        if not _close(c, "#222222"):
            problems.append(f"dark 卡片底色异常: {c} (期望 #222222)")
    # 图标：深色主题用白色图标
    if "/white/ocr_min.svg" not in win.styleSheet():
        problems.append("dark 样式未使用白色最小化图标")

    # ── 切 light（模拟 main.py：style.set_active + win.apply_theme）──
    style.set_active("light")
    win.apply_theme()
    app.processEvents()

    img = win.grab().toImage()
    img.save(os.path.join(WIN_OUT, "light.png"))

    c = _sample(img, win.width() - 30, win.height() - 40)
    if not _close(c, "#FFFFFF"):
        problems.append(f"light mainCard 底色异常: {c} (期望 #FFFFFF)")
    if card is not None:
        pt = card.mapTo(win, QPoint(card.width() - 10, card.height() - 6))
        c = _sample(img, pt.x(), pt.y())
        if not _close(c, "#F7F8FA"):
            problems.append(f"light 卡片底色异常: {c} (期望 #F7F8FA)")
    if "/black/ocr_min.svg" not in win.styleSheet():
        problems.append("light 样式未使用黑色最小化图标")

    win.close()

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
