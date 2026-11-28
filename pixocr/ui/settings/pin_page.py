"""
贴图设置页：显示缩放比例 / 显示透明度 / 默认透明度 / 阴影颜色
"""
from PySide6.QtGui import QColor
from PySide6.QtCore import QT_TRANSLATE_NOOP
from PySide6.QtWidgets import QCheckBox, QFrame, QVBoxLayout, QWidget

from pixocr.utils.config import AppConfig
from pixocr.ui.widgets.color_setting_widget import ColorSettingWidget
from pixocr.ui.settings.page_base import BaseSettingsPage, make_unit_box, NoWheelSpinBox


class PinPage(BaseSettingsPage):
    """贴图"""

    _title = QT_TRANSLATE_NOOP("PinPage", "贴图")

    # 阴影颜色行 -> (行名, 配置键, 默认色)；行名用 NOOP 包裹，构建行时翻译
    _GLOW_ITEMS = (
        (QT_TRANSLATE_NOOP("PinPage", "阴影聚焦颜色"), "pin/glow_focus_color", "#0066cc"),
        (QT_TRANSLATE_NOOP("PinPage", "阴影未聚焦颜色"), "pin/glow_unfocus_color", "#8c96a0"),
    )

    def _build(self):
        self.check_show_scale = QCheckBox(self.tr("显示缩放比例"))
        self._form.addRow(self.check_show_scale)

        self.check_show_opacity = QCheckBox(self.tr("显示透明度"))
        self._form.addRow(self.check_show_opacity)

        self.spin_opacity = NoWheelSpinBox()
        self.spin_opacity.setRange(10, 100)
        self._form.addRow(self.tr("默认透明度:"),
                          make_unit_box(self.spin_opacity, "%"))

        self._add_separator(top_margin=4)

        self._glow_widgets = {}
        for name, c_key, c_default in self._GLOW_ITEMS:
            w = ColorSettingWidget(QColor(c_default))
            self._glow_widgets[c_key] = w
            self._form.addRow(self.tr(name) + ":", w)

    def _add_separator(self, top_margin: int = 0):
        """分割线行：顶部留边距，避免与上方控件的边框重叠。"""
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, top_margin, 0, 0)
        lay.setSpacing(0)
        line = QFrame()
        line.setObjectName("sectionLine")
        line.setFixedHeight(1)
        lay.addWidget(line)
        self._form.addRow(wrap)

    def _load(self):
        self.spin_opacity.setValue(self.config.pin_default_opacity)
        self.check_show_scale.setChecked(self.config.get_bool("pin/show_scale"))
        self.check_show_opacity.setChecked(self.config.get_bool("pin/show_opacity"))

        for name, c_key, c_default in self._GLOW_ITEMS:
            self._glow_widgets[c_key].set_color_display(
                QColor(self.config.get_str(c_key) or c_default))

    def _connect(self):
        self.spin_opacity.valueChanged.connect(self._make_int("pin/default_opacity"))
        self.check_show_scale.toggled.connect(self._make_check("pin/show_scale"))
        self.check_show_opacity.toggled.connect(self._make_check("pin/show_opacity"))

        for name, c_key, c_default in self._GLOW_ITEMS:
            self._glow_widgets[c_key].color_changed.connect(
                lambda color, k=c_key: self._apply_color(k, color))

    def _apply_color(self, key: str, color):
        self._apply(key, color.name())

    def _get_reset_keys(self) -> tuple:
        """本页管理的全部配置键"""
        keys = [
            "pin/default_opacity",
            "pin/show_scale",
            "pin/show_opacity",
        ]
        for name, c_key, c_default in self._GLOW_ITEMS:
            keys.append(c_key)
        return tuple(keys)
