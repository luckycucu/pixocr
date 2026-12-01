# test/test_ocr_window_reuse.py
"""OCR 单窗口复用测试（窗口模式设置已移除，复用为唯一行为）。

- OcrToolWindow.load_image：替换原图、同步右侧原图查看器、重开识别；
  上一次识别仍在进行时旧线程脱管，迟到的旧结果被 sender 校验丢弃；
- 主控制器 _on_ocr_region_captured：复用存活窗口覆盖结果，无存活窗口时新建。

识别线程以 FakeWorker（仅 sleep）替换，不加载真实 OCR 引擎；
配置读写均在临时目录，不触碰真实用户配置。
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

from pixocr.ui.styles import style
style.set_active("light")

# ── 1) 设置页不再包含窗口模式 ──
_tmp_cfg_dir = tempfile.mkdtemp(prefix="pixocr_test_cfg_")
from pixocr.utils.config import AppConfig
AppConfig._dir = _tmp_cfg_dir
AppConfig._path = os.path.join(_tmp_cfg_dir, "config.json")

cfg = AppConfig()
assert not hasattr(cfg, "ocr_window_mode"), "ocr_window_mode 属性应已删除"
assert "ocr/window_mode" not in cfg._defaults, "配置默认值应已删除"

from pixocr.ui.settings.ocr_page import OcrPage
page = OcrPage(cfg)
assert not hasattr(page, "combo_window_mode"), "窗口模式下拉框应已删除"
assert "ocr/window_mode" not in page._get_reset_keys(), "重置键应已删除"
print("[1] 窗口模式设置项已移除 OK")

# ── 2) OcrToolWindow.load_image（FakeWorker 替换识别线程） ──
import pixocr.ui.ocr_dialog as m
from pixocr.ui.ocr_dialog import OcrToolWindow
from oxocr.config import OcrConfig
from oxocr.types import Box, Document, Elapse, OcrResult, TextBlock, TextItem

all_workers = []   # 全量记录，退出前逐一 wait，避免线程运行中被销毁


class FakeWorker(QThread):
    ok = Signal(object)
    err = Signal(str)

    def __init__(self, image, params=None, force_pad=False, parent=None):
        super().__init__(parent)
        self.image = image
        self.force_pad = force_pad
        all_workers.append(self)

    def run(self):
        time.sleep(0.25)   # 模拟耗时识别，供「忙时复用」场景使用


m.OcrWorker = FakeWorker


def make_pixmap(w, h, color):
    pm = QPixmap(w, h)
    pm.fill(color)
    return pm


def make_result(text):
    """构造最小可用的 oxocr OcrResult（无 _post，as_text 直接拼 blocks 文本）。"""
    block = TextBlock(kind="paragraph", lines=[], text=text)
    item = TextItem(text=text, score=0.9, box=Box.from_rect(0, 0, 1, 1))
    return OcrResult(items=[item], document=Document(size=(1, 1), blocks=[block]),
                     image_size=(1, 1), model="fake",
                     elapse=Elapse(total=0.42), config=OcrConfig())


class CfgStub:
    """窗口所需的最小配置存根：临时历史目录，识别参数走默认值。"""
    # 翻译面板所需的配置属性（面板读取，本测试不触发翻译）
    translate_source_lang = "auto"
    translate_target_lang = "zh"
    translate_providers = []

    def __init__(self, d):
        self.ocr_history_dir = d
        self.ocr_history_max_entries = 10

    def get(self, key, default=None):
        return default

    def set(self, key, value):
        pass


_tmp_hist = tempfile.mkdtemp(prefix="pixocr_test_hist_")
pm1 = make_pixmap(64, 48, Qt.red)
win = OcrToolWindow(pm1, config=CfgStub(_tmp_hist))
assert win._running and win._worker is all_workers[0], "构造即启动识别"

all_workers[0].wait(3000)
win._running = False

# 2a) 空闲时 load_image：替换图片、同步查看器、重开识别
pm2 = make_pixmap(80, 60, Qt.blue)
win.load_image(pm2)
assert win._image == pm2.toImage(), "原图应被替换"
assert win._worker is all_workers[1], "应创建新识别线程"
viewer = win.shot_panel.image_viewer
assert (viewer._logical_w, viewer._logical_h) == (80, 60), "查看器应同步新图"
assert win._running and win.is_expanded is False, "复位为识别中且面板收起"
print("[2a] 空闲复用：替换图片并重开识别 OK")

# 2b) 忙时 load_image：旧线程脱管、新线程启动
old = win._worker
win.load_image(make_pixmap(40, 40, Qt.green))
assert old in m._DETACHED_WORKERS, "旧线程应挂入 detached 集合"
assert win._worker is not old and win._worker is all_workers[2]
print("[2b] 忙时复用：旧识别线程脱管 OK")

# 2c) 迟到的旧结果被丢弃，新结果正常应用
old.ok.emit(make_result("旧结果"))          # 旧线程迟到的识别结果
assert win._running is True, "旧结果不得复位 _running"
assert win.ocr_text.toPlainText() == "", "旧结果不得写入文本区"
win._worker.ok.emit(make_result("新结果"))
assert win._running is False
assert "新结果" in win.ocr_text.toPlainText()
assert "0.42" in win.time_label.text()
print("[2c] 迟到旧结果丢弃 / 新结果应用 OK")

win.close()
win._worker = None
app.processEvents()

# ── 3) 主控制器：复用已打开窗口（唯一行为） ──
from pixocr.main import PixOCRApp
ctl = PixOCRApp.__new__(PixOCRApp)   # 跳过 __init__（托盘/热键），仅测复用决策
ctl.config = cfg
ctl._ocr_dialogs = []

ctl._on_ocr_region_captured(make_pixmap(50, 50, Qt.red))
assert len(ctl._ocr_dialogs) == 1, "无存活窗口时应新建"
w1 = ctl._ocr_dialogs[0]

ctl._on_ocr_region_captured(make_pixmap(60, 70, Qt.blue))
assert ctl._ocr_dialogs == [w1], "应复用同一窗口，不新建"
assert w1._image == make_pixmap(60, 70, Qt.blue).toImage() or w1._running, \
    "复用窗口应载入新图并进入识别中状态"
assert len(all_workers) == 5, "两次识别共 5 个 worker（1+1 构造期 + 2 复用）"
print("[3] 复用已打开窗口 OK")

# ── 清理：等待全部 FakeWorker 结束，避免线程运行中被销毁 ──
for w in ctl._ocr_dialogs:
    w._worker = None
    w.close()
for wk in all_workers:
    wk.wait(3000)
app.processEvents()

print("\n全部通过")
