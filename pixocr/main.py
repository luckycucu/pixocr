"""
main.py
PixOCR - 桌面OCR工具（截图、贴图、翻译）
"""
import sys
import os
import gc

# 高DPI支持（必须在 QApplication 创建前设置）
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

# 允许直接 `python pixocr/main.py` 运行：将仓库根目录加入 sys.path，使 pixocr 包可被导入
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from pixocr.core.ocr.model_registry import ensure_default_model_dir

import shiboken6
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import (
    QSharedMemory, QPoint, QThread, QTimer, Signal, QEvent, QUrl, Qt,
)
from PySide6.QtGui import QPixmap, QImage, QDesktopServices

from pixocr import __version__
from pixocr.core.hotkey import HotkeyManager, HostShortcutDispatcher, ShortcutRegistry
from pixocr.ui.overlay import ScreenshotOverlay
from pixocr.core.capture import ScreenCapture
from pixocr.core.capture.monitors import enum_monitors, bounding_box
from pixocr.core.focus_paste import FocusTracker
from pixocr.ui.styles import style
from pixocr.ui.app_icon import app_icon
from pixocr.ui.tray import TrayIcon
from pixocr.ui.pin_window import PinWindow
from pixocr.ui.settings_dialog import SettingsDialog
from pixocr.utils.config import AppConfig
from pixocr.utils.clipboard_history import ClipboardHistoryStore, ClipboardMonitor
from pixocr.utils import i18n
from pixocr.utils.utils import save_history, trim_working_set

# 启动预热延迟（ms）：让托盘与热键先就位，再付一次性初始化成本
WARMUP_DELAY_MS = 1200

# 关闭应用级模态弹窗后延迟启动窗口动作（ms）：让弹窗真正从桌面合成层
# 消失，避免被截进截图底图
_MODAL_RETRY_DELAY_MS = 50
# 模态弹窗关闭重试上限：防御 closeEvent 拒绝关闭的弹窗造成死循环
_MODAL_DISMISS_LIMIT = 4


def _after_dismissing_modals(action):
    """等应用级模态弹窗退出后执行 action（截图 / OCR / 贴图 / 剪贴板窗口）。

    Qt 的 QDialog.exec()、QMessageBox、非原生 QFileDialog 默认是应用级模态：
    其存在期间新建的遮罩/贴图/工具窗口虽然能正常显示，却被 Qt 禁用输入——
    全屏遮罩可见但鼠标键盘无响应，表现为「卡死」；按 ESC 关掉弹窗后遮罩
    才恢复输入。这里在启动新窗口前先关闭最上层应用级模态弹窗，等其嵌套
    事件循环退出后再执行动作。

    窗口级模态（如模型复制进度框）只阻塞其父窗口，不影响遮罩，保持原样。
    重试有上限：弹窗拒绝关闭时放弃本次操作，绝不显示不可交互的遮罩。
    """
    def attempt(remaining: int, dismissed: bool):
        modal = QApplication.activeModalWidget()
        if modal is None or modal.windowModality() == Qt.WindowModal:
            if dismissed:
                # 等一帧让弹窗从桌面消失，再抓帧/开窗
                QTimer.singleShot(_MODAL_RETRY_DELAY_MS, action)
            else:
                action()
            return
        if remaining <= 0:
            print("[PixOCR] 模态弹窗未能关闭，已取消本次快捷键操作")
            return
        modal.close()
        QTimer.singleShot(0, lambda: attempt(remaining - 1, True))

    attempt(_MODAL_DISMISS_LIMIT, False)


class _DesktopCaptureWorker(QThread):
    """后台并行抓取虚拟桌面（等效 py-shot CaptureWorker 时序：
    抓帧完成前 overlay 不显示，避免拍到自身）。"""

    ready = Signal(QImage, object, float, list)   # 大图, bbox, scale, monitors
    failed = Signal()

    def __init__(self, for_ocr: bool = False, parent=None):
        super().__init__(parent)
        self.for_ocr = for_ocr

    def run(self):
        try:
            monitors = enum_monitors()
            bbox = bounding_box(monitors)
            if not monitors or bbox is None:
                self.failed.emit()
                return
            image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
            if image.isNull():
                self.failed.emit()
                return
            scale = ScreenCapture.pick_desktop_scale(bbox)
            self.ready.emit(image, bbox, scale, monitors)
        except Exception:
            self.failed.emit()


