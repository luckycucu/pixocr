# test/t_trim_working_set.py
"""内存回收回归测试：trim_working_set() 必须**真的**回收 RSS。

背景：本函数此前用 SetProcessWorkingSetSize(hProcess, -1, -1)，该调用在
Win10/11 上**恒返回 FALSE 且完全不回收**（实测连续 8 轮 RSS 变化 0.0MB），
等于空转。现改用 psapi!EmptyWorkingSet。

本测试刻意用「脏页 + 及时释放」制造 RSS 峰值，再要求 trim 把 RSS 压下去；
若有人把实现改回失效接口，这里会失败。

运行：python test/t_trim_working_set.py
"""
import os
import sys
import ctypes
import gc
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEvent

from pixocr.utils.utils import trim_working_set


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


_k32 = ctypes.windll.kernel32
_fn = getattr(_k32, "K32GetProcessMemoryInfo", None) \
    or ctypes.windll.psapi.GetProcessMemoryInfo
_fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
_fn.restype = wintypes.BOOL
_H = wintypes.HANDLE(_k32.GetCurrentProcess())


def rss_mb() -> float:
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    if not _fn(_H, ctypes.byref(pmc), pmc.cb):
        return -1.0
    return pmc.WorkingSetSize / (1024 * 1024)


def drain(app, rounds: int = 6) -> None:
    for _ in range(rounds):
        app.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def main() -> int:
    if sys.platform != "win32":
        print("[skip] 非 Windows，跳过")
        return 0

    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    failures = []

    # ---- 1. API 必须报告成功（旧实现恒返回 False）----
    gc.collect()
    drain(app)
    ok = trim_working_set()
    print("[trim] trim_working_set() 返回 %s" % ok)
    if not ok:
        failures.append(
            "trim_working_set() 返回 False —— 多半退回失效的 "
            "SetProcessWorkingSetSize(-1,-1)")

    # ---- 2. 必须真的把 RSS 压下去 ----
    # 制造 ~256MB 脏页并释放：堆会保留这些页，RSS 不回落
    ballast = []
    for _ in range(4):
        b = bytearray(64 * 1024 * 1024)
        for off in range(0, len(b), 4096):
            b[off] = 1
        ballast.append(b)
    r_peak = rss_mb()
    ballast.clear()
    del ballast
    gc.collect()
    drain(app)
    r_before = rss_mb()
    print("[trim] 脏页峰值 RSS %.1f MB -> 释放后（未回收）%.1f MB"
          % (r_peak, r_before))
    if r_peak < 150:
        print("[trim] 提示: 峰值 RSS 仅 %.1f MB，回收效果难以断言（跳过判定）"
              % r_peak)

    t0 = time.perf_counter()
    trim_working_set()
    cost_ms = (time.perf_counter() - t0) * 1000
    time.sleep(0.2)
    r_after = rss_mb()
    reclaimed = r_before - r_after
    print("[trim] trim 后 RSS %.1f MB（回收 %.1f MB，耗时 %.1f ms）"
          % (r_after, reclaimed, cost_ms))

    if r_peak >= 150:
        if reclaimed < 32:
            failures.append(
                "trim 未实质回收 RSS：仅 %.1f MB（期望 >= 32MB，"
                "峰值 %.1f MB）" % (reclaimed, r_before))
        else:
            print("[trim] OK: 回收 %.1f MB" % reclaimed)
        if cost_ms > 400:
            failures.append("trim 耗时 %.1f ms 过长（期望 <= 400ms）" % cost_ms)
        else:
            print("[trim] OK: 耗时 %.1f ms" % cost_ms)

    # ---- 3. 反复调用必须安全且不泄漏（预热/会话结束都会调）----
    gc.collect()
    drain(app)
    r0 = rss_mb()
    for _ in range(5):
        trim_working_set()
    gc.collect()
    drain(app)
    r1 = rss_mb()
    print("[trim] 连续 5 次后 RSS %.1f -> %.1f MB" % (r0, r1))
    if r1 > r0 + 64:
        failures.append("连续 trim 后 RSS 反而上涨 %.1f MB" % (r1 - r0))

    print()
    if failures:
        for f in failures:
            print("[FAIL] %s" % f)
        return 1
    print("内存回收回归测试通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())