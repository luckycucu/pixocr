"""
快捷键设置页：全局快捷键 + 窗口内快捷键（截图/贴图）
- 行数据由各配置键驱动（_SECTIONS），新增快捷键只需扩展该表
- 录制状态机自包含：进入录制后安装应用级事件过滤器捕获按键
- Esc 可录制：第一次按 Esc = 取消录制（回退原值并保持会话），再次按 Esc = 录制为 Esc
- 点击输入框以外区域 → 退出录制（保留已录入值）
"""
from PySide6.QtCore import Qt, Signal, QEvent, QTimer, QSize, QT_TRANSLATE_NOOP
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QLineEdit, QToolButton, QHBoxLayout, QWidget,
    QLabel, QCheckBox,
)

from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_nav_icons
from pixocr.ui.settings.page_base import BaseSettingsPage
from pixocr.core.hotkey import WINDOW_SHORTCUT_DEFS, win32_supported


# Qt 修饰键 → Windows 虚拟键码
_MODIFIER_VK = (
    (Qt.ControlModifier, 17),   # VK_CONTROL
    (Qt.ShiftModifier, 16),     # VK_SHIFT
    (Qt.AltModifier, 18),       # VK_MENU
    (Qt.MetaModifier, 91),      # VK_LWIN
)

# 滚轮快捷键行（贴图类别）：滚动无法录制，输入框只录修饰键（透明度行）或保持空（缩放行）
_WHEEL_KEYS = {"pin/wheel_opacity", "pin/wheel_scale"}
# 可录制修饰键的滚轮行（其余滚轮行输入框保持空，不可录制）
_WHEEL_RECORDABLE_KEYS = {"pin/wheel_opacity"}
# 纯修饰键 Qt Key → (显示名, vk)
_MODIFIER_NAME_VK = {
    Qt.Key_Alt: ("Alt", 18),
    Qt.Key_Control: ("Ctrl", 17),
    Qt.Key_Shift: ("Shift", 16),
    Qt.Key_Meta: ("Win", 91),
}

VK_ESCAPE = 27  # VK_ESCAPE

# 设置页行数据：(配置键, 显示名称)；全局快捷键用完整数据键 hotkey/screenshot
# 显示名称用 NOOP 包裹，构建行时经 self.tr 翻译（与 WINDOW_SHORTCUT_DEFS 同上下文）
_GLOBAL_DEFS = (
    ("hotkey/screenshot", QT_TRANSLATE_NOOP("HotkeyPage", "区域截图")),
    ("hotkey/fullscreen", QT_TRANSLATE_NOOP("HotkeyPage", "全屏截图")),
    ("hotkey/ocr", QT_TRANSLATE_NOOP("HotkeyPage", "OCR")),
    ("hotkey/clipboard", QT_TRANSLATE_NOOP("HotkeyPage", "剪贴板记录")),
)

# 按类别分组：(小节标题, 行定义)；类别与 WINDOW_SHORTCUT_DEFS 第四项一致
# 首项（全局）行前插入「高级热键」开关行
_CAPTURE_DEFS = tuple((k, n) for k, n, _, cat in WINDOW_SHORTCUT_DEFS if cat == "capture")
_EDIT_DEFS = tuple((k, n) for k, n, _, cat in WINDOW_SHORTCUT_DEFS if cat == "edit")
_PIN_DEFS = tuple((k, n) for k, n, _, cat in WINDOW_SHORTCUT_DEFS if cat == "pin")
_OTHER_DEFS = tuple((k, n) for k, n, _, cat in WINDOW_SHORTCUT_DEFS if cat == "other")

_SECTIONS = (
    (QT_TRANSLATE_NOOP("HotkeyPage", "全局"), _GLOBAL_DEFS),
    (QT_TRANSLATE_NOOP("HotkeyPage", "截图"), _CAPTURE_DEFS),
    (QT_TRANSLATE_NOOP("HotkeyPage", "编辑"), _EDIT_DEFS),
    (QT_TRANSLATE_NOOP("HotkeyPage", "贴图"), _PIN_DEFS),
    (QT_TRANSLATE_NOOP("HotkeyPage", "其他"), _OTHER_DEFS),
)

# 标签为缩短写法的行：config_key → tooltip 源文（完整语义放 tooltip，控制标签列宽度）
_ROW_TOOLTIPS = {
    "shortcut/cancel": QT_TRANSLATE_NOOP("HotkeyPage", "取消当前截图或退出编辑"),
}