class PixOCRApp:
    """主控制器"""

    def __init__(self):
        self.config = AppConfig()
        # 开机自启接管：注册表项缺失或指向旧路径时改为当前版本（静默，仅日志）
        self.config.sync_autostart()
        # 启用模型目录（设置页配置 > 默认 <项目根>/models，打包后 <exe>/models）
        # 并把旧目录 ~/.oxocr/models 已下载的模型一次性迁移过来；
        # 必须在任何 oxocr 调用前生效（引擎/下载均为懒加载，此处最早）
        ensure_default_model_dir(
            configured=self.config.get_str("ocr/model_dir"))
        self.overlay = None
        self._capture_worker = None
        self.pin_windows: list[PinWindow] = []
        self._settings_dialog = None
        # 重建设置窗口时待恢复的旧几何位置与导航页序号（原位刷新）
        self._pending_settings_geometry = None
        self._pending_settings_page = None
        self._ocr_dialogs: list = []
        # 启动预热任务（pixocr/ui/warmup.py）：消除首次截图的一次性初始化惩罚
        self._warmup = None
        # 设置面板录制快捷键时的临时挂起态（与「禁用快捷键」取或后作用于热键）
        self._recording_suspended = False

        # 应用界面语言（必须在创建任何 UI 之前安装翻译器）
        # 语言为「自动」时取 effective_language（按系统显示语言判定）
        i18n.install(self.config.effective_language)

        # 应用外观主题（必须在创建任何 UI 之前；「自动」时取 effective_theme）
        style.set_active(self.config.effective_theme)

        # 初始化托盘
        self.tray = TrayIcon()
        self.tray.screenshot_requested.connect(self.start_region_screenshot)
        self.tray.fullscreen_requested.connect(self.start_fullscreen_screenshot)
        self.tray.ocr_requested.connect(self.start_ocr_recognition)
        self.tray.clipboard_requested.connect(self.open_clipboard_history)
        self.tray.open_save_dir_requested.connect(self.open_save_dir)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.quit_requested.connect(self._quit)
        self.tray.shortcuts_disabled_changed.connect(
            self._on_shortcuts_disabled_toggled)
        self.tray.set_hotkey_displays(
            self.config.screenshot_hotkey.get("display") or "",
            self.config.fullscreen_hotkey.get("display") or "",
            self.config.hotkey_ocr.get("display") or "",
            self.config.clipboard_hotkey.get("display") or "",
        )
        self.tray.show()

        # 剪贴板记录：存储 + 系统剪贴板监听（仅文字/文件路径文本）
        self.clipboard_store = ClipboardHistoryStore(
            self.config.clipboard_history_dir,
            max_entries=self.config.clipboard_max_count)
        self._clipboard_monitor = ClipboardMonitor(self.clipboard_store,
                                                   self.config)
        self._clipboard_monitor.entry_added.connect(
            self._on_clipboard_entry_added)
        self._clipboard_window = None

        # 焦点跟踪：剪贴板记录「写入」需恢复最后聚焦的外部输入框
        self._focus_tracker = FocusTracker()
        self._focus_tracker.start()

        # 初始化全局快捷键（高级=系统热键注册，默认开启；关闭后走低级键盘钩子）
        self.hotkey = HotkeyManager(
            screenshot_key=self.config.screenshot_hotkey,
            fullscreen_key=self.config.fullscreen_hotkey,
            ocr_key=self.config.hotkey_ocr,
            clipboard_key=self.config.clipboard_hotkey,
            advanced=self.config.hotkey_advanced,
        )
        self.hotkey.screenshot_triggered.connect(self.start_region_screenshot)
        self.hotkey.fullscreen_triggered.connect(self.start_fullscreen_screenshot)
        self.hotkey.ocr_triggered.connect(self.start_ocr_recognition)
        self.hotkey.clipboard_triggered.connect(self.open_clipboard_history)
        # 全局热键注册失败（被其它程序占用）静默回退为键盘监听，不弹提示

        # 窗口内快捷键兜底分发：编辑栏/设置栏等 owned 子窗口持有焦点时，
        # 按键仍能路由到所属宿主（截图遮罩/贴图）的快捷键注册表
        self._shortcut_dispatcher = HostShortcutDispatcher()
        QApplication.instance().installEventFilter(self._shortcut_dispatcher)

        # 应用「禁用快捷键」初始状态（托盘勾选项，配置持久化，默认关闭）
        self._apply_shortcuts_disabled()

    # ==================== 快捷键开关 ====================

    def _apply_shortcuts_disabled(self):
        """应用「禁用快捷键」状态：全局热键挂起（与录制态取或），
        窗口内快捷键注册表（含滚轮快捷键）整体禁用。"""
        disabled = self.config.shortcuts_disabled
        ShortcutRegistry.set_disabled(disabled)
        self.hotkey.set_suspended(disabled or self._recording_suspended)
        self.tray.set_shortcuts_disabled(disabled)

    def _on_shortcuts_disabled_toggled(self, disabled: bool):
        """托盘勾选/取消「禁用快捷键」→ 写入配置并立即生效"""
        self.config.shortcuts_disabled = disabled
        self._apply_shortcuts_disabled()

    def _on_recording_changed(self, suspended: bool):
        """设置面板录制快捷键时临时挂起全局热键；
        录制结束恢复「禁用快捷键」勾选态，而非无条件恢复监听。"""
        self._recording_suspended = bool(suspended)
        self._apply_shortcuts_disabled()

    # ==================== 截图 ====================

    def start_region_screenshot(self):
        """启动区域截图：先让开应用级模态弹窗，再抓帧弹出跨屏遮罩"""
        _after_dismissing_modals(self._start_region_screenshot)

    def _start_region_screenshot(self):
        if not self._begin_desktop_capture():
            return
        self._capture_worker = _DesktopCaptureWorker()
        self._start_capture_worker()

    def start_ocr_recognition(self):
        """OCR：先让开应用级模态弹窗，再进入 OCR 专用框选模式"""
        _after_dismissing_modals(self._start_ocr_capture)

    def _start_ocr_capture(self):
        if not self._begin_desktop_capture():
            return
        self._capture_worker = _DesktopCaptureWorker(for_ocr=True)
        self._start_capture_worker()

    def _begin_desktop_capture(self) -> bool:
        """截图会话互斥检测；空闲时返回 True。"""
        if self.overlay is not None or self._capture_worker is not None:
            try:
                if self.overlay is not None and self.overlay.isVisible():
                    return False
            except RuntimeError:
                self.overlay = None
            if self._capture_worker is not None:
                return False
        return True

    def _start_capture_worker(self):
        worker = self._capture_worker
        worker.ready.connect(self._on_desktop_captured)
        worker.failed.connect(self._on_capture_failed)
        worker.start()

    def _on_desktop_captured(self, image, bbox, scale, monitors):
        """抓帧完成 → 创建跨屏遮罩并显示"""
        worker, self._capture_worker = self._capture_worker, None
        worker.deleteLater()

        overlay = ScreenshotOverlay(
            self.config, image, bbox, scale, monitors,
            ocr_mode=bool(getattr(worker, "for_ocr", False)),
        )
        self.overlay = overlay
        # destroyed 的信号实参是析构期重包装的裸 QWidget，与原引用不相等，
        # 故必须捕获值再传（与 _on_ocr_region_captured 中的处理同理）。
        # 否则 self.overlay 永远不会被清空，退化成指向已析构 C++ 对象的悬空
        # 引用——访问即抛 RuntimeError，且会让启动预热的 is_busy() 恒为真。
        overlay.destroyed.connect(
            lambda *_args, _ov=overlay: self._on_overlay_destroyed(_ov))
        overlay.captured.connect(self._on_captured_pin)
        overlay.ocr_region_captured.connect(self._on_ocr_region_captured)
        overlay.ocr_requested.connect(self._on_ocr_region_captured)
        overlay.cancelled.connect(self._on_screenshot_cancelled)
        overlay.show()
        overlay.activateWindow()

    def _on_capture_failed(self):
        """抓帧失败：复位状态，允许再次触发"""
        worker, self._capture_worker = self._capture_worker, None
        if worker is not None:
            worker.deleteLater()
        print("[PixOCR] 屏幕抓取失败")

    def start_fullscreen_screenshot(self):
        """全屏截图 → 直接贴图（范围由设置决定：鼠标所在屏 / 所有屏幕）"""
        _after_dismissing_modals(self._start_fullscreen_screenshot)

    def _start_fullscreen_screenshot(self):
        if self.config.fullscreen_scope == "all":
            monitors = enum_monitors()
            bbox = bounding_box(monitors)
            if monitors and bbox is not None:
                image = ScreenCapture.capture_virtual_desktop(monitors, bbox)
                if not image.isNull():
                    pixmap = QPixmap.fromImage(image)
                    pixmap.setDevicePixelRatio(
                        ScreenCapture.pick_desktop_scale(bbox))
                    save_history(pixmap, self.config)
                    self._create_pin(pixmap, QPoint(50, 50))
                    return
        pixmap = ScreenCapture.grab_fullscreen()
        if not pixmap.isNull():
            save_history(pixmap, self.config)
            self._create_pin(pixmap, QPoint(50, 50))

    # ==================== 截图回调 ====================

    def _on_captured_pin(self, pixmap: QPixmap, pos: QPoint):
        """截图完成 → 贴图"""
        self._create_pin(pixmap, pos)

    def _on_screenshot_cancelled(self):
        """截图取消"""
        self.overlay = None
        self._schedule_trim()

    def _on_ocr_region_captured(self, pixmap: QPixmap):
        """OCR 框选完成 → 弹出OCR工具窗口"""
        from pixocr.ui.ocr_dialog import OcrToolWindow

        # 复用最近一个仍存活的识别窗口，覆盖上次识别结果
        self._ocr_dialogs = [
            w for w in self._ocr_dialogs if shiboken6.isValid(w)]
        if self._ocr_dialogs:
            win = self._ocr_dialogs[-1]
            win.load_image(pixmap)
            if win.isMinimized():
                win.showNormal()
            win.show()
            win.raise_()
            win.activateWindow()
            return

        win = OcrToolWindow(pixmap, config=self.config)
        # 标题栏「截图识别」→ 关闭当前窗口并启动新一轮框选
        win.screenshot_requested.connect(self.start_ocr_recognition)
        # destroyed 在关闭销毁后触发，立即释放引用
        # （信号实参是析构期重包装的裸 QWidget，与原引用不相等，须用捕获值）
        win.destroyed.connect(
            lambda *_args, w=win: self._remove_ocr_dialog(w))
        self._ocr_dialogs.append(win)
        win.show()
        win.raise_()
        win.activateWindow()

    def _remove_ocr_dialog(self, obj):
        if obj in self._ocr_dialogs:
            self._ocr_dialogs.remove(obj)

    def _on_overlay_destroyed(self, obj):
        if self.overlay is obj:
            self.overlay = None
        self._schedule_trim()

    # ==================== 贴图 ====================

    def _create_pin(self, pixmap: QPixmap, pos: QPoint):
        """创建贴图窗口"""
        win = PinWindow(pixmap, pos=pos, opacity=self.config.pin_default_opacity,
                        config=self.config)
        self.pin_windows.append(win)
        win.ocr_requested.connect(self._on_ocr_region_captured)
        win.destroyed.connect(lambda w=win: self._remove_pin(w))
        win.show()
        win.activateWindow()

    def _remove_pin(self, win):
        if win in self.pin_windows:
            self.pin_windows.remove(win)
        self._schedule_trim()

    # ==================== 内存回收 ====================

    def _schedule_trim(self):
        """会话窗口销毁后调度一次空闲回收（延迟到事件循环，确保销毁完成）。"""
        QTimer.singleShot(0, self._maybe_trim_memory)

    def _maybe_trim_memory(self):
        """无截图会话且无贴图时回收内存：
        冲掉 DeferredDelete → Python GC → 修剪工作集（物理页换出）。"""
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        live = any(
            isinstance(w, (ScreenshotOverlay, PinWindow))
            for w in QApplication.topLevelWidgets()
        )
        if (live or self.overlay is not None or self.pin_windows
                or self._capture_worker is not None):
            return
        gc.collect()
        trim_working_set()

    # ==================== 启动预热 ====================

    def _warmup_busy(self) -> bool:
        """预热让路判据：有真实截图会话、抓帧中或已存在贴图窗口。

        self.overlay 若为悬空引用（指向已析构的 C++ 对象）必须先复位，
        否则判据会恒为真，导致预热永远无法进行。
        """
        if self.overlay is not None:
            try:
                if self.overlay.isVisible():
                    return True
            except RuntimeError:
                self.overlay = None      # 悬空引用，顺手自愈
        return bool(self.pin_windows) or self._capture_worker is not None

    def _start_warmup(self):
        """启动后延迟跑一次截图路径预热（见 pixocr/ui/warmup.py）。

        冷进程首次「快捷键 → 遮罩可见」实测 ~457ms，其中 ~350ms 是 Qt/mss 的
        一次性首用初始化；预热把这笔开销挪到启动期，随后立即回收工作集。
        稳态每次截图延迟不变（~100ms），启动后闲置 RSS 反而更低（~20MB）。

        由 main() 在 WARMUP_DELAY_MS 后调用，故此处 delay_ms=0 —— 延迟只在
        main() 施加一次，勿重复叠加。
        """
        if self._warmup is not None:
            return
        from pixocr.ui.warmup import schedule_warmup
        self._warmup = schedule_warmup(self.config, delay_ms=0,
                                       is_busy=self._warmup_busy)

    def _cancel_warmup(self):
        """退出或有真实会话时放弃预热并回收已建资源。"""
        warm, self._warmup = self._warmup, None
        if warm is not None:
            warm.cancel()

    # ==================== 设置 ====================

    def open_save_dir(self):
        """托盘「截图保存目录」：在系统文件管理器中打开自动保存目录。

        config.save_path 的 getter 会自动创建不存在的目录，直接打开即可。
        """
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.config.save_path))

    # ==================== 剪贴板记录 ====================

    def open_clipboard_history(self):
        """打开剪贴板记录窗口（先让开应用级模态弹窗）"""
        _after_dismissing_modals(self._start_clipboard_history)

    def _start_clipboard_history(self):
        """打开剪贴板记录窗口（常驻单实例：首次创建，之后仅显示/刷新）。"""
        win = self._clipboard_window
        if win is not None and not shiboken6.isValid(win):
            self._clipboard_window = win = None
        if win is None:
            from pixocr.ui.clipboard_window import ClipboardWindow
            win = self._clipboard_window = ClipboardWindow(
                self.clipboard_store, tracker=self._focus_tracker,
                pinned=self.config.clipboard_pinned)
            win.pin_changed.connect(self._on_clipboard_pin_changed)
        win.reload()
        if win.isMinimized():
            win.showNormal()
        # 显示/激活前采样最后聚焦的外部输入框（「写入」目标）
        self._focus_tracker.capture_now()
        win.show()
        win.raise_()
        win.activateWindow()

    def _on_clipboard_entry_added(self):
        """剪贴板写入新记录：窗口打开时实时刷新列表。"""
        win = self._clipboard_window
        if win is not None and shiboken6.isValid(win) and win.isVisible():
            win.reload()

    def _on_clipboard_pin_changed(self, pinned: bool):
        """剪贴板窗口置顶切换：持久化到配置，下次打开遵循。"""
        self.config.clipboard_pinned = pinned

    def _discard_clipboard_window(self):
        """销毁常驻剪贴板窗口（语言切换/退出清理时调用）。"""
        win, self._clipboard_window = self._clipboard_window, None
        if win is None:
            return
        if shiboken6.isValid(win):
            win.close()
            win.deleteLater()

    def open_settings(self):
        """打开设置面板（常驻单实例：首次创建，之后仅显示/刷新）。

        历史实现每次打开都新建对话框——实测单次构建引入 ~37MB Commit
        分配churn（Qt 字体/QSS/图标惰性缓存 + 控件树），反复开关在
        任务管理器上表现为内存持续上涨且回落缓慢。改为常驻复用后：
        - 再次打开零重建、瞬时显示；
        - 打开前 refresh_pages() 同步外部对配置的修改；
        - 仅外观主题/界面语言变更时销毁重建（_restart_settings_dialog），
          重建后恢复原窗口位置与所在页，表现为原位刷新。
        """
        dlg = self._settings_dialog
        if dlg is not None and not shiboken6.isValid(dlg):
            self._settings_dialog = dlg = None
        if dlg is None:
            dlg = self._settings_dialog = SettingsDialog(self.config)
            dlg.settings_changed.connect(self._on_settings_changed)
            dlg.recording_changed.connect(self._on_recording_changed)
            self._restore_settings_dialog_state(dlg)
        dlg.refresh_pages()
        if dlg.isMinimized():
            dlg.showNormal()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _discard_settings_dialog(self):
        """销毁常驻设置实例（主题/语言切换 / 退出清理时调用）。"""
        dlg, self._settings_dialog = self._settings_dialog, None
        if dlg is None:
            return
        try:
            dlg.recording_changed.disconnect(self._on_recording_changed)
        except (RuntimeError, TypeError):
            pass
        dlg.close()
        dlg.deleteLater()

    def _on_settings_changed(self):
        """设置变更后更新语言/快捷键/外观主题，并刷新已开贴图（阴影颜色等即时生效）"""
        # 外观主题切换 → 立即生效：托盘菜单/常驻剪贴板窗口即时刷新；
        # 设置窗口重建；编辑栏/贴图菜单等在下次截图会话创建时自然应用
        # 新主题（主题为「自动」时按系统主题判定，用户改了 Windows 主题也会跟进）
        if self.config.effective_theme != style.ACTIVE_STYLE:
            style.set_active(self.config.effective_theme)
            self.tray.apply_theme()
            win = self._clipboard_window
            if win is not None and shiboken6.isValid(win):
                win.apply_theme()
            if self._settings_dialog is not None:
                QTimer.singleShot(0, self._restart_settings_dialog)
        # 界面语言切换 → 安装翻译器并重建托盘/设置窗口；
        # 截图遮罩、编辑栏、贴图等在下次会话创建时自然使用新语言
        # （语言为「自动」时按系统显示语言判定）
        if self.config.effective_language != i18n.active_language():
            i18n.install(self.config.effective_language)
            self.tray.retranslate()
            # 剪贴板窗口为常驻实例，销毁后下次打开按新语言重建
            self._discard_clipboard_window()
            if self._settings_dialog is not None:
                QTimer.singleShot(0, self._restart_settings_dialog)
        # 高级/监听模式与快捷键变更：重新注册系统热键（未注册项自动回退监听）
        self.hotkey.set_advanced(self.config.hotkey_advanced)
        self.hotkey.update_hotkeys(
            self.config.screenshot_hotkey,
            self.config.fullscreen_hotkey,
            self.config.hotkey_ocr,
            self.config.clipboard_hotkey,
        )
        # 菜单项右侧快捷键显示实时跟随设置（含录制新快捷键后的立即刷新）
        self.tray.set_hotkey_displays(
            self.config.screenshot_hotkey.get("display") or "",
            self.config.fullscreen_hotkey.get("display") or "",
            self.config.hotkey_ocr.get("display") or "",
            self.config.clipboard_hotkey.get("display") or "",
        )
        # 剪贴板记录：保存路径/保留条数变更立即生效；刷新已开窗口
        self.clipboard_store.set_history_dir(self.config.clipboard_history_dir)
        self.clipboard_store.set_max_entries(self.config.clipboard_max_count)
        win = self._clipboard_window
        if win is not None and shiboken6.isValid(win) and win.isVisible():
            win.reload()
        for win in self.pin_windows:
            if shiboken6.isValid(win):
                win.update()

    def _restore_settings_dialog_state(self, dlg: SettingsDialog):
        """重建设置窗口后恢复原窗口几何与所在导航页（须在首次 show 之前）。

        新建的无父对话框会被 Qt 摆到屏幕中央；显式设置几何后 Qt 不再
        自行定位，主题/语言切换因此表现为原位刷新而非跳回屏幕中央。
        """
        if self._pending_settings_geometry is not None:
            dlg.setGeometry(self._pending_settings_geometry)
            self._pending_settings_geometry = None
        if self._pending_settings_page is not None:
            dlg.list_nav.setCurrentRow(self._pending_settings_page)
            self._pending_settings_page = None

    def _restart_settings_dialog(self):
        """主题/语言切换后重建设置窗口（销毁常驻实例，按新外观重新创建）

        重建前记录旧窗口几何与当前导航页，新窗口原位恢复，
        避免跳回屏幕中央、退回首页。
        """
        dlg = self._settings_dialog
        if dlg is None:
            return
        was_visible = shiboken6.isValid(dlg) and dlg.isVisible()
        if was_visible:
            self._pending_settings_geometry = dlg.geometry()
            self._pending_settings_page = dlg.list_nav.currentRow()
        self._discard_settings_dialog()
        if not was_visible:
            return
        self.open_settings()

    # ==================== 退出 ====================

    def _quit(self):
        self.hotkey.stop()
        QApplication.quit()

    def cleanup(self):
        """应用退出时清理"""
        self._cancel_warmup()
        self.hotkey.stop()
        self._focus_tracker.stop()
        self._discard_clipboard_window()
        worker, self._capture_worker = self._capture_worker, None
        if worker is not None:
            worker.quit()
            worker.wait(2000)
        self._discard_settings_dialog()
        for win in self.pin_windows[:]:
            if shiboken6.isValid(win):
                win.close()
        for dlg in self._ocr_dialogs[:]:
            if shiboken6.isValid(dlg):
                dlg.close()


