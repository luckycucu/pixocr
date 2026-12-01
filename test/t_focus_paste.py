# test/t_focus_paste.py
"""剪贴板记录「写入聚焦输入框」功能测试（需真实桌面会话，窗口短暂闪现）：
- FocusTracker.capture_now 采样前台窗口与焦点控件（原生 EDIT 目标）
- WinEventHook 过滤本程序窗口：本窗口抢焦点后目标记录不被覆盖
- focus_paste.write_text 跨进程恢复焦点 + Ctrl+V 粘贴（含中文）
- ClipboardWindow 写入按钮（objectName/点击链路/flash 反馈不崩溃）
- WM_MOUSEACTIVATE 原生事件采样链路（先清空记录再触发，证明来自过滤器）
- 无目标时 write_text 返回 False；窗口无 tracker 时回退为仅复制

运行：python test/t_focus_paste.py
目标子进程由本脚本自行拉起（--target 模式），结束后自动退出。

注意：测试依赖桌面焦点不被打扰——运行期间若其他程序窗口获得前台
（用户操作机器、弹窗通知等），hook 记录会被覆盖导致恢复/粘贴断言
失败，重跑即可。宜在空闲桌面运行。
"""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 本测试依赖真实窗口平台（焦点/注入），强制 windows 并清除外部非法平台值
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

RESULT_NAME = "result.txt"
TARGET_NAME = "target.txt"
DONE_NAME = "done.txt"

CHECKS: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = ""):
    CHECKS.append((name, bool(ok)))
    print(f"[{'✓' if ok else '✗'}] {name}" + (f"  {detail}" if detail else ""),
          flush=True)


def norm(text: str) -> str:
    return (text or "").replace("\r\n", "\n").strip()


def read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


# ═══════════════════════════════════════════════════
# 目标子进程：原生 EDIT 控件窗口（代表外部普通程序）
# ═══════════════════════════════════════════════════
def run_target(out_dir: str) -> int:
    from ctypes import wintypes

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT),
                    ("lpfnWndProc", ctypes.WINFUNCTYPE(
                        ctypes.c_longlong, wintypes.HWND, wintypes.UINT,
                        wintypes.WPARAM, wintypes.LPARAM)),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HWND),
                    ("hCursor", wintypes.HWND), ("hbrBackground", wintypes.HWND),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR)]

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetFocus.argtypes = [wintypes.HWND]
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                      wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_longlong
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                       wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int,
                                       wintypes.HWND, wintypes.HWND,
                                       wintypes.HINSTANCE, wintypes.LPVOID]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.LoadCursorW.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.LoadCursorW.restype = wintypes.HWND
    kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

    result_path = os.path.join(out_dir, RESULT_NAME)
    done_path = os.path.join(out_dir, DONE_NAME)
    state = {"parent": 0, "edit": 0}

    def write_state():
        if state["edit"]:
            buf = ctypes.create_unicode_buffer(65536)
            user32.GetWindowTextW(state["edit"], buf, 65536)
            with open(result_path, "w", encoding="utf-8") as f:
                f.write(buf.value)

    def wndproc(hwnd, msg, wp, lp):
        if msg == 0x0113:  # WM_TIMER
            write_state()
            if os.path.exists(done_path) or time.monotonic() > t_deadline:
                user32.DestroyWindow(hwnd)
            return 0
        if msg == 0x0002:  # WM_DESTROY
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    t_deadline = time.monotonic() + 45
    wndproc_ref = ctypes.WINFUNCTYPE(ctypes.c_longlong, wintypes.HWND,
                                     wintypes.UINT, wintypes.WPARAM,
                                     wintypes.LPARAM)(wndproc)
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW()
    wc.lpfnWndProc = wndproc_ref
    wc.lpszClassName = "PoCFocusPasteTarget"
    wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
    wc.hbrBackground = ctypes.c_void_p(6)
    user32.RegisterClassW(ctypes.byref(wc))
    parent = user32.CreateWindowExW(
        0, wc.lpszClassName, "写入目标窗口", 0x00CF0000 | 0x10000000,
        200, 200, 480, 320, None, None, hinst, None)
    edit = user32.CreateWindowExW(
        0x200, "EDIT", "", 0x40000000 | 0x10000000 | 0x0004 | 0x0040 | 0x1000,
        10, 10, 450, 260, parent, None, hinst, None)
    state["parent"] = int(parent)
    state["edit"] = int(edit)
    with open(os.path.join(out_dir, TARGET_NAME), "w",
              encoding="utf-8") as f:
        f.write(f"{int(parent)} {int(edit)}")

    user32.SetForegroundWindow(parent)
    for _ in range(60):
        if int(user32.GetForegroundWindow() or 0) == int(parent):
            break
        kernel32.Sleep(50)
    user32.SetFocus(edit)
    user32.SetTimer(parent, 1, 120, None)
    print(f"[target] 就绪 hwnd=0x{int(parent):X} edit=0x{int(edit):X}",
          flush=True)

    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return 0


