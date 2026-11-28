# pixocr/ui/edit_bar.py

from __future__ import annotations

import shiboken6
from typing import TYPE_CHECKING, Callable

from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QFrame
from PySide6.QtCore import Qt, QPoint, QTimer, QCoreApplication, QT_TRANSLATE_NOOP

from pixocr.core.editing.tools.editor import DrawTool
from pixocr.ui.styles import style
from pixocr.ui.widgets.edit_tool_settings_bar import EditToolSettingsBar, MagnifierSettingsBar

if TYPE_CHECKING:
    from pixocr.core.editing.edit_host import EditHost

# ── 常量 ──────────────────────────────────────────
_BTN_SIZE   = 30
_BAR_HEIGHT = 40
_OFFSET_Y   = 5

# 有设置面板的工具集合
_TOOLS_WITH_SETTINGS = {
    DrawTool.SHAPE,
    DrawTool.ARROW,
    DrawTool.PEN,
    DrawTool.MOSAIC,
    DrawTool.TEXT,
    DrawTool.MARKER,
    DrawTool.ERASER,
}

# 互斥功能集合（工具 + 放大镜）
_EXCLUSIVE_TOOLS = {
    DrawTool.SHAPE,
    DrawTool.ARROW,
    DrawTool.PEN,
    DrawTool.MOSAIC,
    DrawTool.TEXT,
    DrawTool.MARKER,
    DrawTool.ERASER,
}