def check_single_instance() -> bool:
    """单实例检测"""
    shared_mem = QSharedMemory("PixOCR_SingleInstance_Key")
    if shared_mem.attach():
        return False
    if not shared_mem.create(1):
        return False
    # 保持引用防止被回收
    check_single_instance._mem = shared_mem
    return True


def main():
    # 打包(PyInstaller 冻结)环境:OCR 子进程后端由可执行文件自举——
    # 命令行带 --oxocr-worker 时分发到 oxocr 的工作子进程入口。
    # 必须先于单实例检测执行，且不影响常规启动路径（见 oxocr.runtime.executor）
    if "--oxocr-worker" in sys.argv[1:]:
        sys.argv.remove("--oxocr-worker")
        from oxocr.runtime.worker import main as _oxocr_worker_main
        sys.exit(_oxocr_worker_main())

    if not check_single_instance():
        print("[PixOCR] 已有实例在运行，退出。")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("PixOCR")
    app.setApplicationVersion(__version__)
    # 应用级 Logo：未单独设图标的顶层窗口（如颜色选择框）继承此图标
    app.setWindowIcon(app_icon())

    controller = PixOCRApp()
    app.aboutToQuit.connect(controller.cleanup)
    # 事件循环起来后延迟预热：把首次截图的一次性初始化开销挪到启动期
    QTimer.singleShot(WARMUP_DELAY_MS, controller._start_warmup)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
