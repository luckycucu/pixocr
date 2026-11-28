# test/test_ocr_info_bar.py
"""OCR 信息栏回归测试：底部模型名 + 耗时│分割线│行数字符 布局。

- 模型名固定在信息栏左侧（原耗时位置），取自配置 ocr_model，
  悬浮提示显示注册表中文描述名；切换模型后同步刷新；
- 耗时移到「行数 字符数」左侧，两者之间有竖线分割（ocrInfoSep），
  浅/深主题下分割线在卡片底色上均可见（grab 像素采样）；
- 超长模型 id 中段省略，不挤压右侧耗时/统计。

识别线程以 FakeWorker 替换，不加载真实 OCR 引擎；
配置读写均在临时目录，不触碰真实用户配置。

平台说明：信息栏文字宽度/分割线像素采样依赖真实字体 metrics，
offscreen 平台无字体可用（QFontDatabase 为空），故用 windows 平台
+ WA_DontShowOnScreen 渲染（不上屏，无窗口闪现）。
"""
import os
import sys
import time
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import Qt, QPoint, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFrame

app = QApplication([])

from pixocr.ui.styles import style
style.set_active("light")

from pixocr.core.ocr.model_registry import display_name
import pixocr.ui.ocr_dialog as m
from pixocr.ui.ocr_dialog import OcrToolWindow
from pixocr.ui.ocr.left_panel import LeftPanel
from oxocr.config import OcrConfig
from oxocr.types import Box, Document, Elapse, OcrResult, TextBlock, TextItem

all_workers = []   # 全量记录，退出前逐一 wait，避免线程运行中被销毁


class FakeWorker(QThread):
    ok = Signal(object)
    err = Signal(str)

    def __init__(self, image, params=None, force_pad=False, parent=None):
        super().__init__(parent)
        all_workers.append(self)

    def run(self):
        time.sleep(0.25)   # 模拟耗时识别


m.OcrWorker = FakeWorker


def make_pixmap(w, h, color):
    pm = QPixmap(w, h)
    pm.fill(color)
    return pm


def make_result(text):
    """构造最小可用的 oxocr OcrResult。"""
    block = TextBlock(kind="paragraph", lines=[], text=text)
    item = TextItem(text=text, score=0.9, box=Box.from_rect(0, 0, 1, 1))
    return OcrResult(items=[item], document=Document(size=(1, 1), blocks=[block]),
                     image_size=(1, 1), model="fake",
                     elapse=Elapse(total=0.42), config=OcrConfig())


class CfgStub:
    """窗口所需的最小配置存根：临时历史目录 + 当前模型 id。"""
    # 翻译面板所需的配置属性（面板读取，本测试不触发翻译）
    translate_source_lang = "auto"
    translate_target_lang = "zh"
    translate_providers = []

    def __init__(self, d, model="duguang_ocr_large"):
        self.ocr_history_dir = d
        self.ocr_history_max_entries = 10
        self.ocr_model = model

    def get(self, key, default=None):
        return default

    def set(self, key, value):
        pass


def show_hidden(w):
    """WA_DontShowOnScreen + show：完成布局/polish 但窗口不上屏。"""
    w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.show()
    app.processEvents()
    app.processEvents()


_tmp_hist = tempfile.mkdtemp(prefix="pixocr_test_hist_")
cfg = CfgStub(_tmp_hist)
win = OcrToolWindow(make_pixmap(64, 48, Qt.red), config=cfg)
show_hidden(win)

lp = win.left_panel


def pos(w):
    return w.mapTo(win, QPoint(0, 0))


def pos_in(host, w):
    return w.mapTo(host, QPoint(0, 0))


# ── 1) 模型名在信息栏左侧，取自配置，悬浮提示为中文名 ──
assert lp.model_label.text() == "duguang_ocr_large", \
    f"模型名未显示: {lp.model_label.text()!r}"
assert lp.model_label.toolTip() == "读光 large（均衡）", \
    f"悬浮提示不符: {lp.model_label.toolTip()!r}"
print("[1] 模型名显示与悬浮提示 OK")

# ── 2) 布局：模型名 …… 耗时 │ 行数字符（同一行，耗时在统计左侧） ──
sep = win.findChild(QFrame, "ocrInfoSep")
assert sep is not None, "信息栏应有 ocrInfoSep 分割线"
ml, tl, sl = lp.model_label, lp.time_label, lp.stats_label
ml_r = pos(ml).x() + ml.width()
tl_l, tl_r = pos(tl).x(), pos(tl).x() + tl.width()
sep_l, sep_r = pos(sep).x(), pos(sep).x() + sep.width()
sl_l = pos(sl).x()
assert abs(pos(ml).y() - pos(tl).y()) <= 2, "模型名与耗时应同一行"
assert ml_r < tl_l, "模型名应在耗时左侧"
assert tl_r < sep_l and sep_r < sl_l, "耗时与统计之间应有分割线隔开"
tl_cy = pos(tl).y() + tl.height() / 2
sep_cy = pos(sep).y() + sep.height() / 2
assert abs(tl_cy - sep_cy) <= 2, "分割线应与文字垂直居中"
print("[2] 信息栏布局顺序（模型名…耗时│统计）OK")

