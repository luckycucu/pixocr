# test/paste_focus_poc.py
"""PoC：剪贴板记录「写入聚焦输入框」可行性验证（跨进程模拟真实场景）。

场景：
  1. target 进程：显示一个带输入框的目标窗口（原生 EDIT 控件 / Qt 输入框）
     并置于前台、聚焦输入框 —— 代表用户正在打字的外部程序。
  2. controller 进程（由 target 拉起，模拟 PixOCR 剪贴板窗口）：
     a. 捕获「当前前台窗口 + 焦点控件」（GetForegroundWindow / GetGUIThreadInfo）
     b. 显示自己的窗口并激活 —— 抢占焦点（等同剪贴板窗口弹出+点击）
     c. SetForegroundWindow 恢复目标窗口前台
     d. 写剪贴板 + SendInput 模拟 Ctrl+V 粘贴到目标输入框
     e. 对照组：KEYEVENTF_UNICODE 直接注入字符（不写剪贴板）
     f. 对照组：PostMessage(WM_PASTE) 直接投递粘贴消息（原生控件才有响应）
  3. 校验目标输入框最终内容是否包含各阶段期望文本。

运行：python test/paste_focus_poc.py --target native|qt
（target 会自动拉起 controller；两进程日志交错输出到同一控制台。）
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

PAYLOAD_A = "PoC写入测试ABC-123\n第二行中文ok"   # 剪贴板 + Ctrl+V（含换行/中文）
PAYLOAD_B = "UNICODE-DIRECT-注入456"            # KEYEVENTF_UNICODE 直接注入
PAYLOAD_C = "WM_PASTE-MSG789"                   # WM_PASTE 消息投递

RESULT_NAME = "result.txt"
DONE_NAME = "done.txt"


def log(tag: str, msg: str):
    print(f"[{tag}] {msg}", flush=True)


def norm(text: str) -> str:
    return (text or "").replace("\r\n", "\n").strip()


# ═══════════════════════════════════════════════════
# Win32 绑定（仅 Windows）
# ═══════════════════════════════════════════════════
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    HWND = wintypes.HWND
    UINT = wintypes.UINT
    DWORD = wintypes.DWORD
    BOOL = wintypes.BOOL
    LPCWSTR = wintypes.LPCWSTR

    # ── 常量 ──
    GA_ROOT = 2
    WM_PASTE = 0x0302
    WM_TIMER = 0x0113
    WM_DESTROY = 0x0002
    WS_OVERLAPPEDWINDOW = 0x00CF0000
    WS_VISIBLE = 0x10000000
    WS_CHILD = 0x40000000
    WS_EX_CLIENTEDGE = 0x00000200
    ES_MULTILINE = 0x0004
    ES_AUTOVSCROLL = 0x0040
    ES_WANTRETURN = 0x1000
    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    VK_CONTROL = 0x11
    VK_RETURN = 0x0D
    VK_V = 0x56
    IDC_ARROW = 32512

    # ── 结构体 ──
    PUL = ctypes.POINTER(ctypes.c_ulong)

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", DWORD), ("time", DWORD),
                    ("dwExtraInfo", PUL)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("mouseData", DWORD), ("dwFlags", DWORD),
                    ("time", DWORD), ("dwExtraInfo", PUL)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT),
                    ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", DWORD), ("u", _INPUTUNION)]

    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [("cbSize", DWORD), ("flags", DWORD),
                    ("hwndActive", HWND), ("hwndFocus", HWND),
                    ("hwndCapture", HWND), ("hwndMenuOwner", HWND),
                    ("hwndMoveSize", HWND), ("hwndCaret", HWND),
                    ("rcCaret", wintypes.RECT)]

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", UINT), ("lpfnWndProc", ctypes.WINFUNCTYPE(
                        ctypes.c_longlong, HWND, UINT, wintypes.WPARAM,
                        wintypes.LPARAM)),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", HWND),
                    ("hCursor", HWND), ("hbrBackground", HWND),
                    ("lpszMenuName", LPCWSTR), ("lpszClassName", LPCWSTR)]

    LRESULT = ctypes.c_longlong
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, HWND, UINT, wintypes.WPARAM,
                                 wintypes.LPARAM)

    # ── argtypes/restype（64 位句柄安全） ──
    user32.GetForegroundWindow.restype = HWND
    user32.SetForegroundWindow.argtypes = [HWND]
    user32.SetForegroundWindow.restype = BOOL
    user32.GetGUIThreadInfo.argtypes = [DWORD,
                                        ctypes.POINTER(GUITHREADINFO)]
    user32.GetGUIThreadInfo.restype = BOOL
    user32.GetClassNameW.argtypes = [HWND, LPCWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [HWND, LPCWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.SetFocus.argtypes = [HWND]
    user32.SetFocus.restype = HWND
    user32.PostMessageW.argtypes = [HWND, UINT, wintypes.WPARAM,
                                    wintypes.LPARAM]
    user32.PostMessageW.restype = BOOL
    user32.SendInput.argtypes = [UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = UINT
    user32.GetWindowThreadProcessId.argtypes = [HWND,
                                                ctypes.POINTER(DWORD)]
    user32.GetWindowThreadProcessId.restype = DWORD
    user32.AttachThreadInput.argtypes = [DWORD, DWORD, BOOL]
    user32.AttachThreadInput.restype = BOOL
    kernel32.GetCurrentThreadId.restype = DWORD
    user32.DefWindowProcW.argtypes = [HWND, UINT, wintypes.WPARAM,
                                      wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.argtypes = [DWORD, LPCWSTR, LPCWSTR, DWORD,
                                       ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int,
                                       HWND, HWND, wintypes.HINSTANCE,
                                       wintypes.LPVOID]
    user32.CreateWindowExW.restype = HWND
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = ctypes.c_ushort
    user32.DestroyWindow.argtypes = [HWND]
    user32.DestroyWindow.restype = BOOL
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.SetTimer.argtypes = [HWND, UINT, UINT, wintypes.LPVOID]
    user32.LoadCursorW.argtypes = [HWND, wintypes.LPVOID]
    user32.LoadCursorW.restype = HWND
    kernel32.GetModuleHandleW.argtypes = [LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    user32.OpenClipboard.argtypes = [HWND]
    user32.OpenClipboard.restype = BOOL
    user32.CloseClipboard.restype = BOOL
    user32.GetClipboardData.argtypes = [UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]

    def class_name_of(hwnd) -> str:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def focus_info() -> tuple[int, int]:
        """返回 (前台窗口, 焦点控件) 句柄。"""
        gti = GUITHREADINFO()
        gti.cbSize = ctypes.sizeof(GUITHREADINFO)
        if user32.GetGUIThreadInfo(0, ctypes.byref(gti)):
            return int(gti.hwndActive or 0), int(gti.hwndFocus or 0)
        return int(user32.GetForegroundWindow() or 0), 0

    def send_ctrl_v() -> int:
        """SendInput 注入 Ctrl+V（虚拟键方式）。"""
        def key(vk: int, down: bool) -> INPUT:
            flags = 0 if down else KEYEVENTF_KEYUP
            return INPUT(INPUT_KEYBOARD, _INPUTUNION(ki=KEYBDINPUT(
                vk, 0, flags, 0, None)))

        arr = (INPUT * 4)(key(VK_CONTROL, True), key(VK_V, True),
                          key(VK_V, False), key(VK_CONTROL, False))
        return user32.SendInput(4, arr, ctypes.sizeof(INPUT))

    def send_unicode(text: str) -> int:
        """SendInput KEYEVENTF_UNICODE 直接注入字符（不经剪贴板）。"""
        events = []

        def uni(code: int, down: bool):
            flags = KEYEVENTF_UNICODE | (0 if down else KEYEVENTF_KEYUP)
            return INPUT(INPUT_KEYBOARD, _INPUTUNION(ki=KEYBDINPUT(
                0, code, flags, 0, None)))

        for ch in text:
            if ch == "\n":
                events += [key(VK_RETURN, True), key(VK_RETURN, False)]
                continue
            if ord(ch) <= 0xFFFF:
                codes = (ord(ch),)
            else:  # 增补平面字符 → UTF-16 代理对
                v = ord(ch) - 0x10000
                codes = (0xD800 + (v >> 10), 0xDC00 + (v & 0x3FF))
            for code in codes:
                events += [uni(code, True), uni(code, False)]
        arr = (INPUT * len(events))(*events)
        return user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))

    def restore_foreground(hwnd: int, focus_hwnd: int | None = None) -> bool:
        """恢复目标窗口前台，并恢复其内部焦点控件。

        SetForegroundWindow 只恢复前台激活；被抢焦点后目标控件的键盘
        焦点不一定自动回归，需 AttachThreadInput 合并输入队列后
        SetFocus 到此前捕获的焦点控件（剪贴板管理器的标准做法）。
        """
        user32.SetForegroundWindow(hwnd)
        if focus_hwnd:
            our_tid = kernel32.GetCurrentThreadId()
            target_tid = user32.GetWindowThreadProcessId(hwnd, None)
            if user32.AttachThreadInput(our_tid, target_tid, True):
                user32.SetFocus(focus_hwnd)
                user32.AttachThreadInput(our_tid, target_tid, False)
        for _ in range(20):
            if int(user32.GetForegroundWindow() or 0) == hwnd:
                return True
            time.sleep(0.05)
        return False

    CF_UNICODETEXT = 13

    def clipboard_raw_text() -> str | None:
        """直接读 CF_UNICODETEXT 原始内容（查看换行符实况）。"""
        if not user32.OpenClipboard(None):
            return None
        try:
            h = user32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return None
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()


def wait_result(path: str, predicate, timeout: float, pump=None) -> str | None:
    """轮询结果文件直到满足条件；pump 为 Qt 事件处理回调。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pump:
            pump(0.05)
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        except OSError:
            content = ""
        if predicate(norm(content)):
            return norm(content)
        time.sleep(0.05)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return norm(f.read())
    except OSError:
        return ""


