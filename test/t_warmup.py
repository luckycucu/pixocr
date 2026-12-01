# test/t_warmup.py
"""截图热路径预热回归测试（自比较：同一脚本分别以冷/热两种模式跑）。

验证目标（实测基线，双屏 5120x1600）：

    冷进程首次「抓帧→构造→显示」   ~457ms
    预热后首次                      ~100ms
    稳态每次                       ~100ms（预热不得拖慢稳态）
    预热+回收后闲置 RSS             应显著回落（不高于冷进程启动后）

用法：
    python test/t_warmup.py          # 自动跑冷/热两轮并比较
    python test/t_warmup.py --child cold|warm   # 单轮（供父进程调用）
"""
import os
import sys
import time
import ctypes
import subprocess
import json
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"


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
    p = _PMC()
    p.cb = ctypes.sizeof(_PMC)
    if not _fn(_H, ctypes.byref(p), p.cb):
        return -1.0
    return p.WorkingSetSize / (1024 * 1024)


# ── 阈值（留足余量，避免 CI/不同机器抖动误报）──────────────────────────
COLD_FIRST_MIN_MS = 250.0   # 冷进程首次应显著偏高（证明惩罚真实存在）
WARM_FIRST_MAX_MS = 200.0   # 预热后首次必须落到这个水平以下
STEADY_MAX_MS = 260.0       # 稳态每次（含抓帧+构造+显示）
WARM_IDLE_RSS_MAX_MB = 90.0  # 预热并回收后的闲置 RSS 上限


def run_child(mode: str) -> dict:
    """跑一轮，返回可序列化的度量。"""
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QEvent, Qt, QTimer

    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    from pixocr.core.capture.monitors import bounding_box, enum_monitors
    from pixocr.core.capture.screen import ScreenCapture
    from pixocr.utils.config import AppConfig
    from pixocr.utils.utils import trim_working_set
    from pixocr.ui.overlay import ScreenshotOverlay

    cfg = AppConfig()

    def drain(rounds=8):
        for _ in range(rounds):
            app.processEvents()
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    monitors = enum_monitors()
    bbox = bounding_box(monitors)
    result = {"mode": mode, "bbox": [bbox.width, bbox.height]}
    result["rss_start"] = rss_mb()

    if mode == "warm":
        from pixocr.ui.warmup import CaptureWarmup

        warm = CaptureWarmup(cfg, is_busy=lambda: False)
        t0 = time.perf_counter()
        warm.start()
        # 预热由 QTimer(0) 分步驱动，转事件循环直到完成。
        # 静默守卫：全程任何顶层窗口都不得映射到真实屏幕——
        # visible 且未挂 WA_DontShowOnScreen 即上屏（如放大镜闪现回归）。
        mapped = []
        while not warm.done and (time.perf_counter() - t0) < 15.0:
            app.processEvents()
            time.sleep(0.002)
            mapped += [type(w).__name__ for w in QApplication.topLevelWidgets()
                       if w.isVisible()
                       and not w.testAttribute(
                           Qt.WidgetAttribute.WA_DontShowOnScreen)]
        result["mapped_during_warmup"] = sorted(set(mapped))
        result["warm_ms"] = (time.perf_counter() - t0) * 1000
        result["warm_done"] = warm.done
        result["warm_cancelled"] = warm.cancelled
        result["rss_after_warm"] = rss_mb()
        # 预热内部已回收；此处再确认一次闲置水位
        gc_before = rss_mb()
        trim_working_set()
        time.sleep(0.15)
        result["rss_idle_after_warm"] = rss_mb()
        del gc_before
    else:
        # 冷进程也回收一次，让两侧的「闲置 RSS」可比
        trim_working_set()
        time.sleep(0.15)
        result["rss_idle_after_warm"] = rss_mb()

    def shoot():
        t0 = time.perf_counter()
        im = ScreenCapture.capture_virtual_desktop(monitors, bbox)
        t_cap = (time.perf_counter() - t0) * 1000
        t1 = time.perf_counter()
        ov = ScreenshotOverlay(cfg, im, bbox,
                               ScreenCapture.pick_desktop_scale(bbox), monitors)
        t_ctor = (time.perf_counter() - t1) * 1000
        t2 = time.perf_counter()
        ov.show()
        ov.activateWindow()
        app.processEvents()
        t_paint = (time.perf_counter() - t2) * 1000
        total = (time.perf_counter() - t0) * 1000
        ov.close()
        ov.deleteLater()
        drain()
        del im, ov
        return {"total": total, "capture": t_cap, "ctor": t_ctor,
                "paint": t_paint}

    first = shoot()
    result["first"] = first
    result["rss_after_first"] = rss_mb()
    result["steady"] = [shoot()["total"] for _ in range(3)]
    result["rss_end"] = rss_mb()
    return result


