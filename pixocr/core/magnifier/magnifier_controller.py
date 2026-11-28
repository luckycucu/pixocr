# pixocr/core/magnifier/magnifier_controller.py
"""放大镜区域切换 / 位置更新。"""
from __future__ import annotations

from PySide6.QtCore import QRect, QPoint, QSize


class MagnifierController:
    """封装放大镜在「全屏」与「编辑区域」之间的切换。"""

    def __init__(self, magnifier_widget, screen_geo: QRect):
        self.magnifier = magnifier_widget
        self._screen_geo = screen_geo

    # ── 区域切换 ──────────────────────────────
    @staticmethod
    def _edit_view_rect(edit_pixmap, global_top_left: QPoint, scale: float) -> QRect:
        """编辑区在屏幕上的可见矩形（画布逻辑尺寸 × 宿主窗口缩放）。"""
        dpr = edit_pixmap.devicePixelRatio()
        w = int(edit_pixmap.width() / dpr)
        h = int(edit_pixmap.height() / dpr)
        return QRect(global_top_left, QSize(round(w * scale), round(h * scale)))

    def set_edit_region(
        self, edit_pixmap, global_top_left: QPoint, scale: float = 1.0
    ) -> None:
        if edit_pixmap is None or edit_pixmap.isNull():
            return
        self.magnifier.set_screen_geometry(
            self._edit_view_rect(edit_pixmap, global_top_left, scale)
        )

    def restore_to_screen(self) -> None:
        self.magnifier.set_screen_geometry(self._screen_geo)

    # ── 位置更新 ──────────────────────────────
    def update_edit_position(
        self,
        global_pos: QPoint,
        edit_pixmap,
        global_top_left: QPoint,
        scale: float = 1.0,
    ) -> None:
        if edit_pixmap is None or edit_pixmap.isNull():
            self.magnifier.hide()
            return
        if not self._edit_view_rect(
            edit_pixmap, global_top_left, scale
        ).contains(global_pos):
            self.magnifier.hide()
            return
        # 贴图内模式：坐标条与取样均用贴图底图物理像素（贴图左上角为原点），
        # 与窗口所在屏幕位置、宿主缩放比例无关
        dpr = edit_pixmap.devicePixelRatio()
        px = round((global_pos.x() - global_top_left.x()) / scale * dpr)
        py = round((global_pos.y() - global_top_left.y()) / scale * dpr)
        px = max(0, min(px, edit_pixmap.width() - 1))
        py = max(0, min(py, edit_pixmap.height() - 1))
        self.magnifier.update_position(global_pos, edit_pixmap, image_pos=(px, py))

    def update_screen_position(self, global_pos: QPoint, screen_pixmap) -> None:
        self.magnifier.update_position(global_pos, screen_pixmap)

    def update_screen_position_exact(
        self,
        sample_xy: tuple[int, int],
        place_pos: QPoint,
        pixmap,
        pos_text: str,
    ) -> None:
        """精确模式：多屏扩展下绕开失真的全局坐标换算（宿主已反解定位点）。"""
        self.magnifier.update_exact(sample_xy, place_pos, pixmap, pos_text)

    def update_edit_position_exact(
        self,
        sample_xy: tuple[int, int],
        place_pos: QPoint,
        edit_pixmap,
        pos_text: str,
    ) -> None:
        """编辑区精确模式：同上，采样自编辑底图。"""
        if edit_pixmap is None or edit_pixmap.isNull():
            self.magnifier.hide()
            return
        self.magnifier.update_exact(sample_xy, place_pos, edit_pixmap, pos_text)

    def init_magnifier(self, selected: bool, cursor_pos: QPoint, screen_pixmap) -> None:
        if selected:
            return
        self.magnifier.update_position(cursor_pos, screen_pixmap)