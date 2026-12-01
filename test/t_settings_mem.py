# test/t_settings_mem.py
"""设置窗口内存回归测试（常驻单实例生命周期）：
验证三项指标：

[1] 复用性：N 轮 打开→渲染→关闭 复用同一 C++ 实例，
    Commit 内存无逐轮增长（历史实现每次重建引入 ~37MB 分配churn）
[2] 刷新正确性：外部修改配置后打开，页面显示新值；
    且刷新过程零变更广播（不误触发主题/语言/自启副作用）
[3] 重建路径：主题/语言变更触发的销毁重建可正常工作

运行：python test/t_settings_mem.py
"""
import sys
import os
import gc
import ctypes
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEvent


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def rss_mb() -> float:
    return _meminfo()[0]


def commit_mb() -> float:
    return _meminfo()[1]


def _meminfo():
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    k32 = ctypes.windll.kernel32
    h = wintypes.HANDLE(k32.GetCurrentProcess())
    fn = getattr(k32, "K32GetProcessMemoryInfo", None)
    if fn is None:
        fn = ctypes.windll.psapi.GetProcessMemoryInfo
    fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
    fn.restype = wintypes.BOOL
    if not fn(h, ctypes.byref(pmc), pmc.cb):
        return -1.0, -1.0
    mb = 1024 * 1024
    return pmc.WorkingSetSize / mb, pmc.PagefileUsage / mb


def flush(app) -> None:
    for _ in range(5):
        app.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    from pixocr.utils.config import AppConfig
    from pixocr.ui.settings_dialog import SettingsDialog
    import shiboken6

    config = AppConfig()
    CYCLES = 6

    # ── 模拟控制器生命周期：创建一次，之后 show/hide 复用 ──
    holder: list = []
    changes = []

    def open_settings():
        if not holder or not shiboken6.isValid(holder[0]):
            dlg = SettingsDialog(config)
            dlg.settings_changed.connect(
                lambda: changes.append(1))
            holder.clear()
            holder.append(dlg)
        dlg = holder[0]
        dlg.refresh_pages()
        dlg.show()
        for _ in range(3):
            app.processEvents()

    def close_settings():
        holder[0].close()
        flush(app)

    base_commit0 = commit_mb()
    print(f"基线 Commit={base_commit0:.1f}MB，开始 {CYCLES} 轮复用打开/关闭")

    first_ptr = None
    commits = []
    for i in range(CYCLES):
        open_settings()
        ptr = shiboken6.getCppPointer(holder[0])[0]
        if first_ptr is None:
            first_ptr = ptr
        close_settings()
        c = commit_mb()
        commits.append(c)
        alive = sum(
            1 for w in QApplication.topLevelWidgets()
            if isinstance(w, SettingsDialog))
        assert alive == 1, f"常驻实例应恰为 1 个，实际 {alive}"
        print(f"  第{i + 1}轮 Commit={c:.1f}MB 指针={ptr:#x}")

    # [1] 复用与零累积
    assert all(
        shiboken6.getCppPointer(holder[0])[0] == first_ptr for _ in [0]
    ), "实例应被复用"
    drift = max(commits[2:]) - min(commits[2:])   # 排除首建轮
    assert drift <= 3.0, f"循环间 Commit 漂移 {drift:.1f}MB > 3MB（疑似churn）"
    total_changes = len(changes)
    print(f"[PASS] 单实例复用 {CYCLES} 轮，Commit 漂移 {drift:.1f}MB，"
          f"意外广播 {total_changes} 次（应=0）")
    assert total_changes == 0, "打开/关闭不应触发 settings_changed"

    # ── [2] 刷新正确性：外部改配置 → 打开显示新值；刷新零广播 ──
    old_opacity = config.pin_default_opacity
    config.set("pin/default_opacity", 55)
    open_settings()
    spin = holder[0].pin_page.spin_opacity
    assert spin.value() == 55, \
        f"刷新后应显示外部新值 55，实际 {spin.value()}"
    assert len(changes) == 0, "refresh_pages 不应触发 settings_changed"
    print("[PASS] 外部配置修改在下次打开时正确同步，且无副作用广播")

    # 用户真实修改路径仍正常广播
    target = not holder[0].pin_page.check_show_scale.isChecked()
    holder[0].pin_page.check_show_scale.setChecked(target)
    flush(app)
    assert len(changes) == 1 and config.get_bool("pin/show_scale") == target, \
        "用户操作必须照常广播并写配置"
    print("[PASS] 用户交互路径广播正常")
    config.set("pin/default_opacity", old_opacity)
    close_settings()

    # ── [3] 重建路径（模拟主题/语言切换）──
    old_ptr = shiboken6.getCppPointer(holder[0])[0]
    holder[0].deleteLater()
    holder.clear()
    flush(app)
    gc.collect()
    alive = sum(1 for w in QApplication.topLevelWidgets()
                if isinstance(w, SettingsDialog))
    assert alive == 0, "重建后旧实例应已销毁"
    open_settings()
    new_ptr = shiboken6.getCppPointer(holder[0])[0]
    assert new_ptr != old_ptr, "重建后应为新 C++ 实例"
    assert holder[0].pin_page.spin_opacity.value() == old_opacity
    close_settings()
    gc.collect()
    print("[PASS] 销毁重建路径正常")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
