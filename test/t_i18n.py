# -*- coding: utf-8 -*-
"""
i18n 端到端测试（离线、无窗口弹出）：
1. zh_CN 源语言：不装翻译器，字符串保持中文
2. en_US：安装 en_US.qm 后各上下文译文正确
3. 语言切换流程：config.language 持久化 + i18n.install 生效
4. 样式类下拉显示名往返转换（get_display_name / from_display_name）
5. 枚举 display_name 翻译与 from_display_name / from_example 回查

运行：python test/t_i18n.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication, QT_TRANSLATE_NOOP

import tempfile

from pixocr.utils import i18n
from pixocr.utils.config import AppConfig

# 配置重定向到临时目录，避免污染用户真实 ~/.pixocr/config.json
AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

app = QApplication([])
app.setApplicationName("PixOCR")

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1


# ── 1. 默认语言 auto（跟随系统）：按系统显示语言解析出具体语言 ──
cfg = AppConfig()
check("default language", cfg.language == "auto")
check("effective language", cfg.effective_language in ("zh_CN", "en_US"))
i18n.install(cfg.effective_language)
w = QCoreApplication.translate("TrayIcon", "区域截图")
if cfg.effective_language == "zh_CN":
    check("zh_CN source text", w == "区域截图")
else:
    check("en_US applied", w == "Region Capture")

# ── 2. 切换 en_US ──
cfg.language = "en_US"
check("persisted", cfg.language == "en_US")
check("effective follows explicit", cfg.effective_language == "en_US")
i18n.install(cfg.effective_language)
check("active lang", i18n.active_language() == "en_US")

cases = [
    ("TrayIcon", "区域截图", "Region Capture"),
    ("TrayIcon", "未设置", "Not set"),
    ("TrayIcon", "PixOCR - 桌面OCR工具", "PixOCR - Desktop OCR Tool"),
    ("TrayIcon", "PixOCR - 桌面OCR工具 ({0} 识别)",
     "PixOCR - Desktop OCR Tool ({0} to recognize)"),
    ("TrayIcon", "OCR", "OCR"),
    ("SettingsDialog", "快捷键", "Shortcuts"),
    ("SystemPage", "界面主题:", "Theme:"),
    ("SystemPage", "自动（跟随系统）", "Auto (Follow System)"),
    ("CapturePage", "副色:", " Secondary Color:"),
    ("OcrPage", "框选样式", "Selection Style"),
    ("OcrPage", "选框颜色:", "Box color:"),
    ("OcrPage", "选框宽度:", "Box width:"),
    ("OcrPage", "启用智能选框", "Enable smart box selection"),
    ("OcrPage", "启用放大镜", "Enable magnifier"),
    ("OcrModelPage", "模型 {0} 下载失败：", "Failed to download model {0}:"),
    ("OcrModelPage", "请检查网络后重试，或手动下载文件放置到 {0}",
     "Check your network connection and try again, or download the files manually to {0}"),
    ("OcrModelPage", "失败日志:", "Failure log:"),
    ("HotkeyPage", "取消 / 退出", "Cancel / Exit"),
    ("HotkeyPage", "取消当前截图或退出编辑", "Cancel the current capture or exit editing"),
    ("EditBarManager", "橡皮擦（点击标注删除）",
     "Eraser (click an annotation to delete it)"),
    ("EditToolSettingsBar", "清空全部标注（Ctrl+Z 可撤销）",
     "Clear all annotations (Ctrl+Z to undo)"),
    ("SelectionRenderer", "单击选中该窗口", "Click to select this window"),
    ("CaptureService", "保存截图", "Save Screenshot"),
    ("PinContextMenu", "向左旋转 90°", "Rotate left 90°"),
    ("PinWindow", "透明度: {0}%", "Opacity: {0}%"),
    ("CircleType", "徽章圆（填充+白边）", "Badge circle (fill + white border)"),
    ("NumberType", "中文大写 (零, 壹, 贰)", "Chinese uppercase (壹, 贰, 叁)"),
]
for ctx, src, expect in cases:
    got = QCoreApplication.translate(ctx, src)
    check(f"{ctx}:{src!r}", got == expect)

# 变量规则弹窗的逐条文案（QT_TRANSLATE_NOOP）必须被 lupdate 提取到
from pixocr.ui.settings.save_page import _VAR_INTRO, _VAR_ROWS
_intro_en = QCoreApplication.translate("SaveRulesDialog", _VAR_INTRO)
check("save rules intro translated",
      _intro_en != _VAR_INTRO
      and _intro_en.startswith("Supported inside $...$ blocks:"))
check("save rules rows translated", all(
    QCoreApplication.translate("SaveRulesDialog", desc) != desc
    for _, desc in _VAR_ROWS))

# ── 3. 样式类显示名（英文态） ──
from pixocr.core.editing.tools.arrow import ArrowStyle
from pixocr.core.editing.tools.shape import ShapeStyle
from pixocr.core.editing.tools.pen import PenStyle
from pixocr.core.editing.tools.mosaic import MosaicStyle
from pixocr.core.editing.tools.marker import CircleType, NumberType

check("arrow display", ArrowStyle.get_display_name(
    ArrowDrawer_std := "standard") == "➡️ Standard Arrow")
check("arrow roundtrip", ArrowStyle.from_display_name(
    ArrowStyle.get_display_name("standard")) == "standard")
check("shape display", ShapeStyle.get_display_name("rect") == "Rectangle")
check("shape roundtrip", ShapeStyle.from_display_name("Ellipse") == "circle")
check("pen display", PenStyle.get_display_name("marker") == "Highlighter")
check("pen roundtrip", PenStyle.from_display_name("Pencil") == "pencil")
check("mosaic display", MosaicStyle.get_display_name("grayscale") == "Grayscale")
check("mosaic roundtrip", MosaicStyle.from_display_name("Original Color") == "original")

ct = CircleType.BADGE
check("circle display", ct.display_name == "Badge circle (fill + white border)")
check("circle roundtrip", CircleType.from_display_name(ct.display_name) is ct)

nt = NumberType.CHINESE_UP
check("number display", nt.display_name == "Chinese uppercase (壹, 贰, 叁)")
check("number example untranslated", nt.example == "零, 壹, 贰")
check("number from_example", NumberType.from_example(nt.example) is nt)

# NOOP 运行时恒等（存储标识不被污染）
check("noop identity", QT_TRANSLATE_NOOP("X", "abc") == "abc")

# ── 4. 切回 zh_CN：卸载翻译器恢复中文 ──
cfg.language = "zh_CN"
i18n.install(cfg.effective_language)
check("zh restored",
      QCoreApplication.translate("TrayIcon", "区域截图") == "区域截图")

# ── 5. 非法值归一化 ──
check("normalize bad", i18n.normalize("fr_FR") == "zh_CN")
check("normalize none", i18n.normalize(None) == "zh_CN")

print(f"OK: {PASS} checks passed")
