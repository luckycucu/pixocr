# test/test_ocr_pos_memory.py
"""OCR 窗口位置记忆冒烟测试：默认屏幕居中 / 会话内恢复上次位置 / 失效记录回退"""
import os
import sys

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication, QWidget

app = QApplication([])

import pixocr.ui.ocr_dialog as m


def make_widget(x=0, y=0):
    """绕过 OcrToolWindow.__init__（会启动识别子进程），只测定位逻辑"""
    w = QWidget()
    w.move(x, y)
    w.resize(400, 300)
    w._config = None
    for name in ("_place_on_cursor_screen", "_save_pos"):
        setattr(w, name, getattr(m.OcrToolWindow, name).__get__(w))
    return w


def expected_center(w, geo):
    """与 _place_on_cursor_screen 相同的居中 + 防越界收拢计算"""
    x = geo.x() + (geo.width() - w.width()) // 2
    y = geo.y() + (geo.height() - w.height()) // 2
    x = max(geo.left(), min(x, geo.right() - w.width() + 1))
    y = max(geo.top(), min(y, geo.bottom() - w.height() + 1))
    return x, y


geo = app.primaryScreen().availableGeometry()

# 1) 无记录 → 显示在光标所在屏幕中央
m._LAST_WIN_POS = None
w = make_widget()
w._place_on_cursor_screen()
assert (w.x(), w.y()) == expected_center(w, geo), \
    f"默认应屏幕居中: {(w.x(), w.y())} != {expected_center(w, geo)}"
print("默认屏幕居中 OK:", w.x(), w.y())

# 2) 记录位置后，新实例应直接恢复该位置
w.move(123, 45)
w._save_pos()
assert m._LAST_WIN_POS == [123, 45], "会话记忆应更新"
w2 = make_widget()
w2._place_on_cursor_screen()
assert (w2.x(), w2.y()) == (123, 45), f"应恢复记录位置: {(w2.x(), w2.y())}"
print("恢复记录位置 OK:", w2.x(), w2.y())

# 3) 记录位置不在任何屏幕上（模拟外接屏被拔掉）→ 回退屏幕居中
m._LAST_WIN_POS = [50000, 50000]
w3 = make_widget()
w3._place_on_cursor_screen()
assert (w3.x(), w3.y()) == expected_center(w3, geo), \
    f"失效记录应回退屏幕居中: {(w3.x(), w3.y())}"
print("失效记录回退 OK:", w3.x(), w3.y())

# 4) 有 config 时也不写 config（仅会话内存）


class FakeConfig:
    def __init__(self):
        self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


cfg = FakeConfig()
m._LAST_WIN_POS = None
w4 = make_widget(200, 100)
w4._config = cfg
w4._save_pos()
assert cfg.data == {}, "config 不应被写入"
assert m._LAST_WIN_POS == [200, 100], "会话记忆应更新"
print("仅会话内存、不写 config OK")

m._LAST_WIN_POS = None
print("\n全部通过")
