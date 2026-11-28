# pixocr/ui/warmup.py
"""启动预热：把「一次性的首用初始化开销」挪到启动期，截图热路径即刻可用。

问题（本机实测，双屏 5120x1600）：冷进程下第一次「快捷键 → 遮罩可见」
共 ~457ms，第二次起只要 ~100ms。拆开看：

    阶段                     首次      稳态
    抓帧                     88ms     65ms
    ScreenshotOverlay 构造   135ms    21ms
    首次 show() + paint      224ms    17ms

也就是说 ~350ms 是 Qt/mss 的**一次性**首用初始化（栅格引擎、字体图集、
窗口/DWM 表面、QSS 与图标缓存…），不是每次都要付的稳态成本。

做法：启动后延迟跑一次真实遮罩的「构造 → 全尺寸绘制 → 销毁」，把这笔一次性
开销提前付掉；随即回收工作集把内存还回去（见 utils.trim_working_set）。

实测收益（预热 + 回收）：

    首次快捷键→可见   457ms  →  99.8ms
    稳态每次截图      ~100ms →  ~100ms（无退化，连续 8 轮 99~118ms）
    启动后闲置 RSS    46MB   →  ~20MB（比现状更低）

两个关键细节：
1. `WA_DontShowOnScreen` —— 平台窗口真实创建并完成一次全尺寸绘制，但**不映射
   到屏幕**，用户看不到任何闪烁。仅热身 raster 不够：实测必须走到「真实遮罩
   按全桌面尺寸绘制」这一步，首绘惩罚才会消失（只热身裸控件仍有 ~209ms）。
   注意该属性必须同时盖住遮罩连带创建的**无父级顶层窗口**（放大镜——
   showEvent 的 0ms 定时器会把它 show 到真实屏幕上，见 _step_build 的
   新顶层窗口扫描），漏掉任何一个都会在屏幕上闪现。
2. 预热回收后内存要**立刻还回去**。预热本身会临时占用 ~105MB；
   EmptyWorkingSet 换出干净页后 RSS 回落，但下次访问是软缺页、代价极低，
   故换出不会把延迟打回去（这正是它与 SetProcessWorkingSetSize 的关键差别）。

预热还顺带覆盖 OCR 窗口模块的导入链（pixocr.ui.ocr_dialog → numpy/requests，
见 _step_ocr_import）：首次OCR的这笔主线程惰性导入冷盘下可达秒级，
提前到启动期付掉后随 reclaim 一并换出，OCR 热键即可立即跳转。

依赖方向：本模块位于 ui 层，可依赖 core 与 utils；core 不反向依赖 ui。
"""
from __future__ import annotations

import gc

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QApplication

from pixocr.core.capture.monitors import bounding_box, enum_monitors
from pixocr.core.capture.screen import ScreenCapture
from pixocr.utils.utils import trim_working_set


def _drain(rounds: int = 8) -> None:
    """冲掉 DeferredDelete 与事件队列，让 WA_DeleteOnClose 的销毁真正落地。"""
    for _ in range(rounds):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


