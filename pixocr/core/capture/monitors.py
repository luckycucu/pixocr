# pixocr/core/capture/monitors.py
"""显示器枚举与虚拟桌面包围盒（物理像素坐标）。

移植自 py-shot：直接走 Win32 EnumDisplayMonitors，
返回物理像素矩形，天然支持负坐标副屏。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
from dataclasses import dataclass

if sys.platform != "win32":
    raise RuntimeError("PixOCR 截图多屏模式仅支持 Windows")

_user32 = ctypes.windll.user32
_wintypes = ctypes.wintypes


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


@dataclass(frozen=True)
class Monitor:
    handle: int
    rect: Rect


def enum_monitors() -> list[Monitor]:
    """枚举所有显示器，返回物理像素矩形（支持负坐标副屏）。"""
    monitors: list[Monitor] = []

    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        ctypes.wintypes.BOOL,
        ctypes.wintypes.HMONITOR,
        ctypes.wintypes.HDC,
        ctypes.POINTER(_wintypes.RECT),
        _wintypes.LPARAM,
    )

    def _cb(hmon, hdc, lprect, lparam):
        rc = lprect.contents
        monitors.append(Monitor(hmon, Rect(rc.left, rc.top, rc.right, rc.bottom)))
        return True

    cb = MONITORENUMPROC(_cb)
    _user32.EnumDisplayMonitors(None, None, cb, 0)
    return monitors


def bounding_box(monitors: list[Monitor]) -> Rect | None:
    """所有显示器的整体包围盒（虚拟桌面）。"""
    if not monitors:
        return None
    left = min(m.rect.left for m in monitors)
    top = min(m.rect.top for m in monitors)
    right = max(m.rect.right for m in monitors)
    bottom = max(m.rect.bottom for m in monitors)
    return Rect(left, top, right, bottom)


def monitor_at(monitors: list[Monitor], x: int, y: int) -> Monitor | None:
    """按物理坐标查找所在显示器。"""
    for m in monitors:
        if m.rect.contains(x, y):
            return m
    return None
