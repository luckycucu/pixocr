# -*- coding: utf-8 -*-
"""
界面语言 / 外观主题的「自动（跟随系统）」测试：
1. 默认值：general/language=auto、appearance/theme=light
2. system_language()：中文系统（简/繁）→ zh_CN，其余 → en_US
3. system_theme()：返回 light / dark
4. effective_language / effective_theme：auto 时跟随系统探测结果，
   显式指定时不受系统影响
5. 系统页两个下拉首项均为「自动（跟随系统）」，默认配置下选中该项

系统探测通过替换 pixocr.utils.config 里的探测函数来模拟，不依赖运行机器的真实设置。

运行：python test/t_auto_appearance.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
app.setApplicationName("PixOCR")

import pixocr.utils.config as config_mod
from pixocr.utils import utils as utils_mod
from pixocr.utils.config import (
    AUTO, LANGUAGE_OPTIONS, THEME_OPTIONS, AppConfig as _AppConfig,
)

# 配置重定向到临时目录，避免污染用户真实 ~/.pixocr/config.json
_AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_auto_")
_AppConfig._path = os.path.join(_AppConfig._dir, "config.json")

from pixocr.ui.settings.system_page import SystemPage

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1
    print(f"  ok  {name}")


class _FakeWinreg:
    """最小 winreg 替身：按预设值响应 Personalize\\AppsUseLightTheme"""

    def __init__(self, value):
        self._value = value
        self.HKEY_CURRENT_USER = 0
        self.KEY_READ = 0

    def OpenKey(self, *args):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def QueryValueEx(self, _key, _name):
        if self._value is None:
            raise OSError("no such value")
        return self._value, 4

    def CloseKey(self, _hkey):
        pass


# ── 1. 默认值 ──
cfg = _AppConfig()
check("默认语言为 auto", cfg.language == AUTO)
check("默认主题为 light", cfg.theme == "light")
check("选项表含 auto", AUTO in LANGUAGE_OPTIONS and AUTO in THEME_OPTIONS)
check("非法语言回退 auto",
      (_AppConfig.__dict__["language"].fset(cfg, "fr_FR"), cfg.language)[1] == AUTO)
check("非法主题回退 light",
      (_AppConfig.__dict__["theme"].fset(cfg, "nope"), cfg.theme)[1] == "light")

# ── 2. system_language：中文 LANGID → zh_CN，其余 → en_US ──
import ctypes


class _FakeLangId:
    """伪造 GetUserDefaultUILanguage 的返回值"""

    def __init__(self, langid):
        self._langid = langid

    def __call__(self):
        return self._langid


def _system_language_with(langid):
    kernel32 = ctypes.windll.kernel32
    real = kernel32.GetUserDefaultUILanguage
    kernel32.GetUserDefaultUILanguage = _FakeLangId(langid)
    try:
        return utils_mod.system_language()
    finally:
        kernel32.GetUserDefaultUILanguage = real


check("简体 0x0804 → zh_CN", _system_language_with(0x0804) == "zh_CN")
check("繁体 0x0404 → zh_CN", _system_language_with(0x0404) == "zh_CN")
check("香港 0x0C04 → zh_CN", _system_language_with(0x0C04) == "zh_CN")
check("澳门 0x1404 → zh_CN", _system_language_with(0x1404) == "zh_CN")
check("英文 0x0409 → en_US", _system_language_with(0x0409) == "en_US")
check("日文 0x0411 → en_US", _system_language_with(0x0411) == "en_US")
# LANGID=0（探测失败）走 QLocale 兜底，结果仍是合法语言码
check("探测失败兜底合法", _system_language_with(0) in ("zh_CN", "en_US"))
check("本机语言探测合法", utils_mod.system_language() in ("zh_CN", "en_US"))

# ── 3. system_theme：注册表兜底路径 ──
_real_winreg = utils_mod.winreg
try:
    utils_mod.winreg = _FakeWinreg(0)
    check("AppsUseLightTheme=0 → dark", utils_mod.system_theme() == "dark")
    utils_mod.winreg = _FakeWinreg(1)
    check("AppsUseLightTheme=1 → light", utils_mod.system_theme() == "light")
    utils_mod.winreg = _FakeWinreg(None)
    check("注册表缺失 → light", utils_mod.system_theme() == "light")
finally:
    utils_mod.winreg = _real_winreg
check("本机主题探测合法", utils_mod.system_theme() in ("light", "dark"))

# ── 4. effective_* 跟随系统 / 显式值 ──
_real_sys_lang, _real_sys_theme = config_mod.system_language, config_mod.system_theme
try:
    config_mod.system_language = lambda: "en_US"
    config_mod.system_theme = lambda: "dark"

    cfg.language = AUTO
    cfg.theme = AUTO
    check("auto 语言 → 系统语言", cfg.language == AUTO and cfg.effective_language == "en_US")
    check("auto 主题 → 系统主题", cfg.theme == AUTO and cfg.effective_theme == "dark")

    config_mod.system_language = lambda: "zh_CN"
    config_mod.system_theme = lambda: "light"
    check("系统语言改变后实时生效", cfg.effective_language == "zh_CN")
    check("系统主题改变后实时生效", cfg.effective_theme == "light")

    cfg.language = "en_US"
    cfg.theme = "dark"
    check("显式语言不受系统影响", cfg.effective_language == "en_US")
    check("显式主题不受系统影响", cfg.effective_theme == "dark")
finally:
    config_mod.system_language, config_mod.system_theme = _real_sys_lang, _real_sys_theme

# ── 5. 系统页下拉框 ──
cfg.reset(["general/language", "appearance/theme"])
page = SystemPage(cfg)
lang_data = [page.combo_language.itemData(i)
             for i in range(page.combo_language.count())]
theme_data = [page.combo_theme.itemData(i)
              for i in range(page.combo_theme.count())]
check("语言下拉首项为 auto", lang_data[:1] == [AUTO])
check("主题下拉首项为 auto", theme_data[:1] == [AUTO])
check("语言下拉含具体语言", set(lang_data) == {"auto", "zh_CN", "en_US"})
check("主题下拉三项", theme_data == ["auto", "light", "dark"])
check("默认选中 auto",
      page.combo_language.currentData() == AUTO
      and page.combo_theme.currentData() == "light")

# 切换下拉 → 配置写回原始选择（auto 存 auto，不落盘解析结果）
page.combo_theme.setCurrentIndex(page.combo_theme.findData("dark"))
check("选深色写回 dark", cfg.theme == "dark")
page.combo_language.setCurrentIndex(page.combo_language.findData("en_US"))
check("选英文写回 en_US", cfg.language == "en_US")
page._on_reset()
check("重置回默认", cfg.language == AUTO and cfg.theme == "light")
check("重置后下拉回显",
      page.combo_language.currentData() == AUTO
      and page.combo_theme.currentData() == "light")

print(f"\nOK: {PASS} checks passed")