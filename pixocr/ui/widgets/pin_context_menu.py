# pixocr/ui/widgets/pin_context_menu.py

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QColor
from PySide6.QtCore import QPoint, QCoreApplication
from PySide6.QtWidgets import QMenu

from pixocr.ui.styles import style

if TYPE_CHECKING:
    from pixocr.ui.pin_window import PinWindow

_SCALE_OPTIONS = [25, 50, 75, 100, 150, 200, 300, 500]
_OPACITY_OPTIONS = [100, 90, 80, 70, 60, 50, 40, 30, 20, 10]


class PinContextMenu:
    """
    贴图右键菜单（宿主无关，通过宿主引用调用贴图操作）。

    - 复制 / 保存（缩放后 & 原图）
    - 编辑 / 完成编辑
    - 保持置顶 / 窗口阴影（可勾选）
    - 缩放比例、旋转 / 翻转、透明度子菜单
    - 关闭贴图
    - 底部显示当前物理像素尺寸
    """

    def __init__(self, host: "PinWindow"):
        self._host = host

    @staticmethod
    def _sc_display(host: "PinWindow", cfg_key: str, active: bool = True) -> str:
        """当前配置中该快捷键的显示名；未设置/清空 或 当前状态不生效 → 空串"""
        if not active:
            return ""
        val = host.config.get(cfg_key)
        if isinstance(val, dict):
            return str(val.get("display") or "")
        return ""

    @staticmethod
    def _label(text: str, sc: str) -> str:
        """菜单项文案 + 快捷键后缀（右侧对齐显示）"""
        return f"{text}\t{sc}" if sc else text

    def show(self, global_pos: QPoint):
        """构建菜单并在指定全局位置弹出"""
        menu = self._build_menu()
        menu.exec(global_pos)

    def _build_menu(self) -> QMenu:
        host = self._host
        editing = host.edit_ctrl.editing
        menu = QMenu(host)
        menu.setStyleSheet(style.get_component("pin_menu"))

        # 复制（缩放后）— 贴图下 Ctrl+C 随时生效
        act_copy_scaled = menu.addAction(self._label(
            QCoreApplication.translate("PinContextMenu","复制"), self._sc_display(host, "shortcut/copy")))
        act_copy_scaled.triggered.connect(host._on_copy_scaled)
        # 保存（缩放后）— 贴图下 Ctrl+S 随时生效
        act_save_scaled = menu.addAction(self._label(
            QCoreApplication.translate("PinContextMenu","保存"), self._sc_display(host, "shortcut/save")))
        act_save_scaled.triggered.connect(host._on_save_scaled)
        menu.addSeparator()

        # OCR：用贴图原图弹出 OCR 窗口（与编辑栏「OCR」按钮同一入口）
        act_ocr = menu.addAction(QCoreApplication.translate("PinContextMenu","OCR识别"))
        act_ocr.triggered.connect(host.on_bar_ocr)
        # 与下方编辑/开关类条目分隔，避免误触
        menu.addSeparator()

        # 编辑标注开关（Ctrl+E 切换，可勾选）
        sc_edit = self._sc_display(host, "pin/edit")
        act_edit = menu.addAction(self._label(
            QCoreApplication.translate("PinContextMenu","编辑标注"), sc_edit))
        act_edit.setCheckable(True)
        act_edit.setChecked(editing)
        act_edit.triggered.connect(host._toggle_edit)

        # 保持置顶开关（可勾选）
        act_pin_top = menu.addAction(self._label(
            QCoreApplication.translate("PinContextMenu","保持置顶"), self._sc_display(host, "pin/toggle_top")))
        act_pin_top.setCheckable(True)
        act_pin_top.setChecked(host._always_on_top)
        act_pin_top.triggered.connect(host._toggle_always_on_top)

        # 窗口阴影开关（默认开启；取消=阴影变透明空白，但边距仍占用）
        act_shadow = menu.addAction(self._label(
            QCoreApplication.translate("PinContextMenu","窗口阴影"), self._sc_display(host, "pin/toggle_shadow")))
        act_shadow.setCheckable(True)
        act_shadow.setChecked(host._shadow_enabled)
        act_shadow.triggered.connect(host._toggle_shadow)

        menu.addSeparator()

        # 缩放子菜单
        scale_menu = menu.addMenu(QCoreApplication.translate("PinContextMenu","缩放比例"))
        for pct in _SCALE_OPTIONS:
            act = scale_menu.addAction(f"{pct}%")
            act.triggered.connect(
                lambda checked, p=pct: host._set_scale(p / 100.0)
            )

        # 旋转 / 翻转子菜单
        rotate_menu = menu.addMenu(QCoreApplication.translate("PinContextMenu","旋转 / 翻转"))
        act_rl = rotate_menu.addAction(QCoreApplication.translate("PinContextMenu","向左旋转 90°"))
        act_rl.triggered.connect(lambda: host._rotate_pixmap(-90))
        act_rr = rotate_menu.addAction(QCoreApplication.translate("PinContextMenu","向右旋转 90°"))
        act_rr.triggered.connect(lambda: host._rotate_pixmap(90))
        rotate_menu.addSeparator()
        act_fh = rotate_menu.addAction(QCoreApplication.translate("PinContextMenu","水平翻转"))
        act_fh.triggered.connect(lambda: host._flip_pixmap(horizontal=True))
        act_fv = rotate_menu.addAction(QCoreApplication.translate("PinContextMenu","垂直翻转"))
        act_fv.triggered.connect(lambda: host._flip_pixmap(horizontal=False))

        # 透明度子菜单 (10~100)
        opacity_menu = menu.addMenu(QCoreApplication.translate("PinContextMenu","透明度"))
        for val in _OPACITY_OPTIONS:
            if val == 100:
                label = QCoreApplication.translate("PinContextMenu","{0}%  (不透明)").format(val)
            elif val == 10:
                label = QCoreApplication.translate("PinContextMenu","{0}%  (最透明)").format(val)
            else:
                label = f"{val}%"
            act = opacity_menu.addAction(label)
            act.triggered.connect(lambda checked, v=val: host._set_opacity(v))
        menu.addSeparator()

        # 复制 / 保存（原始贴图）
        act_copy = menu.addAction(QCoreApplication.translate("PinContextMenu","复制原始贴图"))
        act_copy.triggered.connect(host._on_copy)
        act_save = menu.addAction(QCoreApplication.translate("PinContextMenu","保存原始贴图"))
        act_save.triggered.connect(host._on_save)

        # 关闭（Esc：编辑态首次按退出编辑，再次按关闭贴图）
        act_close = menu.addAction(self._label(
            QCoreApplication.translate("PinContextMenu","关闭贴图"), self._sc_display(host, "shortcut/close_pin")))
        act_close.triggered.connect(host.close)

        menu.addSeparator()

        # 底部显示当前贴图的物理像素尺寸（与保存一致；缩放后=底图像素×缩放）
        pd = host._base_pixel_size()
        disp_w = int(pd.width() * host.scale)
        disp_h = int(pd.height() * host.scale)
        size_info = menu.addAction(f"{disp_w} × {disp_h} px")
        size_info.setEnabled(False)

        return menu