# ═══════════════════════════════════════════════════
# controller：模拟剪贴板窗口的写入动作
# ═══════════════════════════════════════════════════
def run_controller(out_dir: str, mode: str, target_hwnd: int) -> int:
    from PySide6.QtWidgets import QApplication, QWidget

    result_path = os.path.join(out_dir, RESULT_NAME)
    done_path = os.path.join(out_dir, DONE_NAME)

    app = QApplication.instance() or QApplication(sys.argv)

    def pump(seconds: float = 0.05):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)

    results = {}

    # ── a. 捕获「最后聚焦窗口 + 焦点控件」 ──
    fg, focus_hwnd = focus_info()
    ok_capture = fg == target_hwnd
    results["capture"] = ok_capture
    log("ctrl", f"a.捕获前台=0x{fg:X}(期望0x{target_hwnd:X}) "
                f"{'✓' if ok_capture else '✗'}；焦点控件=0x{focus_hwnd:X} "
                f"class={class_name_of(focus_hwnd) if focus_hwnd else '无'}")

    # ── b. 抢占焦点（模拟剪贴板窗口显示 + 点击按钮） ──
    fake = QWidget()
    fake.setWindowTitle("模拟剪贴板窗口")
    fake.resize(320, 140)
    fake.show()
    fake.raise_()
    fake.activateWindow()
    pump(0.6)
    fg2, _ = focus_info()
    results["steal"] = fg2 not in (0, target_hwnd)
    log("ctrl", f"b.抢占后前台=0x{fg2:X} class={class_name_of(fg2) if fg2 else '无'} "
                f"{'✓ 已抢占' if results['steal'] else '✗ 未抢占(目标仍在前台)'}")

    # ── c. 恢复目标窗口前台 + 焦点控件 ──
    restored = restore_foreground(target_hwnd, focus_hwnd)
    fg3, focus_hwnd3 = focus_info()
    results["restore"] = (restored and fg3 == target_hwnd
                          and focus_hwnd3 == focus_hwnd)
    log("ctrl", f"c.恢复前台={'✓' if restored else '✗'} "
                f"前台=0x{fg3:X}；焦点控件=0x{focus_hwnd3:X} "
                f"class={class_name_of(focus_hwnd3) if focus_hwnd3 else '无'}"
                f" {'✓ 已恢复原控件' if focus_hwnd3 == focus_hwnd else '✗ 焦点控件未恢复'}")

    # ── d. 剪贴板 + Ctrl+V 粘贴 ──
    app.clipboard().setText(PAYLOAD_A)
    pump(0.1)
    log("ctrl", f"  剪贴板原始内容={clipboard_raw_text()!r}")
    n = send_ctrl_v()
    final = wait_result(result_path, lambda t: "ABC-123" in t
                        and "第二行中文ok" in t, 5.0, pump)
    results["paste"] = bool(final) and "ABC-123" in final \
        and "第二行中文ok" in final
    log("ctrl", f"d.Ctrl+V粘贴 SendInput={n} {'✓' if results['paste'] else '✗'}"
                f" 当前内容={final!r}")

    # ── e. KEYEVENTF_UNICODE 直接注入（对照） ──
    restore_foreground(target_hwnd, focus_hwnd)
    n = send_unicode(PAYLOAD_B)
    final = wait_result(result_path, lambda t: t.endswith(PAYLOAD_B),
                        5.0, pump)
    results["unicode"] = bool(final) and final.endswith(PAYLOAD_B)
    log("ctrl", f"e.UNICODE注入 SendInput={n} {'✓' if results['unicode'] else '✗'}"
                f" 当前内容={final!r}")

    # ── f. WM_PASTE 消息投递（对照：仅部分原生控件支持） ──
    app.clipboard().setText(PAYLOAD_C)
    pump(0.1)
    user32.PostMessageW(focus_hwnd3, WM_PASTE, 0, 0)
    final = wait_result(result_path, lambda t: t.endswith(PAYLOAD_C),
                        3.0, pump)
    results["wmpaste"] = bool(final) and final.endswith(PAYLOAD_C)
    log("ctrl", f"f.WM_PASTE投递 {'收到响应✓' if results['wmpaste'] else '无响应（预期：仅原生控件支持）'}"
                f" 当前内容={final!r}")

    with open(done_path, "w", encoding="utf-8") as f:
        f.write("done")

    must = ["capture", "restore", "paste"]
    passed = all(results[k] for k in must)
    log("ctrl", f"结论：核心链路(捕获/恢复/Ctrl+V粘贴) "
                f"{'全部通过 ✅' if passed else '存在失败 ❌'}；"
                f"明细 {results}")
    return 0 if passed else 1


