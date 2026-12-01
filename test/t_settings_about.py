# -*- coding: utf-8 -*-
"""
系统页「关于」分组冒烟测试：
- 中文态：分组标题/键名/版本/开源地址/协议 文案齐全，版权行已移除
- 开源地址 + 两行反馈引导（提 issue / 给 Star）为链接按钮，点击跳转对应地址
- 「关于」分组位于表单之后、「恢复默认值」按钮之前，不受 _on_reset 影响，卡片不溢出页面
- 主题/语言切换后重建不报错；两种主题各导出渲染图便于人工核对
运行：python test/t_settings_about.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QApplication, QPushButton, QLabel, QFrame, QWidget

from pixocr import __build_date__, __version__
from pixocr.utils import i18n
from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.settings_dialog import SettingsDialog
from pixocr.ui.settings.system_page import (
    SystemPage, _APP_NAME, _REPO_URL, _ISSUES_URL, _LICENSE_NAME,
)

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_about_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

app = QApplication(sys.argv)
app.setApplicationName("PixOCR")

cfg = AppConfig()
OUT = os.path.join(tempfile.mkdtemp(prefix="pixocr_about_img_"))
PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1
    print(f"  ok  {name}")


def texts_of(page):
    """收集页面内全部 QLabel / QPushButton 文本"""
    out = []
    for cls in (QLabel, QPushButton):
        for w in page.findChildren(cls):
            txt = w.text()
            if txt:
                out.append(txt)
    return out


def render(dlg, tag):
    """不弹窗渲染（grab 会先触发 polish/布局），便于 Windows 原生字体下人工核对"""
    dlg.resize(630, 587)
    dlg.grab()
    app.processEvents()
    ok = dlg.grab().save(os.path.join(OUT, f"{tag}.png"))
    check(f"render {tag}", bool(ok))


# ── 中文态 ──
cfg.language = "zh_CN"
i18n.install(cfg.language)
cfg.theme = "light"
style.set_active("light")

dlg = SettingsDialog(cfg)
# OCR 为核心后系统页不再位于侧栏首位，按页对象定位其行号
dlg.list_nav.setCurrentRow(list(dlg.pages).index(dlg.system_page))
page: SystemPage = dlg.system_page

t = texts_of(page)
check("分组标题", "关于" in t)
check("应用名", _APP_NAME in t)
check("简介行", "桌面OCR工具，支持截图、贴图与翻译" in t)
# 版本号标签是 "1.1.0 (build 2026-10-10)" 这样的整串，故用子串匹配而非精确相等
check("版本号", any(__version__ in x for x in t) and "版本号:" in t)
check("构建日期", (f"build {__build_date__}" in " ".join(t)) if __build_date__
      else not any("build" in x for x in t))
check("开源地址行", _REPO_URL in t and "开源地址:" in t)
check("开源协议行", _LICENSE_NAME in t and "开源协议:" in t)
check("已去掉版权行", "版权所有:" not in t and not any(x.startswith("\u00a9") for x in t))
check("issue 引导文案", "如果遇到问题，请到 GitHub 提交 issue 反馈。" in t)
check("star 引导文案", "如果有帮助，欢迎到 GitHub 仓库给个 Star！" in t)

link = page.findChild(QPushButton, "aboutLink")
check("链接按钮存在", link is not None and link.text() == _REPO_URL)
tips = [b for b in page.findChildren(QPushButton) if b.objectName() == "aboutTip"]
check("反馈引导两行", len(tips) == 2)

# 点击行为：三个链接按钮分别跳转仓库 / Issue 页
opened = []
page._open_url = lambda url: opened.append(url)
link.click()
for b in tips:
    b.click()
check("点击跳转地址", opened == [_REPO_URL, _ISSUES_URL, _REPO_URL])

# 「关于」插在表单之后、恢复默认值按钮之前
root = page._root_layout
block = page.findChild(QWidget, "aboutBlock")
check("关于容器存在", block is not None)
i_card, i_btn = root.indexOf(block), root.indexOf(page.findChild(QPushButton, "btnResetPage"))
check("位于表单下、重置按钮前", 0 < i_card < i_btn)

render(dlg, "light_zh")

# 卡片完全落在页面可见区内（固定尺寸对话框，防溢出被裁）
card = page.findChild(QFrame, "aboutCard")
check("卡片未溢出页面",
      card.mapTo(page, QPoint(0, card.height())).y() <= page.height())

# ── 重置本页不影响关于分组 ──
page._on_reset()
app.processEvents()
check("重置后关于分组仍在", page.findChild(QWidget, "aboutBlock") is not None)

# ── 英文态 ──
dlg.deleteLater()
cfg.language = "en_US"
i18n.install(cfg.language)
dlg2 = SettingsDialog(cfg)
dlg2.list_nav.setCurrentRow(list(dlg2.pages).index(dlg2.system_page))
t2 = texts_of(dlg2.system_page)
check("英文分组标题", "About" in t2)
check("英文简介行", "Desktop OCR tool with screenshot, pin & translation" in t2)
check("英文键名", "Version:" in t2 and "Repository:" in t2 and "License:" in t2)
check("英文引导行", any(x.startswith("Hit a problem?") for x in t2)
      and any(x.startswith("Finding it useful?") for x in t2))
render(dlg2, "light_en")

# ── 深色态 ──
dlg2.deleteLater()
cfg.language = "zh_CN"
i18n.install(cfg.language)
cfg.theme = "dark"
style.set_active("dark")
dlg3 = SettingsDialog(cfg)
dlg3.list_nav.setCurrentRow(0)
render(dlg3, "dark_zh")
check("深色页含关于分组", dlg3.system_page.findChild(QWidget, "aboutBlock") is not None)

print(f"\nOK: {PASS} checks passed")
print(f"图片输出目录: {OUT}")
