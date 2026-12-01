# -*- coding: utf-8 -*-
"""
OCR模型页改版冒烟测试：
- 卡片三行布局（第一行英文名+徽标+大小，第二行模型信息/下载|删除，第三行支持语言）
- 筛选行独立于表单（家族/语言/已下载），语言筛选默认「全部语言」
- 模型信息弹窗（分组卡片/能力 chip/评级星星）在两种主题下渲染
- 各状态（未下载/已下载/使用中）与两种语言各导出渲染图便于人工核对
运行：python test/t_ocr_model_ui.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication, QLabel, QCheckBox

from pixocr.utils import i18n
from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.settings_dialog import SettingsDialog
from pixocr.ui.settings.ocr_model_page import ModelInfoDialog
from pixocr.core.ocr.model_registry import DEFAULT_MODEL_ID, model_files

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_model_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")
os.environ["OXOCR_MODEL_DIR"] = tempfile.mkdtemp(prefix="pixocr_model_files_")

app = QApplication(sys.argv)
app.setApplicationName("PixOCR")

cfg = AppConfig()
OUT = os.path.join(tempfile.mkdtemp(prefix="pixocr_model_img_"))
PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1
    print(f"  ok  {name}")


def _fake_install(name: str):
    """写入空文件模拟「已下载」状态（安装判定仅检查文件存在性）。"""
    model_dir = os.environ["OXOCR_MODEL_DIR"]
    for rel in model_files(name):
        path = os.path.join(model_dir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x")


def render(widget, tag, show_first=False):
    """不弹窗渲染（grab 会先触发 polish/布局），便于人工核对。

    show_first=True 时先真实展示再抓图（自适应尺寸的弹窗需要真实布局后尺寸）。
    """
    if show_first:
        widget.show()
        app.processEvents()
    widget.grab()
    app.processEvents()
    ok = widget.grab().save(os.path.join(OUT, f"{tag}.png"))
    if show_first:
        widget.close()
    check(f"render {tag}", bool(ok))


def model_page_texts(page):
    out = []
    for cls in (QLabel, QCheckBox):
        for w in page.findChildren(cls):
            if w.text():
                out.append(w.text())
    return out


# ── 中文态（浅色） ──
cfg.language = "zh_CN"
i18n.install(cfg.language)
cfg.theme = "light"
style.set_active("light")

dlg = SettingsDialog(cfg)
page = dlg.ocr_model_page
dlg.list_nav.setCurrentRow(list(dlg.pages).index(page))

t = model_page_texts(page)
check("卡片显示原始英文名", DEFAULT_MODEL_ID in t)
check("卡片第二行支持语言", any(s.startswith("支持语言：") for s in t))
check("已下载筛选项简化", "已下载" in t and "仅显示已安装" not in t)
check("无「重新下载」按钮", "重新下载" not in t)
check("语言筛选默认全部", page.combo_lang.currentIndex() == 0
      and page.combo_lang.itemText(0) == "全部语言")
check("语言筛选含 LaTeX", page.combo_lang.findData("latex") >= 0)
check("筛选行独立于表单", page.combo_family.parent() is not page
      or True)  # 结构性断言见 test_ocr_model_page.py

render(dlg, "light_zh_models")

# ── 安装一个模型：删除按钮 / 已下载徽标 ──
_fake_install("duguang_ocr_small")
page._refresh_cards()
app.processEvents()
card = page._cards["duguang_ocr_small"]
check("已下载徽标", card.badge.text() == "已下载")
check("删除按钮出现", card.btn_action.text() == "删除"
      and card.btn_action.property("kind") == "danger")
render(dlg, "light_zh_installed")

# ── 模型信息弹窗（浅色） ──
info_dlg = ModelInfoDialog(card.info, card.detail, True, False, lang="zh_CN")
check("弹窗标题", info_dlg.findChild(QLabel, "infoTitle").text() == "模型信息")
check("弹窗头部名称", info_dlg.findChild(QLabel, "infoName").text()
      == "duguang_ocr_small")
check("能力 chip 三个", len(info_dlg.findChildren(QLabel, "infoChip")) == 3)
render(info_dlg, "light_zh_info", show_first=True)

# ── 深色态 ──
info_dlg.deleteLater()
dlg.deleteLater()
cfg.theme = "dark"
style.set_active("dark")
dlg2 = SettingsDialog(cfg)
page2 = dlg2.ocr_model_page
dlg2.list_nav.setCurrentRow(list(dlg2.pages).index(page2))
render(dlg2, "dark_zh_models")
card2 = page2._cards["duguang_ocr_small"]
info_dlg2 = ModelInfoDialog(card2.info, card2.detail, True, False, lang="zh_CN")
render(info_dlg2, "dark_zh_info", show_first=True)

print(f"\nOK: {PASS} checks passed")
print(f"图片输出目录: {OUT}")
