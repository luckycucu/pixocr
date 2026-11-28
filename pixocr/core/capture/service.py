"""裁剪 / 合成 / 保存 / 复制 / 历史 / 取消 / 清理。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QPixmap, QPainter, QCursor
from PySide6.QtCore import QRect, QPoint, QCoreApplication
from PySide6.QtWidgets import QApplication

from pixocr.core.capture.screen import ScreenCapture

if TYPE_CHECKING:
    from pixocr.ui.overlay import ScreenshotOverlay
    from pixocr.utils.config import AppConfig


class CaptureService:
    """截图输出与生命周期管理。"""

    def __init__(self, overlay: "ScreenshotOverlay", config: "AppConfig"):
        self.overlay = overlay
        self.config = config

    # ── 裁剪 / 合成 ──────────────────────────
    def crop_selection(self) -> QPixmap:
        ov = self.overlay
        pm = self._crop_from(ov._base_pixmap, ov.selection.rect)
        if not pm.isNull():
            # 多屏缩放不一致：按选区中心所在屏幕的真实 DPR 校正逻辑尺寸，
            # 保证贴图在该屏上的显示大小与截取时所见一致。
            pm.setDevicePixelRatio(self._output_dpr(ov.selection.rect))
        return pm

    def _output_dpr(self, rect: QRect) -> float:
        """选区中心所在显示器（物理坐标）的 DPR；失败回退桌面统一缩放。"""
        ov = self.overlay
        px, py = ov.local_to_physical(rect.center())
        dpr = ScreenCapture.dpr_at_physical(px, py)
        return dpr if dpr else ov.scale_factor()

    @staticmethod
    def _crop_from(pm: QPixmap, rect: QRect) -> QPixmap:
        """按 dpr 物理像素裁剪任意 pixmap，返回保留 dpr 的裁剪结果。"""
        dpr = pm.devicePixelRatio()
        physical = QRect(
            round(rect.x() * dpr), round(rect.y() * dpr),
            round(rect.width() * dpr), round(rect.height() * dpr),
        ).intersected(QRect(0, 0, pm.width(), pm.height()))
        if physical.isEmpty():
            return QPixmap()
        out = pm.copy(physical)
        out.setDevicePixelRatio(dpr)
        return out

    def capture_pixmap(self) -> QPixmap:
        """截图态输出：「整桌底图 + 标注」合成后裁剪选区（无标注时直接裁剪）。

        有标注时走 merge_region：只分配选区大小的画布，
        避免一次整桌面尺寸的离屏合成。
        """
        ov = self.overlay
        ctrl = ov.edit_ctrl
        if (not ctrl.shapes and not ctrl.drawing
                and not ctrl.text_mgr.is_editing):
            return self.crop_selection()
        from pixocr.core.editing.edit_renderer import EditRenderer
        out = EditRenderer.merge_region(ctrl, ov, ov.selection.rect)
        if not out.isNull():
            out.setDevicePixelRatio(self._output_dpr(ov.selection.rect))
        return out

    # ── 确认截图 ──────────────────────────────
    def confirm_capture(self) -> None:
        ov = self.overlay
        ov.setUpdatesEnabled(False)
        try:
            ov.edit_ctrl.text_mgr.commit_input()
            ov.edit_bar_mgr.hide_editbar()
            ov.magnifier_ctrl.restore_to_screen()
            ov.magnifier.close()
            self._do_capture(edit=False)
        finally:
            ov.setUpdatesEnabled(True)

    def _do_capture(self, edit: bool = False) -> None:
        ov = self.overlay
        pixmap = self.capture_pixmap()
        if pixmap.isNull():
            ov.close()
            return
        global_tl = ov.mapToGlobal(ov.selection.rect.topLeft())
        from pixocr.utils.utils import save_history
        save_history(pixmap, self.config)
        if edit:
            ov.edit_requested.emit(pixmap, global_tl)
        else:
            ov.captured.emit(pixmap, global_tl)
        ov.close()

    # ── 复制 / 保存 ──────────────────────────
    def on_copy(self) -> None:
        """复制到剪贴板后立即关闭截图。"""
        ov = self.overlay
        ov.edit_ctrl.text_mgr.commit_input()
        from pixocr.utils.utils import copy_pixmap_to_clipboard
        pixmap = self.capture_pixmap()
        if pixmap and not pixmap.isNull():
            copy_pixmap_to_clipboard(pixmap)
        self._cleanup()

    def on_save(self) -> None:
        """保存成功后立即关闭截图；取消对话框则保持截图打开。"""
        ov = self.overlay
        ov.edit_ctrl.text_mgr.commit_input()
        from PySide6.QtWidgets import QFileDialog
        from pixocr.utils.utils import save_pixmap_to_file, render_filename, format_ext

        pixmap = self.capture_pixmap()
        saved = False
        if pixmap and not pixmap.isNull():
            default_name = f"{render_filename(self.config.filename_format, pixmap)}.{format_ext(self.config.save_format)}"
            filepath, _ = QFileDialog.getSaveFileName(
                None, QCoreApplication.translate("CaptureService","保存截图"),
                f"{self.config.save_path}/{default_name}",
                "PNG (*.png);;JPEG (*.jpg);;BMP (*.bmp)",
            )
            if filepath:
                fmt = filepath.split(".")[-1].upper()
                save_pixmap_to_file(pixmap, filepath, fmt)
                saved = True

        if saved:
            self._cleanup()
            return
        if ov.selection.selected:
            ov.edit_bar_mgr.raise_bars()
            ov.update()

    # ── 取消 / 清理 ──────────────────────────
    def cancel(self) -> None:
        """框选阶段的取消（右键 / ESC）。"""
        ov = self.overlay
        ov.setUpdatesEnabled(False)
        try:
            ov.edit_bar_mgr.hide_editbar()
            ov.magnifier_ctrl.restore_to_screen()
            ov.magnifier.close()
            ov.cancelled.emit()
            ov.close()
        finally:
            ov.setUpdatesEnabled(True)

    def cancel_screenshot(self) -> None:
        """截图态 ESC / 关闭按钮。"""
        ov = self.overlay
        ov.setUpdatesEnabled(False)
        try:
            ov.edit_ctrl.text_mgr.commit_input()
            ov.edit_bar_mgr.hide_editbar()
            ov.magnifier_ctrl.restore_to_screen()
            ov.magnifier.close()
            ov.edit_ctrl.reset_edit_state()
            ov.cancelled.emit()
            ov.close()
        finally:
            ov.setUpdatesEnabled(True)

    def _cleanup(self) -> None:
        ov = self.overlay
        ov.setUpdatesEnabled(False)
        try:
            ov.edit_bar_mgr.hide_editbar()
            ov.magnifier_ctrl.restore_to_screen()
            ov.magnifier.close()
            ov.close()
        finally:
            ov.setUpdatesEnabled(True)