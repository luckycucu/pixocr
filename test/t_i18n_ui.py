# -*- coding: utf-8 -*-
"""
i18n UI 冒烟测试：
- 英文态构建 SettingsDialog：导航/页面标题/语言下拉/快捷键页行名均为英文
- 语言切换信号 → config 持久化（模拟 main._on_settings_changed 的 i18n 部分）
- TrayIcon 菜单与 tooltip 双语
运行：python test/t_i18n_ui.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication, QFormLayout

import tempfile

from pixocr.utils import i18n
from pixocr.utils.config import AppConfig
from pixocr.ui.tray import TrayIcon
from pixocr.ui.settings_dialog import SettingsDialog
from pixocr.ui.settings.system_page import SystemPage

# 配置重定向到临时目录，避免污染用户真实 ~/.pixocr/config.json
AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

app = QApplication([])
app.setApplicationName("PixOCR")

cfg = AppConfig()
cfg.language = "en_US"
i18n.install(cfg.language)

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1


# ── 设置窗口 ──
dlg = SettingsDialog(cfg)
check("window title", dlg.windowTitle() == "PixOCR - Settings")
nav_texts = [dlg.list_nav.item(i).text() for i in range(dlg.list_nav.count())]
check("nav", nav_texts == ["System", "OCR", "OCR Models", "Translate", "Capture", "Pin",
                           "Shortcuts", "Save", "Clipboard"])

sys_page: SystemPage = dlg.system_page
check("page title", sys_page._title == "系统")  # NOOP 原文
labels = []
for r in range(sys_page._form.rowCount()):
    for role in (QFormLayout.LabelRole, QFormLayout.FieldRole):
        item = sys_page._form.itemAt(r, role)
        w = item.widget() if item is not None else None
        if w is not None and hasattr(w, "text"):
            labels.append(w.text())
check("language row present", any(t == "Language:" for t in labels))
check("theme row present", any(t == "Theme:" for t in labels))
lang_combo = sys_page.combo_language
check("combo items native",
      [lang_combo.itemText(i) for i in range(lang_combo.count())]
      == ["Auto (Follow System)", "简体中文", "English"])
check("current lang", lang_combo.currentData() == "en_US")

# 快捷键页行名英文（WINDOW_SHORTCUT_DEFS 经 HotkeyPage 上下文翻译）
hk_labels = []
f = dlg.hotkey_page._form
for r in range(f.rowCount()):
    it = f.itemAt(r, QFormLayout.LabelRole)
    w = it.widget() if it is not None else None
    if w is not None and hasattr(w, "text"):
        hk_labels.append(w.text())
check("hotkey rows english", "Region capture" in hk_labels
      and "Cancel / Exit" in hk_labels)

# 保存页「规则说明: + 查看」行在英文态应为英文（说明本体已收纳进弹窗）
save_page = dlg.save_page
save_labels = []
for r in range(save_page._form.rowCount()):
    it = save_page._form.itemAt(r, QFormLayout.LabelRole)
    w = it.widget() if it is not None else None
    if w is not None and hasattr(w, "text"):
        save_labels.append(w.text())
check("save page label row english", "Rules:" in save_labels)
check("save view button english", save_page.btn_rules.text() == "View")

# ── 语言切换：改 combo → changed 信号 → main 同款处理 ──
changed = []
sys_page.changed.connect(lambda: changed.append(1))
sys_page.combo_language.setCurrentIndex(
    sys_page.combo_language.findData("zh_CN"))
check("signal emitted", bool(changed))
check("config updated", cfg.language == "zh_CN")
# 复现 main._on_settings_changed 的语言分支
if cfg.effective_language != i18n.active_language():
    i18n.install(cfg.effective_language)
check("translator uninstalled", i18n.active_language() == "zh_CN")

# ── 托盘双语 ──
cfg.language = "en_US"
i18n.install(cfg.language)
tray = TrayIcon()
menu = tray.contextMenu()
texts = [a.text() for a in menu.actions() if a.text()]
check("tray menu en", texts == [
    "OCR", "Region Capture", "Fullscreen Capture",
    "Disable Shortcuts", "Clipboard History", "Screenshot Folder",
    "Settings", "Quit"])
tray.update_tooltip("")
check("tooltip notset", tray.toolTip()
      == "PixOCR - Desktop OCR Tool (Not set to recognize)")
tray.update_tooltip("F2")
check("tooltip hotkey", tray.toolTip()
      == "PixOCR - Desktop OCR Tool (F2 to recognize)")
tray.retranslate()
check("retranslate keeps menu", tray.contextMenu() is not menu)

print(f"OK: {PASS} checks passed")