class EditBarManager:
    """
    编辑工具栏管理器（宿主无关，通过 EditHost 协议访问宿主）。
    - 点击工具按钮时，在编辑栏下方显示对应的独立设置框。
    - 设置框左边缘对齐当前工具按钮左边缘。
    - 取消选择时关闭设置框。
    - 工具与放大镜互斥。
    """

    def __init__(self, host: "EditHost", attach_to_host: bool = True,
                 parent_to_host: bool | None = None):
        self._host = host
        # 行为标志：True=贴图态（放大镜弹设置子框、隐藏关闭按钮）；
        # False=截图态（显示关闭截图、放大镜不弹子框）
        self._attach_to_host = attach_to_host
        # 窗口挂靠：True=作为宿主 owned 顶层窗口（与宿主/颜色对话框同 z 序组，
        # 模态对话框打开时不被系统隐藏）；False=无主独立顶层窗口。
        # 默认跟随 attach_to_host，保持旧行为
        self._parent_to_host = (
            attach_to_host if parent_to_host is None else parent_to_host
        )

        # ── 组件引用 ──
        self._editbar: QWidget | None = None
        self._tool_settings: EditToolSettingsBar | None = None
        self._magnifier_settings: MagnifierSettingsBar | None = None
        self._current_tool: DrawTool | None = None

        # ── 按钮引用 ──
        self.tool_buttons: dict[DrawTool, QPushButton] = {}
        self.btn_magnifier: QPushButton | None = None
        self.btn_copy: QPushButton | None = None
        self.btn_save: QPushButton | None = None
        self.btn_undo: QPushButton | None = None
        self.btn_redo: QPushButton | None = None
        self.btn_ocr: QPushButton | None = None
        self._undo_redo_connected: bool = False

    # ─────────────────────────────────────────────
    #  只读属性
    # ─────────────────────────────────────────────
    @property
    def editbar(self) -> QWidget | None:
        return self._editbar

    @property
    def settings_panel(self) -> QWidget | None:
        if self._tool_settings is not None:
            return self._tool_settings.panel
        return None

    @property
    def tool_settings(self) -> "EditToolSettingsBar | None":
        return self._tool_settings

    @property
    def dropdown(self) -> QWidget | None:
        if self._tool_settings is not None:
            return self._tool_settings.dropdown
        return None

    # ═════════════════════════════════════════════
    #  编辑工具栏 显示/隐藏
    # ═════════════════════════════════════════════
    def show_editbar(self) -> None:
        if self._editbar is not None:
            self.hide_tool_settings()
            self._editbar.close()

        self._editbar = self._build_editbar_widget()
        # ★ 先 show 再 move（owned 子窗口在显示前设置位置会被系统忽略）
        self._editbar.show()
        self._position_editbar()
        self._editbar.raise_()
        # 撤销/重做可用性与栈信号联动，并初始化图标状态（无编辑 → 灰色）
        self._connect_undo_redo_signals()
        self.sync_undo_redo()

    def hide_editbar(self) -> None:
        self._disconnect_undo_redo_signals()
        self.hide_tool_settings()
        if self._editbar:
            self._editbar.close()
            self._editbar = None

    # ═════════════════════════════════════════════
    #  工具切换 → 显示/隐藏对应设置框
    # ═════════════════════════════════════════════
    def on_tool_changed(self, tool: DrawTool) -> None:
        """
        根据实际当前工具显示/隐藏设置面板。
        tool 为 NONE 或 ERASER 时隐藏设置面板。
        """
        # 关闭旧设置面板
        self.hide_tool_settings()

        self._current_tool = tool

        if tool not in _TOOLS_WITH_SETTINGS:
            return

        # 获取当前工具按钮，用于定位对齐
        anchor_btn = self.tool_buttons.get(tool)

        # 创建新的工具设置栏
        self._tool_settings = EditToolSettingsBar(
            self._host,
            tool,
            parent_to_host=self._parent_to_host,
            anchor_widget=self._editbar,
            anchor_btn=anchor_btn,
        )
        self._tool_settings.show()

    def hide_tool_settings(self) -> None:
        if self._tool_settings is not None:
            self._tool_settings.hide()
            self._tool_settings = None
        self._close_magnifier_settings()
        self._current_tool = None

    def close_dropdown(self) -> None:
        """兼容旧接口：关闭下拉菜单。"""
        if self._tool_settings is not None:
            self._tool_settings.close_dropdown()

    def sync_tool_settings(self) -> None:
        """画布滚轮调节粗细后，同步设置栏数值显示。"""
        if self._tool_settings is not None:
            self._tool_settings.sync()

    # ═════════════════════════════════════════════
    #  键盘快捷键入口（与按钮点击同一路径，供统一注册表调用）
    # ═════════════════════════════════════════════
    def activate_tool(self, tool: DrawTool) -> None:
        """快捷键触发工具切换（等价于点击工具按钮）。"""
        self._on_tool_btn_clicked(tool)

    def activate_magnifier(self) -> None:
        """快捷键切换放大镜开关（等价于点击放大镜按钮）。"""
        self._on_magnifier_clicked(not self._host.edit_ctrl.edit_magnifier_on)

    def _shortcut_hint(self, name: str, config_key: str) -> str:
        """工具提示带当前绑定：有绑定 → "名称 (Ctrl+Z)"；未绑定 → 仅名称。"""
        name = QCoreApplication.translate("EditBarManager", name)
        cfg = getattr(self._host, "config", None)
        if cfg is not None:
            spec = cfg.get(config_key)
            disp = spec.get("display", "") if isinstance(spec, dict) else ""
            if disp:
                return f"{name} ({disp})"
        return name

    # ═════════════════════════════════════════════
    #  工具按钮点击（含互斥逻辑）
    # ═════════════════════════════════════════════
    def _on_tool_btn_clicked(self, tool: DrawTool) -> None:
        """
        工具按钮点击回调。
        处理互斥：选择工具时关闭放大镜；取消选择时关闭设置框。
        """
        host = self._host
        ctrl = host.edit_ctrl

        # 调用 edit_ctrl.set_tool 处理业务逻辑
        # 内部会处理：再次点击同一工具→取消、同步按钮高亮、关闭放大镜
        host.set_edit_tool(tool)

        # 读取实际工具状态（set_tool 可能将其切换为 NONE）
        actual_tool = ctrl.current_tool

        # 如果放大镜正在开启，set_tool 内部已关闭它
        # 同步放大镜按钮状态
        if self.btn_magnifier is not None:
            self.btn_magnifier.setChecked(ctrl.edit_magnifier_on)

        # 根据实际工具状态显示/隐藏设置面板
        self.on_tool_changed(actual_tool)

    def _on_magnifier_clicked(self, checked: bool) -> None:
        """
        放大镜按钮点击回调。
        互斥：开启放大镜时取消所有工具选择并关闭设置框。
        贴图态（attach_to_host）开启放大镜时弹出设置子框（贴图内/全屏）；截图态不弹出。
        """
        host = self._host
        ctrl = host.edit_ctrl

        # 调用 edit_ctrl.toggle_magnifier 处理业务逻辑
        # 内部会处理：开启时取消所有工具、关闭时恢复
        host.toggle_edit_magnifier(checked)

        # 快捷键路径（activate_magnifier）不经过按钮自检，按实际状态同步选中态
        if self.btn_magnifier is not None:
            self.btn_magnifier.setChecked(ctrl.edit_magnifier_on)

        if checked:
            # 放大镜开启 → 关闭工具设置面板
            self.hide_tool_settings()
            # 贴图态 → 弹出放大镜设置子框（截图态不弹，保持原行为）
            if self._attach_to_host:
                self._show_magnifier_settings()
        else:
            # 关闭放大镜 → 关闭设置子框
            self._close_magnifier_settings()

    # ═════════════════════════════════════════════
    #  放大镜设置子框
    # ═════════════════════════════════════════════
    def _show_magnifier_settings(self) -> None:
        self._close_magnifier_settings()
        self._magnifier_settings = MagnifierSettingsBar(
            self._host,
            parent_to_host=self._parent_to_host,
            anchor_widget=self._editbar,
            anchor_btn=self.btn_magnifier,
        )
        self._magnifier_settings.show()

    def _close_magnifier_settings(self) -> None:
        if self._magnifier_settings is not None:
            self._magnifier_settings.hide()
            self._magnifier_settings = None

    # ═════════════════════════════════════════════
    #  editbar 定位
    # ═════════════════════════════════════════════
    def _position_editbar(self) -> None:
        if self._editbar is None:
            return
        host = self._host
        self._editbar.adjustSize()
        r = host.edit_bar_anchor_rect()
        if not r.isValid():
            return

        bar_w = self._editbar.width()
        bar_h = self._editbar.height()

        if getattr(host, "is_child_bars_local", False):
            # 跨屏遮罩：owned 子窗口 move() 的坐标解释随屏幕表状态变化，
            # 固定公式不可靠 → 本地像素算好目标后，由宿主自标定精确落位。
            b = host.canvas_rect_in_view()
            if b.width() <= 0 or b.height() <= 0:
                return  # 画布暂不可用（如标注底图重置中），保持现位
            x = r.right() - bar_w
            if x + bar_w > b.right():
                x = b.right() - bar_w
            if x < b.left():
                x = b.left()

            y = r.bottom() + _OFFSET_Y
            if y + bar_h > b.bottom():
                y = r.top() - bar_h - _OFFSET_Y
            if y < b.top():
                y = b.top()

            nx, ny = host.local_to_physical(QPoint(x, y))
            host.calibrated_move(self._editbar, nx, ny)
            self._editbar.raise_()
            return

        screen_geo = host.screen_geometry()

        global_right = host.map_to_global(QPoint(r.right(), 0)).x()

        # 始终右缘对齐图像右缘
        x = global_right - bar_w
        if x + bar_w > screen_geo.right():
            x = screen_geo.right() - bar_w
        if x < screen_geo.left():
            x = screen_geo.left()

        y = host.map_to_global(QPoint(0, r.bottom() + _OFFSET_Y)).y()
        if y + bar_h > screen_geo.bottom():
            y = host.map_to_global(QPoint(0, r.top())).y() - bar_h - _OFFSET_Y
        if y < screen_geo.top():
            y = screen_geo.top()

        # 顶层子窗口（owned window）坐标 = 屏幕全局坐标
        self._editbar.move(QPoint(x, y))
        self._editbar.raise_()

    # ═════════════════════════════════════════════
    #  公共辅助（供 overlay 调用）
    # ═════════════════════════════════════════════
    def is_over_any(self, global_pos: QPoint) -> bool:
        if self._editbar is not None and self._editbar.isVisible():
            if self._editbar.frameGeometry().contains(global_pos):
                return True
        if self._tool_settings is not None:
            return self._tool_settings.is_over(global_pos)
        if self._magnifier_settings is not None:
            return self._magnifier_settings.is_over(global_pos)
        return False

    def reposition(self) -> None:
        if self._editbar is not None and self._editbar.isVisible():
            self._position_editbar()
        if self._tool_settings is not None:
            self._tool_settings.reposition()
        if self._magnifier_settings is not None:
            self._magnifier_settings.reposition()

    def set_suspended(self, suspended: bool) -> None:
        """选区拖动/拉伸期间临时隐藏全部子栏（仅隐藏不销毁，保留工具状态，
        恢复时按新选区位置重排）。"""
        if self._editbar is not None:
            self._editbar.setVisible(not suspended)
        if self._tool_settings is not None:
            self._tool_settings.set_suspended(suspended)
        if self._magnifier_settings is not None:
            self._magnifier_settings.set_suspended(suspended)
        if not suspended:
            self.reposition()

    def raise_bars(self) -> None:
        if self._editbar is not None:
            self._editbar.show()
            self._editbar.raise_()
        if self._tool_settings is not None:
            self._tool_settings.raise_bar()
        if self._magnifier_settings is not None:
            self._magnifier_settings.raise_bar()

    # ═════════════════════════════════════════════
    #  按钮反馈
    # ═════════════════════════════════════════════
    @staticmethod
    def _add_separator(layout: QHBoxLayout, parent: QWidget) -> None:
        """垂直分割线。"""
        sep = QFrame(parent)
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Plain)
        sep.setFixedHeight(18)
        sep.setStyleSheet(style.get_component("editbar_separator"))
        layout.addWidget(sep)

    def flash_button(self, btn: QPushButton | None,
                     duration_ms: int = 1200) -> None:
        """图标短暂变为反馈态（done=true 切换 QSS 对勾图标），随后恢复。"""
        if btn is None:
            return
        btn.setProperty("done", True)
        btn.style().unpolish(btn)
        btn.style().polish(btn)
        btn.setEnabled(False)
        QTimer.singleShot(
            duration_ms, lambda: self._restore_button(btn)
        )

    @staticmethod
    def _restore_button(btn: QPushButton | None) -> None:
        if btn is not None and shiboken6.isValid(btn):
            btn.setProperty("done", False)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.setEnabled(True)

    # ═════════════════════════════════════════════
    #  撤销/重做按钮状态
    # ═════════════════════════════════════════════
    def sync_undo_redo(self) -> None:
        """按撤销/重做栈可用性刷新图标：可用=蓝色，不可用=灰色。"""
        if self.btn_undo is None or self.btn_redo is None:
            return
        ctrl = self._host.edit_ctrl
        stack = ctrl.undo_stack
        # 截图态关闭后宿主销毁，栈 C++ 对象可能已被删除
        if not shiboken6.isValid(stack):
            return
        self.btn_undo.setProperty("available", stack.canUndo())
        self.btn_redo.setProperty("available", stack.canRedo())
        for btn in (self.btn_undo, self.btn_redo):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _connect_undo_redo_signals(self) -> None:
        """连接撤销/重做栈信号（push/undo/redo/clear 自动触发同步，仅连接一次）。"""
        if self._undo_redo_connected:
            return
        ctrl = self._host.edit_ctrl
        if not shiboken6.isValid(ctrl.undo_stack):
            return
        ctrl.undo_stack.canUndoChanged.connect(self.sync_undo_redo)
        ctrl.undo_stack.canRedoChanged.connect(self.sync_undo_redo)
        self._undo_redo_connected = True

    def _disconnect_undo_redo_signals(self) -> None:
        """断开撤销/重做栈信号：截图态拆除时立即断连，防止宿主的栈被销毁后回调。"""
        if not self._undo_redo_connected:
            return
        ctrl = self._host.edit_ctrl
        stack = ctrl.undo_stack
        if shiboken6.isValid(stack):
            try:
                stack.canUndoChanged.disconnect(self.sync_undo_redo)
                stack.canRedoChanged.disconnect(self.sync_undo_redo)
            except (RuntimeError, TypeError):
                pass
        self._undo_redo_connected = False

    # ═════════════════════════════════════════════
    #  内部构建
    # ═════════════════════════════════════════════
    def _build_editbar_widget(self) -> QWidget:
        """构建编辑工具栏。parent_to_host 模式＝宿主 owned 窗口（同 z 序组）；否则无主独立窗口。"""
        host = self._host
        ctrl = host.edit_ctrl

        if self._parent_to_host:
            root = QWidget(host.host_widget())
            root.setWindowFlags(
                Qt.FramelessWindowHint

                | Qt.Tool | Qt.WindowDoesNotAcceptFocus
            )
        else:
            root = QWidget()
            root.setWindowFlags(
                Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint

                | Qt.Tool | Qt.WindowDoesNotAcceptFocus
            )
        root.setAttribute(Qt.WA_TranslucentBackground)
        root.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        # 显示时不抢激活（避免宿主失去活动状态导致窗口内快捷键失效）
        root.setAttribute(Qt.WA_ShowWithoutActivating)
        root.setFixedHeight(_BAR_HEIGHT)

        outer_layout = QHBoxLayout(root)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        panel = QWidget(root)
        panel.setObjectName("editbarPanel")
        panel.setAttribute(Qt.WA_StyledBackground, True)
        panel.setStyleSheet(style.get_component("edit_bar"))
        outer_layout.addWidget(panel)

        layout = QHBoxLayout(panel)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)

        # ── 绘制工具按钮（互斥组） ──
        # 所有按钮统一使用 QSS border-image 图标（属性选择器）：
        # tool 属性 = 绘制工具；action 属性 = 操作按钮；done=true 切反馈图标
        # 名称用 NOOP 包裹（供 lupdate 提取），_shortcut_hint 内按当前语言翻译
        tools = [
            ("shape", QT_TRANSLATE_NOOP("EditBarManager", "形状"), DrawTool.SHAPE, "edit/tool_shape"),
            ("arrow", QT_TRANSLATE_NOOP("EditBarManager", "箭头"), DrawTool.ARROW, "edit/tool_arrow"),
            ("pen", QT_TRANSLATE_NOOP("EditBarManager", "画笔"), DrawTool.PEN, "edit/tool_pen"),
            ("text", QT_TRANSLATE_NOOP("EditBarManager", "文字"), DrawTool.TEXT, "edit/tool_text"),
            ("marker", QT_TRANSLATE_NOOP("EditBarManager", "标记"), DrawTool.MARKER, "edit/tool_marker"),
            ("mosaic", QT_TRANSLATE_NOOP("EditBarManager", "马赛克"), DrawTool.MOSAIC, "edit/tool_mosaic"),
            ("eraser", QT_TRANSLATE_NOOP("EditBarManager", "橡皮擦（点击标注删除）"), DrawTool.ERASER, "edit/tool_eraser"),
        ]
        self.tool_buttons = {}
        for prop, name, tool, cfg_key in tools:
            btn = QPushButton(panel)
            btn.setProperty("tool", prop)
            btn.setToolTip(self._shortcut_hint(name, cfg_key))
            btn.setFixedSize(_BTN_SIZE, _BTN_SIZE)
            btn.setCheckable(True)
            btn.clicked.connect(
                lambda checked, t=tool: self._on_tool_btn_clicked(t)
            )
            host.install_event_filter(btn)
            layout.addWidget(btn)
            self.tool_buttons[tool] = btn

        # ── 操作按钮 ──
        buttons: list[tuple[str, str, Callable, bool]] = [
            ("undo", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "撤销"), "shortcut/undo"), ctrl.undo, False),
            ("redo", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "重做"), "shortcut/redo"), ctrl.redo, False),
            ("magnifier", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "放大镜取色"), "edit/magnifier"), None, False),
            ("ocr", QCoreApplication.translate("EditBarManager", "OCR"), host.on_bar_ocr, True),
            ("save", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "保存"), "shortcut/save"), host.on_bar_save, True),
            ("copy", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "复制"), "shortcut/copy"), host.on_bar_copy, True),
            ("pin", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "贴图"), "shortcut/confirm"), host.on_bar_confirm, True),
        ]
        # 截图态显示「关闭截图」；贴图编辑态隐藏
        if not self._attach_to_host:
            buttons.insert(4, ("exit", self._shortcut_hint(QT_TRANSLATE_NOOP("EditBarManager", "关闭截图"), "shortcut/cancel"),
                               host.on_bar_exit, False))
        self.btn_copy = None
        self.btn_save = None
        self._add_separator(layout, panel)
        for role, name, slot, need_commit in buttons:
            if role == "magnifier":
                self.btn_magnifier = QPushButton(panel)
                self.btn_magnifier.setProperty("action", "magnifier")
                self.btn_magnifier.setToolTip(name)
                self.btn_magnifier.setFixedSize(_BTN_SIZE, _BTN_SIZE)
                self.btn_magnifier.setCheckable(True)
                self.btn_magnifier.setChecked(ctrl.edit_magnifier_on)
                self.btn_magnifier.clicked.connect(self._on_magnifier_clicked)
                host.install_event_filter(self.btn_magnifier)
                layout.addWidget(self.btn_magnifier)
                continue
            btn = QPushButton(panel)
            btn.setProperty("action", role)
            btn.setToolTip(name)
            btn.setFixedSize(_BTN_SIZE, _BTN_SIZE)
            if need_commit:
                btn.pressed.connect(ctrl.text_mgr.commit_input)
            btn.clicked.connect(slot)
            host.install_event_filter(btn)
            layout.addWidget(btn)
            if role == "copy":
                self.btn_copy = btn
            elif role == "save":
                self.btn_save = btn
            elif role == "undo":
                self.btn_undo = btn
            elif role == "redo":
                self.btn_redo = btn
            elif role == "ocr":
                self.btn_ocr = btn
            elif role == "pin":
                btn.setProperty("mode", "check" if self._attach_to_host else "pin")
            if role == "redo":
                self._add_separator(layout, panel)
            elif role == "ocr":
                self._add_separator(layout, panel)

        host.install_event_filter(panel)
        return root