# ═══════════════════════════════════════════════════
# 主测试
# ═══════════════════════════════════════════════════
def main() -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QWidget

    from pixocr.core.focus_paste import FocusTracker, write_text
    from pixocr.ui.clipboard_window import ClipboardWindow, ClipboardCard
    from pixocr.utils.clipboard_history import ClipboardHistoryStore

    app = QApplication.instance() or QApplication(sys.argv)

    out_dir = tempfile.mkdtemp(prefix="pixocr_test_focus_paste_")
    result_path = os.path.join(out_dir, RESULT_NAME)
    target_path = os.path.join(out_dir, TARGET_NAME)
    done_path = os.path.join(out_dir, DONE_NAME)

    proc = subprocess.Popen([sys.executable, os.path.abspath(__file__),
                             "--target", out_dir])
    code = 1
    try:
        # 读取目标窗口句柄并等其就绪（成为前台）
        target_hwnd = edit_hwnd = 0
        for _ in range(100):
            parts = read_text(target_path).split()
            if len(parts) == 2:
                target_hwnd, edit_hwnd = int(parts[0]), int(parts[1])
                break
            app.processEvents()
            time.sleep(0.05)
        check("目标窗口就绪", target_hwnd > 0)

        fg = FocusTracker()
        fg.start()

        # ── 1. capture_now 采样前台窗口与焦点控件 ──
        ok = fg.capture_now()
        hwnd, focus = fg.target()
        check("capture_now 采样前台", ok and hwnd == target_hwnd,
              f"hwnd=0x{hwnd:X}")
        check("焦点控件为目标输入框", focus == edit_hwnd,
              f"focus=0x{focus:X}")

        # ── 2. 本程序窗口抢焦点后 hook 不覆盖目标 ──
        fake = QWidget()
        fake.setWindowTitle("模拟剪贴板窗口")
        fake.resize(300, 120)
        fake.show()
        fake.raise_()
        fake.activateWindow()
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 1.0:
            app.processEvents()
            time.sleep(0.02)
        check("hook 过滤本程序窗口", fg.target()[0] == target_hwnd,
              f"target=0x{fg.target()[0]:X}")

        # ── 3. write_text 跨进程粘贴 ──
        payload1 = "核心链路-写入测试✓"
        ok = write_text(payload1, fg)
        got1 = wait_contains(app, result_path, payload1)
        check("write_text 恢复焦点并粘贴", ok and payload1 in got1,
              f"内容={got1!r}")

        payload2 = "第二段-追加中文ABC123"
        ok = write_text(payload2, fg)
        got2 = wait_endswith(app, result_path, payload2)
        check("write_text 二次写入追加", ok and got2.endswith(payload2),
              f"内容={got2!r}")

        # ── 4. 无目标 tracker：write_text 返回 False ──
        empty = FocusTracker()
        check("无目标 write_text 返回 False", not write_text("x", empty))

        # ── 5. WM_MOUSEACTIVATE 原生事件采样链路 ──
        user32 = ctypes.windll.user32
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                        ctypes.c_void_p, ctypes.c_void_p]
        win = ClipboardWindow(ClipboardHistoryStore(out_dir), tracker=fg)
        win.reload()
        # 模拟「用户切到目标程序 → 点击本窗口」：恢复目标前台后清空记录，
        # 触发 WM_MOUSEACTIVATE，验证采样由过滤器完成
        user32.SetForegroundWindow(ctypes.c_void_p(target_hwnd))
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 1.0:
            app.processEvents()
            time.sleep(0.02)
        fg._hwnd = 0
        fg._focus = 0
        user32.PostMessageW(ctypes.c_void_p(int(win.winId())), 0x0021,
                            None, None)
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 1.0:
            app.processEvents()
            time.sleep(0.02)
        check("WM_MOUSEACTIVATE 采样链路", fg.target()[0] == target_hwnd,
              f"target=0x{fg.target()[0]:X}")

        # ── 6. ClipboardWindow 写入按钮与点击链路 ──
        store = ClipboardHistoryStore(out_dir)
        store.append(payload1, "2026-01-01 00:00:00")
        win.reload()
        card = next((w for w in _cards(win)
                     if isinstance(w, ClipboardCard)), None)
        check("卡片含写入按钮", card is not None
              and card.write_btn is not None
              and card.write_btn.objectName() == "cardWriteBtn")
        card.write_btn.click()  # 完整点击链路：emit→写入→flash
        got3 = wait_contains(app, result_path, payload1)
        check("卡片写入按钮粘贴到目标", payload1 in got3,
              f"内容={got3!r}")

        # ── 7. 无 tracker 窗口回退为仅复制 ──
        win2 = ClipboardWindow(ClipboardHistoryStore(out_dir), tracker=None)
        win2.reload()
        card2 = next((w for w in _cards(win2)
                      if isinstance(w, ClipboardCard)), None)
        fallback = "回退复制测试文本"
        store.append(fallback, "2026-01-01 00:00:01")
        win2.reload()
        card2 = next((w for w in _cards(win2)
                      if isinstance(w, ClipboardCard)
                      and w.edit.toPlainText() == fallback), None)
        card2.write_btn.click()
        t0 = time.perf_counter()
        while (time.perf_counter() - t0 < 2.0
               and app.clipboard().text() != fallback):
            app.processEvents()
            time.sleep(0.02)
        check("无 tracker 回退为仅复制",
              app.clipboard().text() == fallback)

        for w in (win, win2, fake):
            w.deleteLater()
        app.processEvents()

        with open(done_path, "w", encoding="utf-8") as f:
            f.write("done")
        code = 0 if all(ok for _, ok in CHECKS) else 1
    finally:
        proc.wait(timeout=10)
        shutil.rmtree(out_dir, ignore_errors=True)

    failed = [name for name, ok in CHECKS if not ok]
    print(f"\n结果：{len(CHECKS) - len(failed)}/{len(CHECKS)} 项通过"
          + (f"；失败：{failed}" if failed else ""))
    return code


def _cards(win) -> list:
    lay = win._hist_list
    return [lay.itemAt(i).widget() for i in range(lay.count())]


def _wait_result(app, result_path: str, predicate, timeout: float) -> str:
    t0 = time.perf_counter()
    content = ""
    while time.perf_counter() - t0 < timeout:
        app.processEvents()
        content = norm(read_text(result_path))
        if predicate(content):
            return content
        time.sleep(0.05)
    return content


def wait_contains(app, result_path: str, text: str) -> str:
    return _wait_result(app, result_path, lambda t: text in t, 5.0)


def wait_endswith(app, result_path: str, text: str) -> str:
    return _wait_result(app, result_path, lambda t: t.endswith(text), 5.0)


if __name__ == "__main__":
    if "--target" in sys.argv:
        sys.exit(run_target(sys.argv[sys.argv.index("--target") + 1]))
    sys.exit(main())