def main() -> int:
    if "--child" in sys.argv:
        mode = sys.argv[sys.argv.index("--child") + 1]
        print("<<<JSON>>>" + json.dumps(run_child(mode)))
        return 0

    here = os.path.abspath(__file__)
    results = {}
    for mode in ("cold", "warm"):
        print("[warmup] 启动 %s 子进程 ..." % mode)
        t0 = time.perf_counter()
        p = subprocess.run(
            [sys.executable, "-X", "utf8", here, "--child", mode],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180,
        )
        if p.returncode != 0:
            print(p.stdout or "")
            print(p.stderr or "")
            print("[FAIL] %s 子进程异常退出 code=%s" % (mode, p.returncode))
            return 1
        line = next((l for l in p.stdout.splitlines()
                     if l.startswith("<<<JSON>>>")), None)
        if line is None:
            print(p.stdout or "")
            print(p.stderr or "")
            print("[FAIL] %s 子进程未返回度量" % mode)
            return 1
        results[mode] = json.loads(line[len("<<<JSON>>>"):])
        print("[warmup]   用时 %.1f s" % (time.perf_counter() - t0))

    cold, warm = results["cold"], results["warm"]
    failures = []

    print()
    print("=" * 78)
    print("%-26s %14s %14s" % ("指标", "冷进程", "预热后"))
    print("-" * 78)
    for label, key in (("首次 抓帧 (ms)", "capture"),
                       ("首次 构造 (ms)", "ctor"),
                       ("首次 显示 (ms)", "paint")):
        print("%-26s %14.1f %14.1f"
              % (label, cold["first"][key], warm["first"][key]))
    print("%-26s %14.1f %14.1f"
          % ("首次 合计 (ms)", cold["first"]["total"], warm["first"]["total"]))
    print("%-26s %14s %14.1f"
          % ("稳态 平均 (ms)", "-",
             sum(warm["steady"]) / len(warm["steady"])))
    print("%-26s %14.1f %14.1f"
          % ("闲置 RSS (MB)", cold["rss_idle_after_warm"],
             warm["rss_idle_after_warm"]))
    print("%-26s %14.1f %14.1f"
          % ("一次截图后 RSS (MB)", cold["rss_after_first"],
             warm["rss_after_first"]))
    print("=" * 78)

    if not warm.get("warm_done"):
        failures.append("预热未在 15s 内完成（warm_done=%s）" % warm.get("warm_done"))
    if warm.get("warm_cancelled"):
        print("[warmup] 提示: 预热被取消")
    if warm.get("mapped_during_warmup"):
        failures.append("预热期间有窗口被映射到真实屏幕（用户可见闪烁）: %s"
                        % warm["mapped_during_warmup"])

    # 1. 冷进程首次确实应偏高（证明该惩罚在本机真实存在，测试才有意义）
    if cold["first"]["total"] < COLD_FIRST_MIN_MS:
        print("[warn] 冷进程首次仅 %.1f ms（< %.0f ms）：本机惩罚不明显或机器较快，"
              "跳过冷热对比判定"
              % (cold["first"]["total"], COLD_FIRST_MIN_MS))
        compare = False
    else:
        compare = True

    # 2. 预热后首次必须够快
    if warm["first"]["total"] > WARM_FIRST_MAX_MS:
        failures.append("预热后首次仍需 %.1f ms（上限 %.0f ms）"
                        % (warm["first"]["total"], WARM_FIRST_MAX_MS))
    else:
        print("[OK] 预热后首次 %.1f ms <= %.0f ms"
              % (warm["first"]["total"], WARM_FIRST_MAX_MS))

    # 3. 预热不得拖慢稳态
    steady_avg = sum(warm["steady"]) / len(warm["steady"])
    if steady_avg > STEADY_MAX_MS:
        failures.append("预热后稳态平均 %.1f ms 超过上限 %.0f ms"
                        % (steady_avg, STEADY_MAX_MS))
    else:
        print("[OK] 预热后稳态平均 %.1f ms <= %.0f ms" % (steady_avg, STEADY_MAX_MS))

    # 4. 预热并回收后闲置内存不得高于冷进程
    if warm["rss_idle_after_warm"] > WARM_IDLE_RSS_MAX_MB:
        failures.append("预热回收后闲置 RSS %.1f MB 超过 %.0f MB"
                        % (warm["rss_idle_after_warm"], WARM_IDLE_RSS_MAX_MB))
    else:
        print("[OK] 预热回收后闲置 RSS %.1f MB <= %.0f MB"
              % (warm["rss_idle_after_warm"], WARM_IDLE_RSS_MAX_MB))
    if compare and warm["rss_idle_after_warm"] > cold["rss_idle_after_warm"] + 24:
        failures.append(
            "预热回收后闲置 RSS %.1f MB 比冷进程 %.1f MB 高出 %.1f MB"
            % (warm["rss_idle_after_warm"], cold["rss_idle_after_warm"],
               warm["rss_idle_after_warm"] - cold["rss_idle_after_warm"]))

    if compare:
        gain = cold["first"]["total"] - warm["first"]["total"]
        print("[OK] 首次截图提速 %.1f ms（%.1f → %.1f ms，-%.0f%%）"
              % (gain, cold["first"]["total"], warm["first"]["total"],
                 100.0 * gain / cold["first"]["total"]))

    print()
    if failures:
        for f in failures:
            print("[FAIL] %s" % f)
        return 1
    print("预热回归测试通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())