"""
截图设置页：智能框选 + 框选样式
"""
from PySide6.QtGui import QColor
from PySide6.QtCore import QT_TRANSLATE_NOOP
from PySide6.QtWidgets import QCheckBox, QFrame, QVBoxLayout, QWidget

from pixocr.utils.config import AppConfig
from pixocr.ui.widgets.color_setting_widget import ColorSettingWidget
from pixocr.ui.settings.page_base import (
    BaseSettingsPage, NoWheelComboBox, NoWheelSpinBox,
)


class CapturePage(BaseSettingsPage):
    """截图"""

    _title = QT_TRANSLATE_NOOP("CapturePage", "截图")

    def _create_form(self, title: str):
        """框选样式行较多：在滚动区内构建表单，防止超出固定对话框高度被压缩"""
        return super()._create_form(
            title, scroll=True, content_spacing=12, right_margin=6
        )

    # 框选样式：颜色/宽度配对 -> (分组名, 颜色键, 宽度键, 颜色默认, 宽度默认, 宽度min, 宽度max)
    # 分组名用 NOOP 包裹，构建行时经 self.tr 翻译
    _PAIR_ITEMS = (
        (QT_TRANSLATE_NOOP("CapturePage", "手动选框"), "capture/select_color", "capture/select_width",
         "#4096ff", 4, 1, 10),
        (QT_TRANSLATE_NOOP("CapturePage", "十字线"), "capture/crosshair_color", "capture/crosshair_width",
         "#00a8ff", 1, 1, 10),
        (QT_TRANSLATE_NOOP("CapturePage", "手柄"), "capture/handle_color", "capture/handle_size",
         "#00a8ff", 6, 2, 20),
        (QT_TRANSLATE_NOOP("CapturePage", "手柄描边"), "capture/handle_outline_color",
         "capture/handle_outline_width", "#ffffff", 1, 1, 10),
        (QT_TRANSLATE_NOOP("CapturePage", "智能框选"), "capture/smart_select_color",
         "capture/smart_select_width", "#ffffff", 2, 1, 10),
    )

    # 双色相间边框：主色键 -> (副色键, 副色默认值)；副色行不带宽度
    _GROUP_SECONDARY_COLORS = {
        "capture/smart_select_color": ("capture/smart_select_color2", "#000000"),
    }

    def _iter_color_items(self):
        """全部颜色行 (键, 默认色)：主色来自 _PAIR_ITEMS，副色来自映射表"""
        for name, c_key, w_key, c_default, w_default, lo, hi in self._PAIR_ITEMS:
            yield c_key, c_default
            sec = self._GROUP_SECONDARY_COLORS.get(c_key)
            if sec:
                yield sec

    def _build(self):
        self.check_smart_select = QCheckBox(self.tr("启用智能框选"))
        self._form.addRow(self.check_smart_select)

        self.combo_smart_level = NoWheelComboBox()
        self.combo_smart_level.addItem(self.tr("窗口级"), "window")
        self.combo_smart_level.addItem(self.tr("子窗口级"), "control")
        self.combo_smart_level.addItem(self.tr("控件元素级"), "element")
        self._form.addRow(self.tr("框选级别:"), self.combo_smart_level)

        self.combo_fullscreen_scope = NoWheelComboBox()
        self.combo_fullscreen_scope.addItem(self.tr("鼠标所在屏幕"), "screen")
        self.combo_fullscreen_scope.addItem(self.tr("所有屏幕（拼接）"), "all")
        self._form.addRow(self.tr("全屏截图范围:"), self.combo_fullscreen_scope)

        self.check_crosshair = QCheckBox(self.tr("启用十字线"))
        self._form.addRow(self.check_crosshair)

        self._add_separator()

        self._color_widgets = {}
        self._width_spins = {}
        for i, (name, c_key, w_key, c_default, w_default, lo, hi) in enumerate(
                self._PAIR_ITEMS):
            if i == len(self._PAIR_ITEMS) - 1:
                self._add_separator()

            tname = self.tr(name)
            w = ColorSettingWidget(QColor(c_default))
            self._color_widgets[c_key] = w
            self._form.addRow(tname + self.tr("颜色:"), w)

            sec = self._GROUP_SECONDARY_COLORS.get(c_key)
            if sec:
                sec_key, sec_default = sec
                sw = ColorSettingWidget(QColor(sec_default))
                self._color_widgets[sec_key] = sw
                self._form.addRow(tname + self.tr("副色:"), sw)

            spin = NoWheelSpinBox()
            spin.setRange(lo, hi)
            spin.setValue(w_default)
            self._width_spins[w_key] = spin
            self._form.addRow(tname + self.tr("宽度:"), spin)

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
        self.check_smart_select.setChecked(self.config.smart_select_enabled)
        idx = self.combo_smart_level.findData(self.config.smart_select_level)
        self.combo_smart_level.setCurrentIndex(max(0, idx))
        self.combo_smart_level.setEnabled(self.config.smart_select_enabled)

        scope_idx = self.combo_fullscreen_scope.findData(
            self.config.fullscreen_scope)
        self.combo_fullscreen_scope.setCurrentIndex(max(0, scope_idx))

        self.check_crosshair.setChecked(self.config.crosshair_enabled)
        # 十字线颜色/宽度行随复选框联动（仿智能框选级别行）
        cross_on = self.config.crosshair_enabled
        self._color_widgets["capture/crosshair_color"].setEnabled(cross_on)
        self._width_spins["capture/crosshair_width"].setEnabled(cross_on)

        for c_key, c_default in self._iter_color_items():
            self._color_widgets[c_key].set_color_display(
                QColor(self.config.get_str(c_key) or c_default))
        for name, c_key, w_key, c_default, w_default, lo, hi in self._PAIR_ITEMS:
            self._width_spins[w_key].setValue(
                self.config.get_int(w_key) or w_default)

    def _connect(self):
        self.check_smart_select.toggled.connect(
            self._make_check("capture/smart_select_enabled"))
        self.check_smart_select.toggled.connect(self.combo_smart_level.setEnabled)
        self.combo_smart_level.currentIndexChanged.connect(self._on_level_changed)
        self.combo_fullscreen_scope.currentIndexChanged.connect(
            self._on_fullscreen_scope_changed)
        self.check_crosshair.toggled.connect(
            self._make_check("capture/crosshair_enabled"))
        self.check_crosshair.toggled.connect(
            self._color_widgets["capture/crosshair_color"].setEnabled)
        self.check_crosshair.toggled.connect(
            self._width_spins["capture/crosshair_width"].setEnabled)

        for c_key, _ in self._iter_color_items():
            self._color_widgets[c_key].color_changed.connect(
                lambda color, k=c_key: self._apply_color(k, color))
        for name, c_key, w_key, c_default, w_default, lo, hi in self._PAIR_ITEMS:
            self._width_spins[w_key].valueChanged.connect(
                self._make_int(w_key))

    def _on_level_changed(self):
        if self._loading:
            return
        data = self.combo_smart_level.currentData()
        if data:
            self.config.smart_select_level = data
            self.changed.emit()

    def _on_fullscreen_scope_changed(self):
        if self._loading:
            return
        data = self.combo_fullscreen_scope.currentData()
        if data:
            self.config.fullscreen_scope = data
            self.changed.emit()

    def _apply_color(self, key: str, color):
        self._apply(key, color.name())

    def _get_reset_keys(self) -> tuple:
        """本页管理的全部配置键（智能框选 + 全屏范围 + 框选样式）"""
        keys = [
            "capture/smart_select_enabled",
            "capture/smart_select_level",
            "capture/fullscreen_scope",
            "capture/crosshair_enabled",
        ]
        keys.extend(k for k, _ in self._iter_color_items())
        for name, c_key, w_key, c_default, w_default, lo, hi in self._PAIR_ITEMS:
            keys.append(w_key)
        return tuple(keys)