# ═══════════════════════════════════════════════════
# target：原生 EDIT 控件目标窗口
# ═══════════════════════════════════════════════════
def run_target_native(out_dir: str) -> int:
    result_path = os.path.join(out_dir, RESULT_NAME)
    done_path = os.path.join(out_dir, DONE_NAME)

    wndproc_ref = WNDPROC(0)  # 占位，真正回调在下方创建并保引用
    state = {"edit": 0, "parent": 0}

    def write_result():
        if state["edit"]:
            buf = ctypes.create_unicode_buffer(65536)
            user32.GetWindowTextW(state["edit"], buf, 65536)
            try:
                with open(result_path, "w", encoding="utf-8") as f:
                    f.write(buf.value)
            except OSError:
                pass

    def wndproc(hwnd, msg, wp, lp):
        if msg == WM_TIMER:
            write_result()
            if os.path.exists(done_path) or time.monotonic() > t_deadline:
                user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    t_start = time.monotonic()
    t_deadline = t_start + 45

    hinst = kernel32.GetModuleHandleW(None)
    proc = WNDPROC(wndproc)   # 保引用防 GC
    wc = WNDCLASSW()
    wc.lpfnWndProc = proc
    wc.lpszClassName = "PoCTargetWnd"
    wc.hCursor = user32.LoadCursorW(None, IDC_ARROW)
    wc.hbrBackground = HWND(6)  # COLOR_WINDOW + 1
    user32.RegisterClassW(ctypes.byref(wc))

    parent = user32.CreateWindowExW(
        0, wc.lpszClassName, "PoC目标(原生EDIT控件)", WS_OVERLAPPEDWINDOW | WS_VISIBLE,
        100, 100, 520, 400, None, None, hinst, None)
    edit = user32.CreateWindowExW(
        WS_EX_CLIENTEDGE, "EDIT", "",
        WS_CHILD | WS_VISIBLE | ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN,
        10, 10, 490, 340, parent, None, hinst, None)
    state["parent"] = int(parent)
    state["edit"] = int(edit)

    user32.SetForegroundWindow(parent)
    for _ in range(60):
        if int(user32.GetForegroundWindow() or 0) == int(parent):
            break
        kernel32.Sleep(50)
    user32.SetFocus(edit)
    user32.SetTimer(parent, 1, 150, None)

    fg, focus_hwnd = focus_info()
    log("tgt-native", f"目标就绪 hwnd=0x{int(parent):X} "
                      f"edit=0x{int(edit):X} class={class_name_of(edit)}；"
                      f"前台=0x{fg:X} 焦点=0x{focus_hwnd:X}")

    # 先拉起 controller（非阻塞），立即进入消息循环泵消息，
    # 否则键盘注入事件会排队到 controller 结束后才被处理
    proc = subprocess.Popen([
        sys.executable, os.path.abspath(__file__), "--controller",
        "--dir", out_dir, "--mode", "native", "--hwnd", str(int(parent)),
    ])

    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))

    code = proc.wait(timeout=10) if proc.poll() is None else proc.returncode

    try:
        with open(result_path, "r", encoding="utf-8") as f:
            log("tgt-native", f"最终输入框内容：{norm(f.read())!r}")
    except OSError:
        pass
    log("tgt-native", f"target 退出（controller 退出码={code}）")
    return code


