# pixocr/core/selection/window_finder.py
"""智能框选：窗口级识别鼠标下的顶层窗口。
仅 Windows，ctypes 调用 Win32 API，无第三方依赖。
返回物理像素矩形的 QRect，逻辑坐标换算由调用方完成。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QRect

# 回调类型：BOOL CALLBACK EnumChildProc(HWND, LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HWND, wintypes.LPARAM,
)

try:
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
except AttributeError:  # 非 Windows
    user32 = None
    dwmapi = None


# ── 常量 ──────────────────────────────
GW_HWNDNEXT = 2
GA_ROOT = 2

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TRANSPARENT = 0x00000020

DWMWA_CLOAKED = 14

# 不可捕获的桌面系统窗口类
_IGNORED_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Shell_TrayWindow",
}

# 子窗口级：透明 / 系统层 / 无意义命中的窗口类
_CHILD_IGNORED_CLASSES = {
    "Tooltips_class32",  # 工具提示
    "MSAAACC",  # 无障碍层（不可见）
    "Windows.UI.Composition.DesktopWindowContentBridge",  # UWP 透明桥（矩形=全窗）
    "DirectUIHWND",  # Chrome 等透明覆盖层
    "IME",  # 输入法窗口
    "MSCTFIME UI",  # 文本服务
    "ScrollBar",  # 滚动条
}

if user32 is not None:
    _p_from_point = user32.WindowFromPoint
    _p_from_point.restype = wintypes.HWND
    _p_from_point.argtypes = [wintypes.POINT]

    _p_ancestor = user32.GetAncestor
    _p_ancestor.restype = wintypes.HWND
    _p_ancestor.argtypes = [wintypes.HWND, wintypes.UINT]

    _p_get_window = user32.GetWindow
    _p_get_window.restype = wintypes.HWND
    _p_get_window.argtypes = [wintypes.HWND, wintypes.UINT]

    _p_is_window_visible = user32.IsWindowVisible
    _p_is_window_visible.restype = wintypes.BOOL
    _p_is_window_visible.argtypes = [wintypes.HWND]

    _p_is_window_enabled = user32.IsWindowEnabled
    _p_is_window_enabled.restype = wintypes.BOOL
    _p_is_window_enabled.argtypes = [wintypes.HWND]

    _p_get_parent = user32.GetParent
    _p_get_parent.restype = wintypes.HWND
    _p_get_parent.argtypes = [wintypes.HWND]

    _p_enum_child_windows = user32.EnumChildWindows
    _p_enum_child_windows.restype = wintypes.BOOL
    _p_enum_child_windows.argtypes = [wintypes.HWND, WNDENUMPROC,
                                      wintypes.LPARAM]

    _p_get_window_rect = user32.GetWindowRect
    _p_get_window_rect.restype = wintypes.BOOL
    _p_get_window_rect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

    _p_get_client_rect = user32.GetClientRect
    _p_get_client_rect.restype = wintypes.BOOL
    _p_get_client_rect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

    _p_client_to_screen = user32.ClientToScreen
    _p_client_to_screen.restype = wintypes.BOOL
    _p_client_to_screen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]

    _p_get_window_long = user32.GetWindowLongW
    _p_get_window_long.restype = wintypes.LONG
    _p_get_window_long.argtypes = [wintypes.HWND, ctypes.c_int]

    _p_get_class_name = user32.GetClassNameW
    _p_get_class_name.restype = ctypes.c_int
    _p_get_class_name.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    _p_dwm_get_attr = dwmapi.DwmGetWindowAttribute
    _p_dwm_get_attr.restype = ctypes.HRESULT
    _p_dwm_get_attr.argtypes = [wintypes.HWND, wintypes.DWORD,
                                ctypes.c_void_p, wintypes.DWORD]


class WindowFinder:
    """在指定物理坐标处查找可捕获的窗口级矩形。"""

    MIN_SIZE = 8  # 窗口矩形过小时视为无效
    CHILD_MIN_SIZE = 5  # 子窗口级（控件）矩形更小阈值（列表项等）
    MAX_CHILD_DEPTH = 64  # 子窗口下钻深度上限

    def __init__(self, exclude_winids: set[int] | None = None):
        self.exclude_winids: set[int] = set(exclude_winids or ())

    def find_window_rect(
        self,
        x: int,
        y: int,
        include_titlebar: bool = True,
    ) -> QRect | None:
        """返回物理像素的窗口矩形；找不到返回 None。"""
        if user32 is None:
            return None

        hwnd = self._next_valid_window(x, y)
        if not hwnd:
            return None
        return self._rect_of(hwnd, include_titlebar)

    def window_at(self, x: int, y: int) -> int:
        """返回物理坐标处合法顶层窗口句柄（含自身排除/可见性校验）。"""
        return self._next_valid_window(x, y)

    def find_control_rect(
        self,
        x: int,
        y: int,
        include_titlebar: bool = True,
    ) -> QRect | None:
        """返回物理像素的子窗口级（控件）矩形；无合法控件时回退窗口级。"""
        if user32 is None:
            return None

        root = self._next_valid_window(x, y)
        if not root:
            return None

        child = self._next_valid_child(root, wintypes.POINT(x, y))
        if child and child != root:
            r = wintypes.RECT()
            if _p_get_window_rect(child, ctypes.byref(r)):
                rect = QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)
                if (rect.width() >= self.CHILD_MIN_SIZE
                        and rect.height() >= self.CHILD_MIN_SIZE):
                    return rect
        return self._rect_of(root, include_titlebar)

    # ── 内部 ──────────────────────────────
    def _rect_of(self, hwnd, include_titlebar: bool) -> QRect | None:
        if include_titlebar:
            r = wintypes.RECT()
            if not _p_get_window_rect(hwnd, ctypes.byref(r)):
                return None
        else:
            # 客户区：GetClientRect + ClientToScreen（最大化窗口有 DWM 隐藏边框误差，可接受）
            cr = wintypes.RECT()
            if not _p_get_client_rect(hwnd, ctypes.byref(cr)):
                return None
            pt = wintypes.POINT(cr.left, cr.top)
            if not _p_client_to_screen(hwnd, ctypes.byref(pt)):
                return None
            r = wintypes.RECT(pt.x, pt.y, pt.x + cr.right - cr.left,
                              pt.y + cr.bottom - cr.top)
        rect = QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)
        if rect.width() < self.MIN_SIZE or rect.height() < self.MIN_SIZE:
            return None
        return rect

    def _next_valid_window(self, x: int, y: int):
        """从鼠标点处窗口开始沿 Z 序向下遍历，返回第一个合法且包含该点的顶层窗口。

        WindowFromPoint 常命中本程序自身的全屏遮罩；GW_HWNDNEXT 只是按
        Z 序逐个下移，不会限定"包含该点"，必须用矩形包含关系过滤，
        否则高亮会停留在 Z 序最靠前的窗口而不跟随鼠标。
        """
        pt = wintypes.POINT(x, y)
        hwnd = _p_from_point(pt)
        while hwnd:
            root = _p_ancestor(hwnd, GA_ROOT) or hwnd
            if self._is_valid(root) and self._contains_point(root, pt):
                return root
            if hwnd == root:
                hwnd = _p_get_window(hwnd, GW_HWNDNEXT)
            else:
                hwnd = root
        return 0

    @staticmethod
    def _contains_point(hwnd, pt) -> bool:
        r = wintypes.RECT()
        if not _p_get_window_rect(hwnd, ctypes.byref(r)):
            return False
        return (r.left <= pt.x < r.right) and (r.top <= pt.y < r.bottom)

    def _next_valid_child(self, parent, pt):
        """用 EnumChildWindows 收集所有含点且合法的后裔（Z 序遍历），
        取深度最深者（同深度取 Z 序最前）。GetWindow 系列枚举不可靠，
        会漏子窗口导致回退整窗，故不用。"""
        best = [0]
        best_depth = [0]

        def _cb(hwnd, lparam):
            if self._is_valid_child(hwnd) and self._contains_point(hwnd, pt):
                d = self._depth_of(hwnd)
                if best[0] == 0 or d > best_depth[0]:
                    best[0] = hwnd
                    best_depth[0] = d
            return True

        proc = WNDENUMPROC(_cb)
        if _p_enum_child_windows(parent, proc, 0):
            return best[0]
        return 0

    def _depth_of(self, hwnd) -> int:
        d = 0
        p = _p_get_parent(hwnd)
        while p and d < self.MAX_CHILD_DEPTH:
            p = _p_get_parent(p)
            d += 1
        return d

    def _is_valid_child(self, hwnd) -> bool:
        """子窗口校验：不排除 WS_EX_TRANSPARENT（合成层/渲染层常态）。"""
        if not hwnd or not _p_is_window_visible(hwnd):
            return False
        if int(hwnd) in self.exclude_winids:
            return False
        if not _p_is_window_enabled(hwnd):
            return False
        ex_style = _p_get_window_long(hwnd, GWL_EXSTYLE) or 0
        if ex_style & WS_EX_TOOLWINDOW:
            return False
        return self._class_name(hwnd) not in _CHILD_IGNORED_CLASSES

    def _is_valid(self, hwnd) -> bool:
        if not hwnd or not _p_is_window_visible(hwnd):
            return False
        if int(hwnd) in self.exclude_winids:
            return False
        ex_style = _p_get_window_long(hwnd, GWL_EXSTYLE) or 0
        if ex_style & WS_EX_TOOLWINDOW:
            return False
        if ex_style & WS_EX_TRANSPARENT:
            return False
        cls = self._class_name(hwnd)
        if cls in _IGNORED_CLASSES:
            return False
        # PixOCR 为当前窗口类前缀；XSnip/XPin 为历史版本前缀，一并排除以兼容升级场景
        if cls.startswith(("XSnip", "XPin", "PixOCR")):
            return False
        if self._is_cloaked(hwnd):
            return False
        return True

    @staticmethod
    def _class_name(hwnd) -> str:
        buf = ctypes.create_unicode_buffer(256)
        _p_get_class_name(hwnd, buf, 256)
        return buf.value

    @staticmethod
    def _is_cloaked(hwnd) -> bool:
        try:
            cloak = wintypes.DWORD(0)
            _p_dwm_get_attr(hwnd, DWMWA_CLOAKED, ctypes.byref(cloak),
                            ctypes.sizeof(cloak))
            return bool(cloak.value)
        except Exception:
            return False