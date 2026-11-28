# pixocr/core/selection/selection_state.py
"""选区状态 + 几何运算，不依赖任何 QWidget。"""
from __future__ import annotations

from PySide6.QtCore import QRect, QPoint, Qt


class ResizeHandle:
    """选区拉伸手柄方向枚举"""
    NONE = 0
    TOP_LEFT = 1
    TOP = 2
    TOP_RIGHT = 3
    LEFT = 4
    RIGHT = 5
    BOTTOM_LEFT = 6
    BOTTOM = 7
    BOTTOM_RIGHT = 8


HANDLE_SIZE = 6
HANDLE_HIT_THRESHOLD = 8
MIN_SELECTION_SIZE = 10


class SelectionState:
    """管理选区的全部状态与几何运算，不依赖 QWidget。"""

    def __init__(
        self,
        screen_rect: QRect,
        snap_threshold: int,
        snap_enabled: bool,
        handle_size: int = HANDLE_SIZE,
    ):
        self.screen_rect = screen_rect
        self.snap_threshold = snap_threshold
        self.snap_enabled = snap_enabled
        self.handle_size = handle_size

        # 选区基本状态
        self.rect = QRect()
        self.selecting = False
        self.selected = False
        self.start_pos = QPoint(0, 0)
        self.end_pos = QPoint(0, 0)
        self.current_pos = QPoint(0, 0)

        # 拖动
        self.moving = False
        self._move_start = QPoint(0, 0)
        self._move_origin = QPoint(0, 0)

        # 拉伸
        self.resizing = False
        self.resize_handle = ResizeHandle.NONE
        self._resize_origin_rect = QRect()

        # 智能框选：悬停候选窗口（未选中时的临时高亮矩形）
        self.pending_rect = QRect()

    # ── 框选 ──────────────────────────────────
    def start_select(self, pos: QPoint) -> None:
        self.selecting = True
        self.start_pos = pos
        self.end_pos = pos
        self.rect = QRect(pos, pos)

    def update_select(self, pos: QPoint) -> QRect:
        self.end_pos = pos
        r = QRect(self.start_pos, self.end_pos).normalized()
        if self.snap_enabled:
            r = self.apply_snap(r)
        self.rect = r
        return r

    def finish_select(self) -> bool:
        """结束框选；返回 True 表示选区有效。"""
        self.selecting = False
        if self.rect.width() < 3 or self.rect.height() < 3:
            return False
        self.selected = True
        return True

    # ── 手柄检测 ──────────────────────────────
    def get_handle_rects(self) -> dict[int, QRect]:
        r = self.rect
        if not r.isValid():
            return {}
        hs = self.handle_size
        half = hs // 2
        return {
            ResizeHandle.TOP_LEFT:     QRect(r.left() - half, r.top() - half, hs, hs),
            ResizeHandle.TOP:          QRect(r.center().x() - half, r.top() - half, hs, hs),
            ResizeHandle.TOP_RIGHT:    QRect(r.right() - half, r.top() - half, hs, hs),
            ResizeHandle.LEFT:         QRect(r.left() - half, r.center().y() - half, hs, hs),
            ResizeHandle.RIGHT:        QRect(r.right() - half, r.center().y() - half, hs, hs),
            ResizeHandle.BOTTOM_LEFT:  QRect(r.left() - half, r.bottom() - half, hs, hs),
            ResizeHandle.BOTTOM:       QRect(r.center().x() - half, r.bottom() - half, hs, hs),
            ResizeHandle.BOTTOM_RIGHT: QRect(r.right() - half, r.bottom() - half, hs, hs),
        }

    def get_resize_handle(self, pos: QPoint) -> int:
        if not self.rect.isValid():
            return ResizeHandle.NONE
        r = self.rect
        t = HANDLE_HIT_THRESHOLD
        # 四角优先
        if abs(pos.x() - r.left()) <= t and abs(pos.y() - r.top()) <= t:
            return ResizeHandle.TOP_LEFT
        if abs(pos.x() - r.right()) <= t and abs(pos.y() - r.top()) <= t:
            return ResizeHandle.TOP_RIGHT
        if abs(pos.x() - r.left()) <= t and abs(pos.y() - r.bottom()) <= t:
            return ResizeHandle.BOTTOM_LEFT
        if abs(pos.x() - r.right()) <= t and abs(pos.y() - r.bottom()) <= t:
            return ResizeHandle.BOTTOM_RIGHT
        # 四边
        if abs(pos.y() - r.top()) <= t and r.left() + t < pos.x() < r.right() - t:
            return ResizeHandle.TOP
        if abs(pos.y() - r.bottom()) <= t and r.left() + t < pos.x() < r.right() - t:
            return ResizeHandle.BOTTOM
        if abs(pos.x() - r.left()) <= t and r.top() + t < pos.y() < r.bottom() - t:
            return ResizeHandle.LEFT
        if abs(pos.x() - r.right()) <= t and r.top() + t < pos.y() < r.bottom() - t:
            return ResizeHandle.RIGHT
        return ResizeHandle.NONE

    @staticmethod
    def get_resize_cursor(handle: int) -> Qt.CursorShape:
        _map = {
            ResizeHandle.TOP_LEFT:     Qt.SizeFDiagCursor,
            ResizeHandle.BOTTOM_RIGHT: Qt.SizeFDiagCursor,
            ResizeHandle.TOP_RIGHT:    Qt.SizeBDiagCursor,
            ResizeHandle.BOTTOM_LEFT:  Qt.SizeBDiagCursor,
            ResizeHandle.LEFT:         Qt.SizeHorCursor,
            ResizeHandle.RIGHT:        Qt.SizeHorCursor,
            ResizeHandle.TOP:          Qt.SizeVerCursor,
            ResizeHandle.BOTTOM:       Qt.SizeVerCursor,
        }
        return _map.get(handle, Qt.ArrowCursor)

    # ── 拉伸 ──────────────────────────────────
    def begin_resize(self, handle: int) -> None:
        self.resizing = True
        self.resize_handle = handle
        self._resize_origin_rect = QRect(self.rect)

    def apply_resize(self, pos: QPoint, bounds_w: int, bounds_h: int) -> QRect:
        r = QRect(self._resize_origin_rect)
        h = self.resize_handle

        if h in (ResizeHandle.TOP_LEFT, ResizeHandle.LEFT, ResizeHandle.BOTTOM_LEFT):
            r.setLeft(max(0, min(pos.x(), r.right() - MIN_SELECTION_SIZE)))
        elif h in (ResizeHandle.TOP_RIGHT, ResizeHandle.RIGHT, ResizeHandle.BOTTOM_RIGHT):
            r.setRight(min(bounds_w - 1, max(pos.x(), r.left() + MIN_SELECTION_SIZE)))

        if h in (ResizeHandle.TOP_LEFT, ResizeHandle.TOP, ResizeHandle.TOP_RIGHT):
            r.setTop(max(0, min(pos.y(), r.bottom() - MIN_SELECTION_SIZE)))
        elif h in (ResizeHandle.BOTTOM_LEFT, ResizeHandle.BOTTOM, ResizeHandle.BOTTOM_RIGHT):
            r.setBottom(min(bounds_h - 1, max(pos.y(), r.top() + MIN_SELECTION_SIZE)))

        if self.snap_enabled:
            r = self.apply_snap(r)

        self.rect = r.normalized()
        return self.rect

    def end_resize(self) -> None:
        self.resizing = False
        self.resize_handle = ResizeHandle.NONE

    # ── 智能框选（pending） ────────────────
    def set_pending(self, rect: QRect) -> None:
        self.pending_rect = rect

    def clear_pending(self) -> None:
        self.pending_rect = QRect()

    def apply_pending(self) -> bool:
        """单击命中候选窗口 → 直接成为正式选区。"""
        if not self.pending_rect.isValid():
            return False
        self.rect = QRect(self.pending_rect).intersected(self.screen_rect)
        self.clear_pending()
        if self.rect.width() < 3 or self.rect.height() < 3:
            return False
        self.selecting = False
        self.selected = True
        self.start_pos = self.rect.topLeft()
        self.end_pos = self.rect.bottomRight()
        return True

    # ── 拖动（非编辑模式） ────────────────────
    def begin_move(self, pos: QPoint) -> None:
        self.moving = True
        self._move_start = pos
        self._move_origin = self.rect.topLeft()

    def update_move(self, pos: QPoint, bounds_w: int, bounds_h: int) -> QRect:
        delta = pos - self._move_start
        tl = self._move_origin + delta
        x = max(0, min(tl.x(), bounds_w - self.rect.width()))
        y = max(0, min(tl.y(), bounds_h - self.rect.height()))
        self.rect.moveTo(x, y)
        return self.rect

    def end_move(self) -> None:
        self.moving = False

    # ── 吸附 ──────────────────────────────────
    def apply_snap(self, rect: QRect) -> QRect:
        t = self.snap_threshold
        g = self.screen_rect
        if abs(rect.left() - g.left()) < t:
            rect.setLeft(g.left())
        if abs(rect.top() - g.top()) < t:
            rect.setTop(g.top())
        if abs(rect.right() - g.right()) < t:
            rect.setRight(g.right())
        if abs(rect.bottom() - g.bottom()) < t:
            rect.setBottom(g.bottom())
        return rect

    # ── 重置 ──────────────────────────────────
    def reset(self) -> None:
        self.selected = False
        self.selecting = False
        self.moving = False
        self.resizing = False
        self.resize_handle = ResizeHandle.NONE
        self.rect = QRect()
        self.clear_pending()









