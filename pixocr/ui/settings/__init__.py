"""
设置页面独立模块：每个菜单一个页面文件
"""
from pixocr.ui.settings.system_page import SystemPage
from pixocr.ui.settings.hotkey_page import HotkeyPage
from pixocr.ui.settings.save_page import SavePage
from pixocr.ui.settings.capture_page import CapturePage
from pixocr.ui.settings.pin_page import PinPage
from pixocr.ui.settings.ocr_page import OcrPage
from pixocr.ui.settings.ocr_model_page import OcrModelPage

__all__ = ["SystemPage", "HotkeyPage", "SavePage", "CapturePage", "PinPage",
           "OcrPage", "OcrModelPage"]