# ── 3) 浅色主题：分割线在卡片底色上可见 ──
grab = win.grab().toImage()
dpr = grab.devicePixelRatio()   # 采样坐标按 DPR 换算到设备像素
bg_x = (ml_r + tl_l) // 2           # 拉伸空白区取卡片底色
bg = grab.pixelColor(int(bg_x * dpr), int(tl_cy * dpr)).lightness()
line = min(grab.pixelColor(int((sep_l + sep.width() / 2 + dx) * dpr),
                           int(sep_cy * dpr)).lightness()
           for dx in range(-3, 4))
assert bg - line >= 15, f"浅色主题分割线不可见: 底色{bg} 线{line}"
print(f"[3] 浅色主题分割线可见 OK（底色{bg} 线{line}）")

# ── 4) 识别结果回填：耗时/统计更新，模型名保持 ──
win._worker.ok.emit(make_result("Hello PixOCR"))
app.processEvents()
assert "0.42" in win.time_label.text(), \
    f"耗时未回填: {win.time_label.text()!r}"
assert "字符" in win.stats_label.text(), \
    f"统计未回填: {win.stats_label.text()!r}"
assert win.model_label.text() == "duguang_ocr_large", "结果回填不应影响模型名"
print("[4] 识别结果回填 OK")

# ── 5) 切换模型：模型名/悬浮提示同步刷新，并重开识别 ──
n_workers = len(all_workers)
win._on_model_selected("duguang_ocr_max")
assert cfg.ocr_model == "duguang_ocr_max", "切换模型应写回配置"
assert win.model_label.text() == "duguang_ocr_max", \
    f"模型名未刷新: {win.model_label.text()!r}"
assert win.model_label.toolTip() == "读光 max（效果最好）"
assert len(all_workers) == n_workers + 1, "切换模型应重开识别"
print("[5] 切换模型同步刷新 OK")

win.close()
win._worker = None
app.processEvents()

# ── 6) 深色主题：分割线同样可见 ──
style.set_active("dark")
dwin = OcrToolWindow(make_pixmap(64, 48, Qt.red),
                     config=CfgStub(_tmp_hist, model="ppocrv4_ch_doc_server"))
show_hidden(dwin)
assert dwin.left_panel.model_label.text() == "ppocrv4_ch_doc_server"
dsep = dwin.findChild(QFrame, "ocrInfoSep")
dml, dtl, dsl = (dwin.left_panel.model_label, dwin.left_panel.time_label,
                 dwin.left_panel.stats_label)
dml_r = pos_in(dwin, dml).x() + dml.width()
dtl_l = pos_in(dwin, dtl).x()
dtl_cy = pos_in(dwin, dtl).y() + dtl.height() / 2
dsep_l = pos_in(dwin, dsep).x()
dgrab = dwin.grab().toImage()
ddpr = dgrab.devicePixelRatio()
dbg = dgrab.pixelColor(int((dml_r + dtl_l) // 2 * ddpr),
                       int(dtl_cy * ddpr)).lightness()
dline = max(dgrab.pixelColor(int((dsep_l + dsep.width() / 2 + dx) * ddpr),
                             int(dtl_cy * ddpr)).lightness()
            for dx in range(-3, 4))
assert dline - dbg >= 15, f"深色主题分割线不可见: 底色{dbg} 线{dline}"
assert "#ocrInfoSep" in style.get_component("ocr_dialog"), "深色 QSS 缺少 ocrInfoSep"
dwin.close()
dwin._worker = None
app.processEvents()
print(f"[6] 深色主题分割线可见 OK（底色{dbg} 线{dline}）")

style.set_active("light")

# ── 7) 超长模型 id：中段省略，不挤压布局；未知 id 无悬浮提示 ──
long_id = "ppocrv4_" + "x" * 120
panel = LeftPanel(config=CfgStub(_tmp_hist, model=long_id))
panel.update_model_label()
t = panel.model_label.text()
assert len(t) < len(long_id) and "…" in t, f"超长 id 应中段省略: {t!r}"
assert panel.model_label.toolTip() == "", "未知 id 无中文名，悬浮提示应为空"
print("[7] 超长模型 id 中段省略 OK")

# ── 清理：等待全部 FakeWorker 结束，避免线程运行中被销毁 ──
for wk in all_workers:
    wk.wait(3000)
app.processEvents()

print("\n全部通过")