class CaptureWarmup:
    """分步（跨事件循环）执行一次截图路径预热。

    分步而非一次性同步执行，是为了让几个耗时点各自让出一个事件循环回合，
    避免托盘在启动后被一次性冻住 ~345ms。单个 paint 调用本身无法再拆。

    is_busy 由调用方提供（PixOCRApp 用 self.overlay / pin_windows 判断），
    出现真实截图会话或贴图时预热立即让路——预热纯属优化，绝不能抢会话资源。

    任何一步异常都安静放弃，绝不影响正常截图。
    """

    def __init__(self, config, is_busy=None, on_done=None):
        self.config = config
        self.is_busy = is_busy or (lambda: False)
        self.on_done = on_done
        self.done = False
        self.cancelled = False
        self._monitors = None
        self._bbox = None
        self._image = None
        self._overlay = None

    # ── 调度 ────────────────────────────────────────────────

    def start(self) -> None:
        self._next(self._step_capture)

    def cancel(self) -> None:
        """放弃预热并回收已建资源。"""
        if self.done:
            return
        self.cancelled = True
        self._teardown()
        self._finish()

    def _next(self, fn) -> None:
        QTimer.singleShot(0, fn)

    def _skip(self) -> bool:
        """True 表示本步应放弃预热。"""
        if self.cancelled or self.is_busy():
            self.cancel()
            return True
        return False

    # ── 各步 ────────────────────────────────────────────────

    def _step_capture(self) -> None:
        if self._skip():
            return
        try:
            self._monitors = enum_monitors()
            self._bbox = bounding_box(self._monitors)
            if not self._monitors or self._bbox is None:
                raise RuntimeError("no monitors")
            self._image = ScreenCapture.capture_virtual_desktop(
                self._monitors, self._bbox)
            if self._image.isNull():
                raise RuntimeError("null capture image")
        except Exception:
            self.cancel()
            return
        self._next(self._step_build)

    def _step_build(self) -> None:
        if self._skip():
            return
        try:
            from pixocr.ui.overlay import ScreenshotOverlay

            scale = ScreenCapture.pick_desktop_scale(self._bbox)
            # 静默预热：遮罩之外，构造还会连带创建无父级的独立顶层窗口
            # （放大镜——showEvent 的 0ms 定时器会把它 show 到真实屏幕上，
            # 且要等收步 closeEvent 才关闭）。对所有新顶层窗口统一禁止
            # 上屏，只差一个就会闪。
            before = set(QApplication.topLevelWidgets())
            ov = ScreenshotOverlay(self.config, self._image, self._bbox,
                                   scale, self._monitors)
            # 先登记再配置：即便后续 setAttribute/show 抛错，cancel() 也能回收
            self._overlay = ov
            for w in QApplication.topLevelWidgets():
                if w not in before:
                    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            # 真实创建平台窗口并按全桌面几何布局，但绝不映射到屏幕
            ov.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            ov.setGeometry(ov.desktop_geo())
            ov.show()
        except Exception:
            self.cancel()
            return
        self._next(self._step_paint)

    def _step_paint(self) -> None:
        if self._skip():
            return
        try:
            ov = self._overlay
            if ov is not None:
                # 强制一次完整全尺寸绘制（真正吃掉首绘惩罚的那一步）
                ov.grab()
                ov.hide()
        except Exception:
            self.cancel()
            return
        self._next(self._step_ocr_import)

    def _step_ocr_import(self) -> None:
        """预热 OCR 窗口模块的导入链（pixocr.ui.ocr_dialog → numpy/requests）。

        main.py 在首次 OCR 时才惰性导入 OcrToolWindow，连带把 numpy 与
        requests 拉进主进程——冷盘/杀软扫描下这笔导入可达秒级，且正好
        落在遮罩尚未关闭的关键路径上。提前到启动期付掉，首次 OCR 即可
        立即跳转。必须在此处惰性导入：本模块顶层引入会让预热失去意义。
        """
        if self._skip():
            return
        try:
            import importlib
            importlib.import_module("pixocr.ui.ocr_dialog")
        except Exception:
            pass  # 预热失败不影响功能；首次 OCR 时会再付这笔导入
        self._next(self._step_reclaim)

    def _step_reclaim(self) -> None:
        self._teardown()
        # 交还预热临时占用的内存：换出干净页，下次访问为软缺页
        try:
            gc.collect()
        except Exception:
            pass
        trim_working_set()
        self._finish()

    def _teardown(self) -> None:
        ov, self._overlay = self._overlay, None
        self._image = None
        self._monitors = None
        self._bbox = None
        if ov is None:
            return
        try:
            ov.close()
            ov.deleteLater()
        except Exception:
            pass
        _drain()

    def _finish(self) -> None:
        self.done = True
        cb, self.on_done = self.on_done, None
        if cb is not None:
            try:
                cb(self)
            except Exception:
                pass


def schedule_warmup(config, delay_ms: int = 1200, is_busy=None,
                    on_done=None) -> CaptureWarmup:
    """启动后延迟启动预热（事件循环起来后调用）。"""
    warm = CaptureWarmup(config, is_busy=is_busy, on_done=on_done)
    QTimer.singleShot(max(int(delay_ms), 0), warm.start)
    return warm