# ═══════════════════════════════════════════════════
# target：Qt 输入框目标窗口
# ═══════════════════════════════════════════════════
def run_target_qt(out_dir: str) -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import (QApplication, QPlainTextEdit, QVBoxLayout,
                                   QWidget)

    result_path = os.path.join(out_dir, RESULT_NAME)
    done_path = os.path.join(out_dir, DONE_NAME)

    app = QApplication(sys.argv)
    win = QWidget()
    win.setWindowTitle("PoC目标(Qt输入框)")
    edit = QPlainTextEdit()
    lay = QVBoxLayout(win)
    lay.addWidget(edit)
    win.resize(520, 400)
    win.show()
    win.raise_()
    win.activateWindow()
    edit.setFocus()

    hwnd = int(win.winId())
    for _ in range(60):
        app.processEvents()
        if int(user32.GetForegroundWindow() or 0) == hwnd:
            break
        time.sleep(0.05)
    app.processEvents()

    log("tgt-qt", f"目标就绪 hwnd=0x{hwnd:X}；前台=0x{int(user32.GetForegroundWindow() or 0):X}")

    code = [1]

    def check():
        with open(result_path, "w", encoding="utf-8") as f:
            f.write(edit.toPlainText())
        if os.path.exists(done_path) or time.monotonic() > t_deadline:
            log("tgt-qt", f"最终输入框内容：{norm(edit.toPlainText())!r}")
            app.quit()

    t_deadline = time.monotonic() + 45
    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(150)

    proc = subprocess.Popen([
        sys.executable, os.path.abspath(__file__), "--controller",
        "--dir", out_dir, "--mode", "qt", "--hwnd", str(hwnd),
    ])
    app.exec()
    code[0] = proc.wait(timeout=10) if proc.poll() is None else proc.returncode
    log("tgt-qt", f"target 退出（controller 退出码={code[0]}）")
    return code[0]


def main():
    argv = sys.argv[1:]
    if "--controller" in argv:
        out_dir = argv[argv.index("--dir") + 1]
        mode = argv[argv.index("--mode") + 1]
        hwnd = int(argv[argv.index("--hwnd") + 1])
        sys.exit(run_controller(out_dir, mode, hwnd))

    mode = "native"
    if "--target" in argv:
        mode = argv[argv.index("--target") + 1]
    if sys.platform != "win32":
        print("仅支持 Windows")
        sys.exit(2)

    import shutil
    import tempfile
    out_dir = tempfile.mkdtemp(prefix="poc_paste_")
    try:
        runner = run_target_native if mode == "native" else run_target_qt
        sys.exit(runner(out_dir))
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