class _HotkeyEdit(QLineEdit):
    """只读快捷键输入框：点击后进入录制状态，只能通过按键检测设置"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus()
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class HotkeyPage(BaseSettingsPage):
    """快捷键"""

    _title = QT_TRANSLATE_NOOP("HotkeyPage", "快捷键")

    recording_changed = Signal(bool)

    def _create_form(self, title: str):
        """快捷键行较多：在滚动区内构建表单，防止超出固定对话框高度"""
        return super()._create_form(
            title, scroll=True, content_spacing=8, right_margin=6
        )

    def _build(self):
        self._recording_box = None
        self._recording_old = ""
        self._recording_esc = False
        self._rows = {}          # config_key -> (edit, clear_btn)
        self._box_config = {}    # id(edit) -> config_key
        self._advanced_supported = win32_supported()

        for idx, (section_title, rows) in enumerate(_SECTIONS):
            self._add_section_header(self.tr(section_title))
            if idx == 0:
                # 全局小节首行：高级热键开关
                self._form.addRow(self._build_advanced_box())
            for config_key, name in rows:
                edit = _HotkeyEdit()
                edit.setPlaceholderText(self.tr("未设置"))
                btn = self._make_clear_button()
                self._rows[config_key] = (edit, btn)
                self._box_config[id(edit)] = config_key
                if config_key in _WHEEL_KEYS:
                    # 滚轮行：滚动不可录制，输入框只显示修饰键（缩放行保持空）
                    edit.setProperty("wheelRow", True)
                    if config_key not in _WHEEL_RECORDABLE_KEYS:
                        edit.setPlaceholderText("")
                        btn.setToolTip(
                            self.tr("删除快捷键（恢复默认：滚轮直接缩放）"))
                    row = self._make_wheel_row(edit, btn)
                else:
                    row = self._make_hotkey_row(edit, btn)
                self._form.addRow(self.tr(name), row)
                tip = _ROW_TOOLTIPS.get(config_key)
                if tip:
                    tip = self.tr(tip)
                    edit.setToolTip(tip)
                    lbl = self._form.labelForField(row)
                    if lbl is not None:
                        lbl.setToolTip(tip)

        QTimer.singleShot(0, self._sync_clear_buttons)

    def _build_advanced_box(self) -> QWidget:
        """「高级热键」复选框（整行跨列）"""
        self.check_advanced = QCheckBox(self.tr("高级热键（被占用时也生效）"))
        self.check_advanced.setToolTip(self.tr(
            "勾选：注册全局热键，优先级高，即使被其他软件占用也能正常触发。\n"
            "不勾选：使用键盘监听模式，易受其他软件干扰，可能导致触发失败。"))
        return self.check_advanced

    def _add_section_header(self, text: str):
        """小节标题行（整行跨列）"""
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        lbl.setStyleSheet(style.get_component("hotkey_section"))
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._form.addRow(lbl)

    def _make_clear_button(self) -> QToolButton:
        """输入框右侧的删除按钮"""
        btn = QToolButton()
        btn.setObjectName("btnClearHotkey")
        btn.setIcon(QIcon(get_nav_icons()["setting_action_close"]))
        btn.setIconSize(QSize(16, 16))
        btn.setToolTip(self.tr("删除该快捷键，使功能不生效"))
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    def _make_hotkey_row(self, edit: QLineEdit, clear_btn: QToolButton) -> QWidget:
        """输入框 + 右侧删除按钮 的横向容器"""
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(edit, 1)
        h.addWidget(clear_btn, 0, Qt.AlignVCenter)
        return row

    def _make_wheel_row(self, edit: QLineEdit, clear_btn: QToolButton) -> QWidget:
        """滚轮行：输入框（只显示修饰键）+ 删除按钮 + 只读输入框「+滚轮」固定说明"""
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(edit, 1)
        h.addWidget(clear_btn, 0, Qt.AlignVCenter)
        hint = QLineEdit(self.tr("+滚轮"))
        hint.setReadOnly(True)
        hint.setFocusPolicy(Qt.NoFocus)
        hint.setFixedWidth(72)
        h.addWidget(hint, 0, Qt.AlignVCenter)
        return row

    def _load(self):
        for config_key, (edit, _btn) in self._rows.items():
            val = self.config.get(config_key)
            text = val.get("display", "") if isinstance(val, dict) else ""
            edit.setText(text)
        self.check_advanced.blockSignals(True)
        self.check_advanced.setChecked(self.config.hotkey_advanced)
        self.check_advanced.blockSignals(False)
        # 可用性降级（非 Windows / user32 加载失败）时禁用复选框
        if not self._advanced_supported:
            self.check_advanced.setEnabled(False)

    def _connect(self):
        self.check_advanced.toggled.connect(self._on_advanced_toggled)
        for config_key, (edit, btn) in self._rows.items():
            # 滚轮行：不可录制的输入框不响应点击（缩放行保持空）
            if config_key in _WHEEL_RECORDABLE_KEYS:
                edit.clicked.connect(lambda e=edit: self._start_recording(e))
            elif config_key not in _WHEEL_KEYS:
                edit.clicked.connect(lambda e=edit: self._start_recording(e))
            btn.clicked.connect(
                lambda _=False, k=config_key, e=edit: self._clear_hotkey(e, k))

    # ==================== 录制状态机 ====================

    def eventFilter(self, obj, event):
        """录制状态下：捕获按键；点击输入框以外区域 → 退出录制（保留已录入值）"""
        if self._recording_box is not None:
            if event.type() == QEvent.KeyPress:
                self._on_key_press(event)
                return True
            if (
                event.type() == QEvent.MouseButtonPress
                and obj is not self._recording_box
            ):
                self._deactivate_recording()
        return super().eventFilter(obj, event)

    def _on_key_press(self, event):
        key = event.key()
        box = self._recording_box
        if box is not None and box.property("wheelRow"):
            # 滚轮行：滚动不可录制，仅接受纯修饰键
            name, vk = _MODIFIER_NAME_VK.get(key, (None, None))
            if vk is not None:
                self._finish_recording({"display": name, "vk": [vk]})
            return
        # 忽略纯修饰键
        if key in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta):
            return
        if key == Qt.Key_Escape:
            self._on_escape_recording()
            return
        combo = QKeySequence(event.keyCombination().toCombined()).toString(
            QKeySequence.PortableText
        )
        vk_list = self._collect_vk(event)
        if combo and vk_list:
            self._finish_recording({"display": combo, "vk": vk_list})

    def _on_escape_recording(self):
        """Esc 可录制：第一次=取消录制（回退原值，保持会话）；再次=录制成 Esc"""
        if not self._recording_esc:
            self._recording_esc = True
            box = self._recording_box
            if box is not None:
                box.setText(self._recording_old)
            return
        self._recording_esc = False
        self._finish_recording({"display": "Esc", "vk": [VK_ESCAPE]})

    def _collect_vk(self, event) -> list:
        """采集按下键的 Windows 虚拟键码数组（修饰键 + 主键），物理键位，布局无关"""
        vks = []
        mods = event.modifiers()
        for flag, vk in _MODIFIER_VK:
            if mods & flag:
                vks.append(vk)
        vk = event.nativeVirtualKey() or self._fallback_vk(event)
        if vk:
            vks.append(vk)
        return vks

    @staticmethod
    def _fallback_vk(event) -> int:
        """nativeVirtualKey 为 0 时的兜底：Qt Key 码 → Windows VK"""
        key = event.key()
        if Qt.Key_A <= key <= Qt.Key_Z:
            return key
        if Qt.Key_0 <= key <= Qt.Key_9:
            return key
        if Qt.Key_F1 <= key <= Qt.Key_F12:
            return 112 + (key - Qt.Key_F1)
        return 0

    def _start_recording(self, box: QLineEdit):
        """选中输入框 → 进入录制状态，一直保持直到显式退出"""
        if self._recording_box is box:
            return
        self._deactivate_recording()
        self._recording_box = box
        self._recording_old = box.text()
        self._recording_esc = False
        box.setProperty("recording", True)
        box.style().unpolish(box)
        box.style().polish(box)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self.recording_changed.emit(True)

    def _finish_recording(self, spec: dict):
        """捕获到快捷键：写入对应配置并即时生效，保持录制状态"""
        box = self._recording_box
        if box is None:
            return
        # Qt 对主回车键输出 "Return"，统一显示为更常见的 "Enter"（vk 同为 13，仅改显示名）
        if spec.get("display") == "Return":
            spec["display"] = "Enter"
        box.setText(spec.get("display", ""))
        config_key = self._box_config.get(id(box))
        if config_key is not None:
            self.config.set(config_key, spec)
        self.changed.emit()

    def _deactivate_recording(self):
        """退出录制状态（保留已录入值）"""
        if self._recording_box is None:
            return
        box = self._recording_box
        self._recording_box = None
        box.setProperty("recording", False)
        box.style().unpolish(box)
        box.style().polish(box)
        self._remove_app_filter()
        self.recording_changed.emit(False)

    def _cancel_recording(self):
        """取消录制：恢复原值并退出录制状态"""
        if self._recording_box is None:
            return
        box = self._recording_box
        self._recording_box = None
        box.setText(self._recording_old)
        box.setProperty("recording", False)
        box.style().unpolish(box)
        box.style().polish(box)
        self._remove_app_filter()
        self.recording_changed.emit(False)

    def cancel_recording(self):
        """对外：关闭对话框时取消录制"""
        self._cancel_recording()

    def _remove_app_filter(self):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def _on_advanced_toggled(self, checked: bool):
        """高级/监听模式切换：写回配置并通知主控制器重新注册"""
        if self._loading:
            return
        self.config.hotkey_advanced = checked
        self.changed.emit()

    def _clear_hotkey(self, box: QLineEdit, config_key: str):
        """删除按钮：清空快捷键，功能不再生效"""
        if self._recording_box is box:
            self._cancel_recording()
        box.setText("")
        self.config.set(config_key, {"display": "", "vk": []})
        self.changed.emit()

    def _sync_clear_buttons(self):
        """删除按钮与输入框同高（正方形）"""
        for edit, btn in self._rows.values():
            h = edit.height() or edit.sizeHint().height()
            btn.setFixedSize(h, h)

    def _get_reset_keys(self) -> tuple:
        """本页管理的全部配置键（高级热键开关 + 全局/窗口内快捷键）"""
        return ("hotkey/advanced",) + tuple(k for k, _ in _GLOBAL_DEFS) + tuple(
            k for k, _, _, _ in WINDOW_SHORTCUT_DEFS
        )

    def _on_reset(self):
        """重置前先退出录制状态，避免残留状态机"""
        self._deactivate_recording()
        super()._on_reset()