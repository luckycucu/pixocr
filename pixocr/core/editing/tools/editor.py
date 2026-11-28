# pixocr/core/editing/tools/editor.py
"""
截图标注编辑 — 工具枚举 & 撤销/重做命令
"""
from __future__ import annotations

from enum import Enum, auto
from typing import TYPE_CHECKING

from PySide6.QtGui import QUndoCommand

if TYPE_CHECKING:
    from pixocr.core.editing.edit_controller import EditController


class DrawTool(Enum):
    NONE = auto()
    SHAPE = auto()
    ARROW = auto()
    TEXT = auto()
    MARKER = auto()
    MOSAIC = auto()
    PEN = auto()
    ERASER = auto()


# ─────────────────────────────────────────────
# 内部辅助：基于对象身份（is）查找，避免 dict 内容比较
# ─────────────────────────────────────────────
def _find_shape(shapes: list[dict], target: dict) -> int:
    """返回 target 在 shapes 中的索引，未找到返回 -1。"""
    for i, s in enumerate(shapes):
        if s is target:
            return i
    return -1


class DrawCommand(QUndoCommand):
    """绘制命令 —— 向 EditController.shapes 添加形状。"""

    def __init__(self, ctrl: "EditController", shape_data: dict):
        super().__init__(f"Draw {shape_data.get('tool', '?').name}")
        self.ctrl = ctrl
        self.shape_data = shape_data

    def redo(self):
        if _find_shape(self.ctrl.shapes, self.shape_data) == -1:
            self.ctrl.shapes.append(self.shape_data)
        self.ctrl.host.update()

    def undo(self):
        idx = _find_shape(self.ctrl.shapes, self.shape_data)
        if idx != -1:
            self.ctrl.shapes.pop(idx)
        self.ctrl.host.update()


class EraseCommand(QUndoCommand):
    """擦除命令 —— 从 EditController.shapes 移除形状。"""

    def __init__(self, ctrl: "EditController", shape_data: dict):
        super().__init__(f"Erase {shape_data.get('tool', '?').name}")
        self.ctrl = ctrl
        self.shape_data = shape_data
        # 记录位置以便 undo 时恢复；找不到时默认追加到末尾
        self.index = _find_shape(ctrl.shapes, shape_data)
        if self.index == -1:
            self.index = len(ctrl.shapes)

    def redo(self):
        idx = _find_shape(self.ctrl.shapes, self.shape_data)
        if idx != -1:
            self.ctrl.shapes.pop(idx)
        self.ctrl.host.update()

    def undo(self):
        if _find_shape(self.ctrl.shapes, self.shape_data) == -1:
            self.ctrl.shapes.insert(
                min(self.index, len(self.ctrl.shapes)), self.shape_data
            )
        self.ctrl.host.update()


class ClearAllCommand(QUndoCommand):
    """清空命令 —— 移除全部标注（可撤销恢复）。"""

    def __init__(self, ctrl: "EditController"):
        super().__init__("Clear all annotations")
        self.ctrl = ctrl
        # 浅拷贝快照（保留对象引用），undo 时恢复
        self.snapshot = list(ctrl.shapes)
        self._prev_marker_current: int | None = None

    def clear_markers(self):
        # 清空后标记编号回到起始值（t1.py 行为）；撤销时恢复之前的编号
        if self._prev_marker_current is None:
            self._prev_marker_current = self.ctrl.marker_current_number

    def redo(self):
        self.clear_markers()
        self.ctrl.shapes.clear()
        self.ctrl.marker_current_number = self.ctrl.marker_start_value
        self.ctrl.host.update()

    def undo(self):
        if len(self.snapshot) > len(self.ctrl.shapes):
            self.ctrl.shapes[:] = self.snapshot
        else:
            for shape in self.snapshot:
                if _find_shape(self.ctrl.shapes, shape) == -1:
                    self.ctrl.shapes.append(shape)
        if self._prev_marker_current is not None:
            self.ctrl.marker_current_number = self._prev_marker_current
        self.ctrl.host.update()