# pixocr/ui/ocr/__init__.py
"""OCR 工具窗口子模块。

提供向后兼容的导出，使 ``from ui.ocr_dialog import ...`` 继续可用。
"""
from pixocr.ui.ocr.base import (
    # 符号常量
    S_HISTORY,
    S_OPENAI, S_DEEPL, S_LINGVA,
    # 布局常量
    LEFT_CONTENT_W, RIGHT_CONTENT_W, LINE_COUNT, OUTER_MARGIN, INNER_PADDING,
    SPACING, LAYOUT_OPTIONS,
    # 工具函数
    sym_button, flash,
    # 组件类
    ClickableLabel, FixedTextEdit, AutoTextEdit, ServiceCard, HistoryCard,
    OcrWorker,
)
from pixocr.ui.ocr.left_panel import LeftPanel
from pixocr.ui.ocr.translation_panel import TranslationPanel
from pixocr.ui.ocr.screenshot_panel import ScreenshotPanel
from pixocr.ui.ocr.history_panel import HistoryPanel

__all__ = [
    "LeftPanel", "TranslationPanel", "ScreenshotPanel", "HistoryPanel",
]
