# pixocr/ui/widgets/__init__.py
"""通用小组件包（自 ui/widgets.py 拆分而来）。"""
from pixocr.ui.widgets.pen_width_widget import PenWidthWidget
from pixocr.ui.widgets.numeric_widget import NumericWidget
from pixocr.ui.widgets.color_setting_widget import ColorSettingWidget
from pixocr.ui.widgets.color_block_button import ColorBlockButton
from pixocr.ui.widgets.size_badge import SizeBadgeWidget
from pixocr.ui.widgets.magnifier import MagnifierWidget

__all__ = [
    "PenWidthWidget",
    "NumericWidget",
    "ColorSettingWidget",
    "ColorBlockButton",
    "SizeBadgeWidget",
    "MagnifierWidget",
]
