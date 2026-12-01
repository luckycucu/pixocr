# test/test_ocr_model_menu.py
"""OCR 窗口「模型选项」菜单测试：
- 按钮位于「重新识别」右侧，识别期间禁用、结束后恢复；
- 菜单列出已下载模型（名称排序），当前模型打勾，无已下载时显示禁用提示；
- 选择其他模型 → 发射 model_selected → 窗口写配置键 ocr/model 并重新识别；
  选择当前模型不重复识别。

识别线程以 FakeWorker（仅 sleep）替换，不加载真实 OCR 引擎；
配置与模型目录均在临时目录，不触碰真实用户目录。
"""
import os
import sys
import tempfile
import time

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication([])
app.setApplicationName("PixOCR")

from pixocr.ui.styles import style
style.set_active("light")

# 配置/模型目录重定向到临时目录（须在使用前设置）
from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_cfg_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")
os.environ["OXOCR_MODEL_DIR"] = tempfile.mkdtemp(prefix="pixocr_test_models_")

from pixocr.core.ocr.model_registry import model_files
from pixocr.ui.ocr.left_panel import LeftPanel
import pixocr.ui.ocr_dialog as m
from pixocr.ui.ocr_dialog import OcrToolWindow
from oxocr.config import OcrConfig
from oxocr.types import Box, Document, Elapse, OcrResult, TextBlock, TextItem


def _fake_install(name: str):
    """在临时模型目录写入空文件，模拟「已下载」状态（仅校验文件存在性）。"""
    model_dir = os.environ["OXOCR_MODEL_DIR"]
    for rel in model_files(name):
        path = os.path.join(model_dir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x")


def make_pixmap(w=80, h=40):
    pm = QPixmap(w, h)
    pm.fill(0xFFFFFFFF)
    return pm


def make_result(text="hello"):
    """构造最小可用的 oxocr OcrResult（无 _post，as_text 直接拼 blocks 文本）。"""
    block = TextBlock(kind="paragraph", lines=[], text=text)
    item = TextItem(text=text, score=0.9, box=Box.from_rect(0, 0, 1, 1))
    return OcrResult(items=[item], document=Document(size=(1, 1), blocks=[block]),
                     image_size=(1, 1), model="fake",
                     elapse=Elapse(total=0.42), config=OcrConfig())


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
        time.sleep(0.3)   # 模拟耗时识别，保持线程存活供手动 emit


m.OcrWorker = FakeWorker


def main() -> int:
    cfg = AppConfig()

    # ── 1. 按钮外观与位置：位于「重新识别」右侧 ──
    panel = LeftPanel(config=cfg)
    btn = panel.model_btn
    assert btn.objectName() == "ocrModelBtn", "按钮 objectName 应为 ocrModelBtn"
    assert btn.toolTip() == "模型选项"
    assert btn.width() == 24 and btn.height() == 22
    row = panel._action_row.layout()
    assert row.indexOf(panel.retry_btn) < row.indexOf(btn), \
        "模型选项应在重新识别右侧"
    print("[1] 模型选项按钮位于重新识别右侧")

    # ── 2. 空模型目录：禁用提示项 ──
    menu = panel._build_model_menu()
    acts = menu.actions()
    assert len(acts) == 1 and not acts[0].isEnabled(), \
        "无已下载模型应只显示禁用提示"
    assert acts[0].text() == "暂无已下载模型"
    print("[2] 空模型目录显示禁用提示")

    # ── 3. 已下载模型列表：名称排序 + 当前模型打勾 ──
    _fake_install("ppocrv6_small")
    _fake_install("duguang_ocr_small")
    assert cfg.ocr_model == "ppocrv6_small", "新配置默认模型应为 ppocrv6_small"
    menu = panel._build_model_menu()
    acts = menu.actions()
    assert [a.text() for a in acts] == ["duguang_ocr_small", "ppocrv6_small"], \
        f"菜单应按名称排序列出已下载模型，得到 {[a.text() for a in acts]}"
    checked = [a.text() for a in acts if a.isChecked()]
    assert checked == ["ppocrv6_small"], f"当前模型应打勾，得到 {checked}"
    print("[3] 菜单列出已下载模型且当前项打勾")

    # ── 4. 选择当前模型 → 不发信号；选择其他 → 发射 model_selected ──
    fired = []
    panel.model_selected.connect(lambda name: fired.append(name))
    for act in acts:
        if act.text() == "ppocrv6_small":
            act.trigger()
    assert fired == [], "选择当前模型不应发信号"
    for act in acts:
        if act.text() == "duguang_ocr_small":
            act.trigger()
    assert fired == ["duguang_ocr_small"], f"应发射 model_selected，得到 {fired}"
    print("[4] 选择行为与信号发射正确")

    # ── 5. 窗口级：切换模型写配置并重新识别，按钮随识别状态禁用/恢复 ──
    cfg.ocr_history_dir = os.path.join(AppConfig._dir, "ocr_history")
    cfg.ocr_model = "ppocrv6_small"
    win = OcrToolWindow(make_pixmap(), config=cfg)
    assert len(all_workers) == 1, "窗口创建应自动开始识别"
    assert win._running and not win.left_panel.model_btn.isEnabled(), \
        "识别期间模型选项按钮应禁用"
    all_workers[0].ok.emit(make_result("hello"))
    app.processEvents()
    assert not win._running and win.left_panel.model_btn.isEnabled(), \
        "识别完成后模型选项按钮应恢复"

    win._on_model_selected("duguang_ocr_small")
    assert cfg.ocr_model == "duguang_ocr_small", "切换模型未写配置"
    assert len(all_workers) == 2, "切换模型应触发重新识别"
    assert win._running and not win.left_panel.model_btn.isEnabled()
    all_workers[1].ok.emit(make_result("hello"))
    app.processEvents()
    assert not win._running and win.left_panel.model_btn.isEnabled()
    win.close()
    print("[5] 切换模型写配置并重新识别")

    for w in all_workers:
        w.wait()
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
