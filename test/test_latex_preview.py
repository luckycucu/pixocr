# test/test_latex_preview.py
"""OCR 窗口 LaTeX 公式预览测试：
- core 层：latex_to_svg / svg_to_png_bytes / svg_to_qimage 渲染与错误透传；
- is_latex_model：公式识别模型（语言含 latex）判定；
- LatexPanel：正常渲染 / 空文本 / 非法公式三种状态，SVG 与 PNG 保存落盘；
- LeftPanel：预览按钮位于「历史」左侧，显隐随当前模型（仅公式模型可见）；
- 窗口级：点击预览展开公式面板，识别结果到达时刷新，切换为非公式模型
  时按钮隐藏且面板收起。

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

import pixocr.ui.ocr.latex_panel as lp
import pixocr.ui.ocr_dialog as m
from pixocr.core import latex
from pixocr.core.ocr.model_registry import is_latex_model
from pixocr.ui.ocr.left_panel import LeftPanel
from pixocr.ui.ocr.latex_panel import LatexPanel
from pixocr.ui.ocr_dialog import OcrToolWindow
from oxocr.config import OcrConfig
from oxocr.types import Box, Document, Elapse, OcrResult, TextBlock, TextItem

LATEX = r'c = \pm \sqrt { a ^ { 2 } + b ^ { 2 } }'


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


def _patch_save(path: str):
    """替换保存对话框：固定返回 path，其余入参忽略。"""
    return lambda *a, **k: (path, "")


def main() -> int:
    # ── 1. core：LaTeX → SVG → PNG/QImage ──
    svg = latex.latex_to_svg(LATEX)
    assert svg.startswith("<svg") and "width" in svg, "应输出 ziamath 原生 SVG"
    png = latex.svg_to_png_bytes(svg, scale=2)
    assert png.startswith(b"\x89PNG"), "PNG 导出应为合法 PNG 字节流"
    img = latex.svg_to_qimage(svg, scale=4)
    assert not img.isNull() and img.devicePixelRatio() == 4.0, \
        "QImage 应带 4 倍 devicePixelRatio（高分辨率位图）"
    try:
        latex.latex_to_svg(r"\frac{")
        raise AssertionError("非法 LaTeX 应抛 LatexRenderError")
    except latex.LatexRenderError:
        pass
    print("[1] core 渲染与错误透传正确")

    # ── 2. is_latex_model：语言清单含 latex ──
    assert is_latex_model("pix2text_mfr_quantized"), "pix2text_mfr_quantized 应为公式模型"
    assert is_latex_model("rapid_latex_ocr"), "rapid_latex_ocr 应为公式模型"
    assert not is_latex_model("ppocrv6_small"), "文本模型不应判定为公式模型"
    assert not is_latex_model("nonexistent_model"), "未知 id 应回退 False"
    print("[2] is_latex_model 判定正确")

    # ── 3. LatexPanel 三种状态 + 保存 ──
    panel = LatexPanel()
    panel.resize(336, 300)
    panel.set_latex(LATEX)
    assert panel._svg.startswith("<svg"), "渲染后应保留 SVG 源码"
    assert not panel.viewer._pixmap.isNull(), "查看器应持有公式位图"
    assert panel.hint.isHidden(), "渲染成功时不应显示提示"
    # 保存 SVG / PNG（对话框替换为临时路径）
    tmp_dir = tempfile.mkdtemp(prefix="pixocr_test_latex_")
    svg_path = os.path.join(tmp_dir, "formula.svg")
    png_path = os.path.join(tmp_dir, "formula.png")
    orig = lp.QFileDialog.getSaveFileName
    try:
        lp.QFileDialog.getSaveFileName = _patch_save(svg_path)
        panel._save_svg()
        lp.QFileDialog.getSaveFileName = _patch_save(png_path)
        panel._save_png()
    finally:
        lp.QFileDialog.getSaveFileName = orig
    with open(svg_path, encoding="utf-8") as f:
        assert f.read().startswith("<svg"), "SVG 文件应保存 ziamath 源码"
    with open(png_path, "rb") as f:
        assert f.read(8) == b"\x89PNG\r\n\x1a\n", "PNG 文件头应合法"
    # 空文本 → 提示 + 无可保存内容
    panel.set_latex("   ")
    assert panel.hint.isVisibleTo(panel) and not panel._svg, \
        "空文本应显示提示且无可保存内容"
    assert panel.viewer._pixmap.isNull(), "空文本应清空查看器"
    # 非法公式 → 解析失败提示
    panel.set_latex(r"\frac{")
    assert panel.hint.isVisibleTo(panel), "非法公式应显示解析失败提示"
    # 无可保存内容时保存不落盘
    empty_path = os.path.join(tmp_dir, "none.svg")
    lp.QFileDialog.getSaveFileName = _patch_save(empty_path)
    panel._save_svg()
    assert not os.path.exists(empty_path), "无可保存内容时不应创建文件"
    print("[3] LatexPanel 渲染/提示/保存正确")

    # ── 4. LeftPanel：按钮位置与显隐 ──
    cfg = AppConfig()
    cfg.ocr_model = "ppocrv6_small"
    panel_l = LeftPanel(config=cfg)
    row = panel_l._action_row.layout()
    assert row.indexOf(panel_l.preview_btn) < row.indexOf(panel_l.hist_btn), \
        "公式预览按钮应位于「历史」左侧"
    assert panel_l.preview_btn.toolTip() == "公式预览"
    assert not panel_l.preview_enabled, "文本模型下按钮应隐藏"
    cfg.ocr_model = "pix2text_mfr_quantized"
    panel_l.update_preview_visibility()
    assert panel_l.preview_enabled and panel_l.preview_btn.isVisibleTo(panel_l), \
        "公式模型下按钮应显示"
    print("[4] 预览按钮位置与显隐正确")

    # ── 5. 窗口级：展开预览 / 结果刷新 / 切换模型联动 ──
    cfg.ocr_history_dir = os.path.join(AppConfig._dir, "ocr_history")
    win = OcrToolWindow(make_pixmap(), config=cfg)
    assert win.preview_btn.isVisibleTo(win.left_panel), "公式模型下窗口应显示预览按钮"
    assert not win.is_expanded, "初始不应展开面板"
    win.preview_btn.click()
    assert win.is_expanded and win.stack.currentIndex() == win.IDX_LATEX, \
        "点击预览应展开公式面板"
    assert win.latex_panel._svg == "" and win.latex_panel.hint.isVisibleTo(win.latex_panel), \
        "识别未完成时编辑区为空，应显示空内容提示"
    win._collapse_panel()

    # 识别结果到达且面板展开 → 自动刷新预览
    win.preview_btn.click()
    all_workers[-1].ok.emit(make_result(LATEX))
    app.processEvents()
    assert win.latex_panel._svg.startswith("<svg"), "识别结果应刷新公式预览"
    assert not win.latex_panel.viewer._pixmap.isNull()

    # 切换为非公式模型 → 按钮隐藏、面板收起、重新识别
    win._on_model_selected("ppocrv6_small")
    assert not win.left_panel.preview_enabled, "切换后按钮应隐藏"
    assert not win.preview_btn.isVisibleTo(win.left_panel)
    assert not win.is_expanded, "非公式模型下公式面板应收起"
    assert len(all_workers) == 2, "切换模型应触发重新识别"
    win.close()
    print("[5] 窗口级联动正确")

    for w in all_workers:
        w.wait()
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
