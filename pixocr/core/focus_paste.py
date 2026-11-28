# pixocr/core/focus_paste.py
"""跨进程焦点跟踪与写入：剪贴板记录「写入聚焦输入框」。

原理（剪贴板管理器的标准做法，仅 Windows，纯 ctypes 无新增依赖）：
- FocusTracker：SetWinEventHook(EVENT_SYSTEM_FOREGROUND) 持续记录
  「最后一个非本程序前台窗口 + 其焦点控件」（GetGUIThreadInfo）；
  窗口显示前可用 capture_now() 立即采样兜底。
- write_text()：恢复目标窗口前台并回到原焦点控件（SetForegroundWindow
  + AttachThreadInput/SetFocus），写剪贴板后 SendInput 模拟 Ctrl+V，
  由目标程序自行从剪贴板读取粘贴到光标处。

兼容性：常规 Win32/Qt/浏览器/办公软件均可用；管理员窗口因 UIPI
静默失败（SendInput 无返回错误），属已知限制。
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

from PySide6.QtWidgets import QApplication

if sys.platform == "win32":
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    HWND = wintypes.HWND
    UINT = wintypes.UINT
    DWORD = wintypes.DWORD
    BOOL = wintypes.BOOL
    LONG = wintypes.LONG

    EVENT_SYSTEM_FOREGROUND = 0x0003
    WINEVENT_OUTOFCONTEXT = 0x0000
    OBJID_WINDOW = 0

    # WinEventProc 回调：BOOL CALLBACK(*func)(HWINEVENTHOOK hHook, DWORD event,
    #   HWND hwnd, LONG idObject, LONG idChild, DWORD idEventThread,
    #   DWORD dwmsEventTime)
    WINEVENTPROC = ctypes.WINFUNCTYPE(
        None, wintypes.HANDLE, DWORD, HWND, LONG, LONG, DWORD, DWORD,
    )

    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", DWORD), ("flags", DWORD),
            ("hwndActive", HWND), ("hwndFocus", HWND),
            ("hwndCapture", HWND), ("hwndMenuOwner", HWND),
            ("hwndMoveSize", HWND), ("hwndCaret", HWND),
            ("rcCaret", wintypes.RECT),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
            ("dwFlags", DWORD), ("time", DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long), ("dy", ctypes.c_long),
            ("mouseData", DWORD), ("dwFlags", DWORD),
            ("time", DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT),
                    ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", DWORD), ("u", _INPUTUNION)]

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    VK_CONTROL = 0x11
    VK_V = 0x56

    # ── argtypes/restype（64 位句柄安全） ──
    user32.GetForegroundWindow.restype = HWND
    user32.SetForegroundWindow.argtypes = [HWND]
    user32.SetForegroundWindow.restype = BOOL
    user32.GetGUIThreadInfo.argtypes = [DWORD,
                                        ctypes.POINTER(GUITHREADINFO)]
    user32.GetGUIThreadInfo.restype = BOOL
    user32.IsWindow.argtypes = [HWND]
    user32.IsWindow.restype = BOOL
    user32.GetWindowThreadProcessId.argtypes = [HWND,
                                                ctypes.POINTER(DWORD)]
    user32.GetWindowThreadProcessId.restype = DWORD
    user32.AttachThreadInput.argtypes = [DWORD, DWORD, BOOL]
    user32.AttachThreadInput.restype = BOOL
    user32.SetFocus.argtypes = [HWND]
    user32.SetFocus.restype = HWND
    user32.SendInput.argtypes = [UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = UINT
    user32.SetWinEventHook.argtypes = [DWORD, DWORD, DWORD, WINEVENTPROC,
                                       DWORD, DWORD, DWORD]
    user32.SetWinEventHook.restype = wintypes.HANDLE
    user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
    user32.UnhookWinEvent.restype = BOOL
    kernel32.GetCurrentThreadId.restype = DWORD

    INPUT_SIZE = ctypes.sizeof(INPUT)
else:
    user32 = None


# 恢复前台后的校验参数：轮询等待目标窗口接管前台
RESTORE_TIMEOUT_S = 0.3
RESTORE_STEP_S = 0.02
# 恢复成功到注入按键的缓冲，规避个别程序焦点切换处理慢
SETTLE_S = 0.03


def _thread_of(hwnd: int) -> int:
    return user32.GetWindowThreadProcessId(hwnd, None)


def _own_pid() -> int:
    return os.getpid()


def _focus_control_of(tid: int) -> int:
    """返回线程内当前键盘焦点控件句柄（GetGUIThreadInfo）。"""
    gti = GUITHREADINFO()
    gti.cbSize = ctypes.sizeof(GUITHREADINFO)
    if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)):
        return int(gti.hwndFocus or 0)
    return 0


def send_paste() -> bool:
    """SendInput 注入 Ctrl+V（虚拟键方式，注入到当前前台窗口）。"""
    def key(vk: int, down: bool) -> INPUT:
        flags = 0 if down else KEYEVENTF_KEYUP
        return INPUT(INPUT_KEYBOARD,
                     _INPUTUNION(ki=KEYBDINPUT(vk, 0, flags, 0, None)))

    arr = (INPUT * 4)(key(VK_CONTROL, True), key(VK_V, True),
                      key(VK_V, False), key(VK_CONTROL, False))
    return user32.SendInput(4, arr, INPUT_SIZE) == 4


class FocusTracker:
    """跟踪「最后非本程序前台窗口 + 焦点控件」，供写入时恢复。

    EVENT_SYSTEM_FOREGROUND 钩子覆盖热键/托盘打开窗口、窗口已开切走
    再切回等全部场景（本程序窗口成为前台时按进程号过滤跳过）；
    capture_now() 在窗口显示/激活前调用可采样到更精确的焦点状态。
    """

    def __init__(self):
        self._hwnd = 0        # 最后非本程序前台顶层窗口
        self._focus = 0       # 该窗口当时的焦点控件
        self._hook = None
        self._proc = WINEVENTPROC(self._on_foreground)  # 保引用防 GC

    # ── 生命周期 ──
    def start(self):
        """安装前台切换钩子（非 Windows 或失败静默跳过）。"""
        if user32 is None or self._hook is not None:
            return
        self._hook = user32.SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND,
            0, self._proc, 0, 0, WINEVENT_OUTOFCONTEXT)

    def stop(self):
        """卸载钩子（应用退出时调用）。"""
        if self._hook is not None:
            user32.UnhookWinEvent(self._hook)
            self._hook = None

    # ── 目标采样 ──
    def _on_foreground(self, _hook, _event, hwnd, id_object, _id_child,
                       event_thread, _time):
        if id_object != OBJID_WINDOW or not hwnd:
            return
        if _thread_of(hwnd) == 0 or _own_pid() == _pid_of(hwnd):
            return  # 本程序窗口成为前台：保持上一个目标不变
        self._hwnd = int(hwnd)
        self._focus = _focus_control_of(event_thread)

    def capture_now(self) -> bool:
        """立即采样当前前台窗口（在显示/激活本程序窗口前调用）。

        比钩子更精确：此时目标线程仍持焦点，焦点控件一定是
        用户正在使用的输入框。返回是否成功记录。
        """
        if user32 is None:
            return False
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd or _pid_of(hwnd) == _own_pid():
            return False
        self._hwnd = hwnd
        self._focus = _focus_control_of(_thread_of(hwnd))
        return True

    def target(self) -> tuple[int, int]:
        """返回 (前台窗口, 焦点控件)；目标已失效时返回 (0, 0)。"""
        if not self._hwnd or not user32.IsWindow(self._hwnd):
            return 0, 0
        return self._hwnd, self._focus

    def has_target(self) -> bool:
        return bool(self.target()[0])

    # ── 恢复与写入 ──
    def restore(self) -> bool:
        """恢复目标窗口前台并回到原焦点控件。

        SetForegroundWindow 只恢复激活；焦点控件需 AttachThreadInput
        合并输入队列后显式 SetFocus 回去，否则粘贴可能落空。
        """
        hwnd, focus = self.target()
        if not hwnd:
            return False
        user32.SetForegroundWindow(hwnd)
        if focus and user32.IsWindow(focus):
            our_tid = kernel32.GetCurrentThreadId()
            target_tid = _thread_of(hwnd)
            if user32.AttachThreadInput(our_tid, target_tid, True):
                user32.SetFocus(focus)
                user32.AttachThreadInput(our_tid, target_tid, False)
        deadline = time.monotonic() + RESTORE_TIMEOUT_S
        while time.monotonic() < deadline:
            if int(user32.GetForegroundWindow() or 0) == hwnd:
                time.sleep(SETTLE_S)
                return True
            time.sleep(RESTORE_STEP_S)
        return False


def _pid_of(hwnd: int) -> int:
    pid = DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def write_text(text: str, tracker: FocusTracker) -> bool:
    """把文本写入「最后聚焦的输入框」：恢复前台 → 写剪贴板 → Ctrl+V。

    恢复失败（目标已关闭/权限不足等）返回 False，调用方回退为仅复制。
    注意 UIPI：目标是管理员窗口时注入静默失败且无法检测。
    """
    if user32 is None or not text:
        return False
    if not tracker.restore():
        return False
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return False
    clipboard.setText(text)
    return send_paste()
