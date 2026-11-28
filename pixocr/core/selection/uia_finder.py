# pixocr/core/selection/uia_finder.py
"""控件元素级智能框选：Windows UI Automation 识别鼠标下的语义 UI 元素。
仅 Windows，comtypes 绑定 UIAutomationCore.dll，无编译依赖。
返回物理像素矩形的 QRect；失败一律返回 None，由调用方回退子窗口级。

策略（等效 Snow Shot 的窗口树缓存）：以光标下顶层窗口为单位，
一次性采集其 UIA 后裔元素矩形缓存，悬停时在缓存内按
「包含光标 + 面积最小」选中最具体元素；窗口切换或超时后重建。
（不用 ElementFromPoint：本程序全屏遮罩窗口会被 UIA 命中。）
"""
from __future__ import annotations

import time

from PySide6.QtCore import QRect

# ── 常量 ──────────────────────────────
TREE_DESCENDANTS = 4  # TreeScope_Descendants
MIN_SIZE = 6  # 元素矩形宽/高下限
MAX_ELEMENTS = 4000  # 单窗口元素采集上限，防性能失控
CACHE_TTL = 2.0  # 同一窗口缓存重建间隔（秒），兼容 UI 内容动态变化

_IUIA = None  # IUIAutomation 单例；None=未初始化，False=初始化失败


def _uia():
    """惰性获取 IUIAutomation 单例；非 Windows / 失败返回 None。"""
    global _IUIA
    if _IUIA is not None:
        return _IUIA or None
    try:
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation

        _IUIA = comtypes.client.CreateObject(
            CUIAutomation._reg_clsid_, interface=IUIAutomation,
        )
    except Exception:
        _IUIA = False
    return _IUIA or None


class UiaFinder:
    """在指定物理坐标处查找鼠标下的语义 UI 元素矩形。"""

    def __init__(self, exclude_winids: set[int] | None = None):
        self.exclude_winids: set[int] = set(exclude_winids or ())
        self._cache_hwnd = 0
        self._cache_built_at = 0.0
        self._cache_rects: list[QRect] = []

    def find_element_rect(self, root_hwnd: int, x: int, y: int) -> QRect | None:
        """返回物理像素的元素矩形；root_hwnd 为光标下合法顶层窗口句柄。"""
        if not root_hwnd or int(root_hwnd) in self.exclude_winids:
            return None
        now = time.monotonic()
        if (int(root_hwnd) != self._cache_hwnd
                or now - self._cache_built_at > CACHE_TTL):
            self._build_cache(root_hwnd)
        best = None
        best_area = -1
        for rect in self._cache_rects:
            if rect.contains(x, y):
                area = rect.width() * rect.height()
                if best is None or area < best_area:
                    best, best_area = rect, area
        return best

    # ── 内部 ──────────────────────────────
    def _build_cache(self, root_hwnd: int) -> None:
        """采集窗口全部后裔元素矩形；任何一步失败 → 空缓存（调用方回退）。"""
        self._cache_hwnd = int(root_hwnd)
        self._cache_built_at = time.monotonic()
        self._cache_rects = []
        uia = _uia()
        if uia is None:
            return
        try:
            root_elem = uia.ElementFromHandle(root_hwnd)
            arr = root_elem.FindAll(TREE_DESCENDANTS,
                                    uia.CreateTrueCondition())
            n = min(int(arr.length), MAX_ELEMENTS)
        except Exception:
            return
        rects = []
        for i in range(n):
            try:
                elem = arr.GetElement(i)
                if elem.CurrentIsOffscreen:
                    continue
                r = elem.CurrentBoundingRectangle
                w, h = r.right - r.left, r.bottom - r.top
                if w >= MIN_SIZE and h >= MIN_SIZE:
                    rects.append(QRect(r.left, r.top, w, h))
            except Exception:
                continue
        self._cache_rects = rects
