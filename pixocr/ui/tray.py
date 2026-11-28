"""
系统托盘模块
"""
from PySide6.QtWidgets import QSystemTrayIcon, QMenu, QApplication
from PySide6.QtGui import QIcon
from PySide6.QtCore import Qt, Signal

from pixocr.ui.styles import style
from pixocr.ui.app_icon import app_icon


class TrayIcon(QSystemTrayIcon):
    """系统托盘图标"""

    screenshot_requested = Signal()
    fullscreen_requested = Signal()
    ocr_requested = Signal()
    clipboard_requested = Signal()
    open_save_dir_requested = Signal()
    settings_requested = Signal()
    quit_requested = Signal()
    shortcuts_disabled_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIcon(app_icon())
        self._hotkey_display = ""  # 当前截图快捷键显示名（语言切换后重建提示）
        self._hotkey_displays = {"screenshot": "", "fullscreen": "", "ocr": "",
                                 "clipboard": ""}
        self._shortcuts_disabled = False  # 「禁用快捷键」勾选态（配置持久化）
        self._act_disable_shortcuts = None
        self._act_shot = None
        self._act_full = None
        self._act_ocr = None
        self._act_clipboard = None
        self.setToolTip(self.tr("PixOCR - 桌面OCR工具"))

        self._create_menu()
        self.activated.connect(self._on_activated)

    def _create_menu(self):
        menu = QMenu()
        menu.setStyleSheet(style.get_component("tray_menu"))

        # OCR 为核心功能，置于菜单首位
        act_ocr = menu.addAction(self.tr("OCR"))
        act_ocr.triggered.connect(self.ocr_requested.emit)
        self._act_ocr = act_ocr

        act_shot = menu.addAction(self.tr("区域截图"))
        act_shot.triggered.connect(self.screenshot_requested.emit)
        self._act_shot = act_shot

        act_full = menu.addAction(self.tr("全屏截图"))
        act_full.triggered.connect(self.fullscreen_requested.emit)
        self._act_full = act_full

        menu.addSeparator()

        act_disable = menu.addAction(self.tr("禁用快捷键"))
        act_disable.setCheckable(True)
        act_disable.setChecked(self._shortcuts_disabled)
        act_disable.toggled.connect(self.shortcuts_disabled_changed.emit)
        self._act_disable_shortcuts = act_disable

        menu.addSeparator()

        act_clipboard = menu.addAction(self.tr("剪贴板记录"))
        act_clipboard.triggered.connect(self.clipboard_requested.emit)
        self._act_clipboard = act_clipboard

        act_save_dir = menu.addAction(self.tr("截图保存目录"))
        act_save_dir.triggered.connect(self.open_save_dir_requested.emit)

        act_settings = menu.addAction(self.tr("设置"))
        act_settings.triggered.connect(self.settings_requested.emit)

        menu.addSeparator()

        act_quit = menu.addAction(self.tr("退出"))
        act_quit.triggered.connect(self.quit_requested.emit)

        self.setContextMenu(menu)
        self._apply_menu_hotkey_displays()

    def retranslate(self):
        """语言切换后重建菜单并刷新提示（保持信号连接不变）"""
        old_menu = self.contextMenu()
        self._create_menu()
        if old_menu is not None:
            old_menu.deleteLater()
        self.update_tooltip(self._hotkey_display)

    def set_shortcuts_disabled(self, disabled: bool):
        """同步「禁用快捷键」勾选态（配置恢复时调用；屏蔽信号避免回发环路）"""
        self._shortcuts_disabled = bool(disabled)
        act = self._act_disable_shortcuts
        if act is not None:
            act.blockSignals(True)
            act.setChecked(self._shortcuts_disabled)
            act.blockSignals(False)

    def set_hotkey_displays(self, screenshot: str, fullscreen: str, ocr: str,
                            clipboard: str = ""):
        """更新四项快捷键显示名：菜单项右侧实时跟随设置，并同步托盘提示"""
        self._hotkey_displays = {
            "screenshot": (screenshot or "").strip(),
            "fullscreen": (fullscreen or "").strip(),
            "ocr": (ocr or "").strip(),
            "clipboard": (clipboard or "").strip(),
        }
        self._apply_menu_hotkey_displays()
        self.update_tooltip(self._hotkey_displays["ocr"])

    def _apply_menu_hotkey_displays(self):
        """把当前快捷键显示名写到菜单项右侧。

        PySide6 未绑定 setShortcutDisplayString，改用文本中 '\\t' 后缀：
        QMenu 会把 '\\t' 之后的内容右对齐渲染为快捷键列，仅作展示，
        不注册按键（避免与 pynput 全局热键重复触发）。
        """
        for act, key in (
            (self._act_shot, "screenshot"),
            (self._act_full, "fullscreen"),
            (self._act_ocr, "ocr"),
            (self._act_clipboard, "clipboard"),
        ):
            if act is None:
                continue
            base = act.text().split("\t", 1)[0]
            display = self._hotkey_displays[key]
            act.setText(base + ("\t" + display if display else ""))

    def apply_theme(self):
        """外观主题切换后刷新托盘菜单样式（结构不变，仅重设 QSS）。"""
        menu = self.contextMenu()
        if menu is not None:
            menu.setStyleSheet(style.get_component("tray_menu"))

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            # 左键单击 → OCR（OCR 为核心功能）
            self.ocr_requested.emit()

    def update_tooltip(self, hotkey: str):
        """刷新托盘提示；hotkey 为空时显示「未设置」"""
        self._hotkey_display = (hotkey or "").strip()
        display = self._hotkey_display or self.tr("未设置")
        self.setToolTip(
            self.tr("PixOCR - 桌面OCR工具 ({0} 识别)").format(display)
        )