"""设置窗口主题/语言重建后的原位刷新验证（offscreen）。

覆盖 main.PixOCRApp._restart_settings_dialog：
- 重建后窗口几何与旧窗口一致（不跳回屏幕中央默认位置）；
- 重建后导航停留在原页面；
- 窗口不可见时重建流程不弹窗、不残留待恢复状态。
"""
import os
import sys

from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication

from pixocr.ui.styles import style
from pixocr.utils.config import AppConfig


def main():
    style.set_active("light")
    app = QApplication(sys.argv)

    from pixocr.main import PixOCRApp

    # 只测设置窗口重建逻辑：绕开托盘/全局热键等真实副作用
    ctl = PixOCRApp.__new__(PixOCRApp)
    ctl.config = AppConfig()
    ctl._settings_dialog = None
    ctl._pending_settings_geometry = None
    ctl._pending_settings_page = None

    class _HotkeyStub:
        def set_suspended(self, suspended: bool):
            pass

    ctl.hotkey = _HotkeyStub()

    failures = []

    # ── 场景1：可见窗口原位重建 ──
    ctl.open_settings()
    dlg = ctl._settings_dialog
    dlg.show()
    # 模拟用户拖动标题栏把窗口挪到别处，并切到第 4 页（截图）
    moved = QRect(QPoint(320, 240), dlg.size())
    dlg.setGeometry(moved)
    dlg.list_nav.setCurrentRow(3)

    ctl._restart_settings_dialog()
    new_dlg = ctl._settings_dialog

    if new_dlg is dlg:
        failures.append("重建后应产生新的对话框实例")
    if new_dlg.geometry() != moved:
        failures.append(
            f"重建后几何未原位恢复: {new_dlg.geometry()} != {moved}")
    if not new_dlg.isVisible():
        failures.append("重建后窗口应保持可见")
    if new_dlg.list_nav.currentRow() != 3:
        failures.append(
            f"重建后未停留在原导航页: row={new_dlg.list_nav.currentRow()}")
    if ctl._pending_settings_geometry is not None or \
            ctl._pending_settings_page is not None:
        failures.append("恢复后待恢复状态未清空")

    new_dlg.close()

    # ── 场景2：窗口已关闭时重建 → 不重新弹出，不残留待恢复状态 ──
    dlg2 = ctl._settings_dialog
    dlg2.close()
    ctl._restart_settings_dialog()
    if ctl._settings_dialog is not None:
        failures.append("不可见窗口重建后不应重新创建/弹出")
    if ctl._pending_settings_geometry is not None:
        failures.append("不可见窗口不应记录待恢复几何")

    if failures:
        print("[FAIL] 原位刷新验证失败:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("[OK] 设置窗口重建后原位刷新（几何与导航页均恢复）")


if __name__ == "__main__":
    main()
