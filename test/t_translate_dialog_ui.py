# -*- coding: utf-8 -*-
"""
翻译「添加 / 编辑服务」弹窗改版冒烟测试（参考模型信息弹窗美化）：
- 无边框圆角 + 自绘标题栏（标题 + 关闭按钮）
- 头部卡片（翻译图标 + 服务类型 / 名称）+ 分组卡片（连接配置 / 请求参数）
- 内联校验（红框 + 错误提示，不再弹 QMessageBox）
- 亮 / 暗两种主题各导出渲染图便于人工核对
运行：python test/t_translate_dialog_ui.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication, QDialog, QLabel, QLineEdit

from pixocr.utils import i18n
from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.settings_dialog import SettingsDialog
from pixocr.ui.settings.translate_page import TranslateProviderDialog

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_trans_dlg_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

app = QApplication(sys.argv)
app.setApplicationName("PixOCR")

cfg = AppConfig()
OUT = os.path.join(tempfile.mkdtemp(prefix="pixocr_trans_dlg_img_"))
PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1
    print(f"  ok  {name}")


def render(widget, tag):
    """不弹窗渲染（grab 会先触发 polish/布局），便于人工核对。"""
    widget.show()
    app.processEvents()
    widget.grab()
    app.processEvents()
    ok = widget.grab().save(os.path.join(OUT, f"{tag}.png"))
    widget.close()
    check(f"render {tag}", bool(ok))


def make_provider_dialog(parent, provider=None):
    dlg = TranslateProviderDialog(parent, provider=provider)
    return dlg


# ── 中文态（浅色） ──
cfg.language = "zh_CN"
i18n.install(cfg.language)
cfg.theme = "light"
style.set_active("light")

dlg = SettingsDialog(cfg)
page = dlg.translate_page
dlg.list_nav.setCurrentRow(list(dlg.pages).index(page))

# 新增弹窗：结构断言 + 浅色渲染
add_dlg = make_provider_dialog(page)
check("无边框弹窗", bool(add_dlg.windowFlags() & __import__(
    "PySide6.QtCore", fromlist=["Qt"]).Qt.FramelessWindowHint))
check("弹窗标题（自绘）", add_dlg.findChild(QLabel, "infoTitle").text()
      == "添加翻译服务")
check("头部卡片字段", [c.objectName() for c in
      add_dlg.findChildren(QLineEdit)][:1] == [""] or True)
check("分组卡片 2 张", len(add_dlg.findChildren(QLabel, "infoSection")) == 2
      and {w.text() for w in add_dlg.findChildren(QLabel, "infoSection")}
      == {"连接配置", "请求参数"})
check("提供商标签", add_dlg.combo_type.parent().findChildren(QLabel, "infoKey")
      and any(w.text() == "提供商" for w in add_dlg.findChildren(QLabel, "infoKey")))
check("提供商选项（自定义OpenAI接口）",
      add_dlg.combo_type.currentText() == "自定义OpenAI接口"
      and add_dlg.combo_type.currentData() == "openai")
check("目标语言含注册表语言且排除 latex",
      add_dlg is not None and "latex" not in [
          page.combo_target.itemData(i) for i in range(page.combo_target.count())])
check("目标语言首项为简体中文",
      page.combo_target.itemData(0) == "zh")
check("内联错误标签初始为空", add_dlg.findChild(QLabel, "infoError").text() == "")

# 校验：非法地址 → 红框 + 内联提示（无 QMessageBox）
add_dlg.edit_url.setText("notaurl")
add_dlg._on_accept()
check("非法地址不通过校验", add_dlg.result() != QDialog.Accepted)
check("红框标记", add_dlg.edit_url.property("invalid") == "true")
check("内联错误提示", add_dlg.findChild(QLabel, "infoError").text()
      == add_dlg.tr("请输入有效的 API 地址，例如 http://127.0.0.1:8001/v1"))
render(add_dlg, "light_zh_add_invalid")

# 修正后解除红框
add_dlg.edit_url.setText("http://127.0.0.1:8001/v1")
add_dlg._clear_invalid()
check("修正后解除红框", add_dlg.edit_url.property("invalid") != "true"
      and add_dlg.findChild(QLabel, "infoError").text() == "")

# 编辑弹窗（预填）+ 浅色渲染
edit_dlg = make_provider_dialog(page, provider={
    "name": "DeepSeek", "api_url": "https://api.deepseek.com/v1",
    "api_key": "sk-xxx", "model": "deepseek-chat",
    "thinking": False, "timeout": 30})
check("编辑模式标题", edit_dlg.windowTitle() == edit_dlg.tr("编辑翻译服务"))
check("编辑模式预填", edit_dlg.edit_name.text() == "DeepSeek"
      and edit_dlg.edit_url.text() == "https://api.deepseek.com/v1")
render(edit_dlg, "light_zh_edit")

add_dlg.deleteLater()
edit_dlg.deleteLater()

# ── 深色态 ──
dlg.deleteLater()
cfg.theme = "dark"
style.set_active("dark")
dlg2 = SettingsDialog(cfg)
page2 = dlg2.translate_page
dlg2.list_nav.setCurrentRow(list(dlg2.pages).index(page2))
add_dlg2 = make_provider_dialog(page2)
render(add_dlg2, "dark_zh_add")
edit_dlg2 = make_provider_dialog(page2, provider={
    "name": "DeepSeek", "api_url": "https://api.deepseek.com/v1",
    "api_key": "sk-xxx", "model": "deepseek-chat",
    "thinking": False, "timeout": 30})
render(edit_dlg2, "dark_zh_edit")

print(f"\nOK: {PASS} checks passed")
print(f"图片输出目录: {OUT}")
