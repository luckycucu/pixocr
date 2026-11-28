# pixocr/core/capture/screen.py
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QCursor, QScreen, QImage, QPainter, QColor
from PySide6.QtCore import QRect, QPoint

from pixocr.core.capture.monitors import Monitor, Rect


class ScreenCapture:
    """屏幕截图工具类"""

    @staticmethod
    def get_screen_at(pos: QPoint) -> QScreen:
        """获取包含指定全局坐标的屏幕（找不到则返回主屏）"""
        screen = QApplication.screenAt(pos)
        if screen is None:
            screen = QApplication.primaryScreen()
        return screen

    @staticmethod
    def grab_screen(screen: QScreen) -> QPixmap:
        """截取指定屏幕的完整内容（物理像素，带该屏 DPR）"""
        if screen is None:
            return QPixmap()
        # 不传坐标 → 按该屏幕原生分辨率截取完整内容
        pixmap = screen.grabWindow(0)
        pixmap.setDevicePixelRatio(screen.devicePixelRatio())
        return pixmap

    @staticmethod
    def grab_region(rect: QRect) -> QPixmap:
        """
        截取指定全局矩形区域（区域截图用，不跨屏）
        先整屏截取所在屏幕，再按物理像素裁剪，
        以适配多屏不同分辨率/缩放比例。
        """
        screen = ScreenCapture.get_screen_at(rect.center())
        if screen is None:
            return QPixmap()

        full = screen.grabWindow(0)
        dpr = screen.devicePixelRatio()

        # 全局逻辑坐标 → 该屏内相对坐标 → 物理像素坐标
        rel = rect.translated(-screen.geometry().topLeft())
        physical = QRect(
            round(rel.x() * dpr),
            round(rel.y() * dpr),
            round(rel.width() * dpr),
            round(rel.height() * dpr)
        ).intersected(full.rect())

        if physical.isEmpty():
            return QPixmap()

        pixmap = full.copy(physical)
        pixmap.setDevicePixelRatio(dpr)
        return pixmap

    @staticmethod
    def grab_fullscreen() -> QPixmap:
        """
        截取当前鼠标所在屏幕的全屏（仅单屏）
        """
        target_screen = ScreenCapture.get_screen_at(QCursor.pos())
        return ScreenCapture.grab_screen(target_screen)

    @staticmethod
    def grab_window(win_id: int) -> QPixmap:
        """截取指定窗口"""
        screen = QApplication.primaryScreen()
        if screen is None:
            return QPixmap()
        pixmap = screen.grabWindow(win_id)
        pixmap.setDevicePixelRatio(screen.devicePixelRatio())
        return pixmap

    @staticmethod
    def qt_screen_physical_rect(screen: QScreen) -> QRect:
        """Qt 屏幕的物理像素矩形（geometry × dpr，近似值）。"""
        dpr = screen.devicePixelRatio()
        g = screen.geometry()
        return QRect(
            round(g.x() * dpr), round(g.y() * dpr),
            round(g.width() * dpr), round(g.height() * dpr),
        )

    @staticmethod
    def dpr_at_physical(x: int, y: int) -> float | None:
        """按物理坐标查找所在 Qt 屏幕的 DPR（多屏缩放不一致时校正输出尺寸）。"""
        for s in QApplication.screens():
            if ScreenCapture.qt_screen_physical_rect(s).contains(int(x), int(y)):
                return s.devicePixelRatio()
        ps = QApplication.primaryScreen()
        return ps.devicePixelRatio() if ps else None

    @staticmethod
    def pick_desktop_scale(bbox: Rect) -> float:
        """虚拟桌面统一缩放系数：取包围盒中心点所在屏幕的 DPR（py-shot 同款策略）。"""
        cx = (bbox.left + bbox.right) // 2
        cy = (bbox.top + bbox.bottom) // 2
        dpr = ScreenCapture.dpr_at_physical(cx, cy)
        return dpr if dpr else 1.0

    @staticmethod
    def get_combined_geometry() -> QRect:
        """获取所有屏幕的合并几何区域"""
        screens = QApplication.screens()
        if not screens:
            return QRect()
        combined = screens[0].geometry()
        for s in screens[1:]:
            combined = combined.united(s.geometry())
        return combined

    # ── 多屏（虚拟桌面）抓取：mss 每屏并行，拼接物理像素大图 ──

    @staticmethod
    def capture_virtual_desktop(
        monitors: list[Monitor], bbox: Rect
    ) -> QImage:
        """
        并行抓取所有显示器并拼接为一张 ARGB32 大图。
        坐标空间为虚拟桌面物理像素（原点 = bbox 左上角）。
        移植自 py-shot capture.py。
        """
        import mss  # 延迟导入

        def grab(m: Monitor) -> QImage | None:
            try:
                with mss.mss() as sct:  # mss 实例不能跨线程共享
                    raw = sct.grab({
                        "left": m.rect.left,
                        "top": m.rect.top,
                        "width": m.rect.width,
                        "height": m.rect.height,
                    })
                    # BGRA 内存序在小端机上与 Format_ARGB32 一致；
                    # QImage 不接管外部缓冲，必须立即 .copy()
                    bgra = bytes(raw.bgra)
                    img = QImage(
                        bgra, raw.width, raw.height, raw.width * 4,
                        QImage.Format.Format_ARGB32,
                    )
                    if img.isNull():
                        return None
                    return img.copy()
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(len(monitors), 8)) as pool:
            results = list(pool.map(grab, monitors))

        # 直出 ARGB32_Premultiplied：ScreenshotOverlay 可零拷贝别名此画布
        # （省去加载时的一次整桌面 convertToFormat）；Source 整块覆盖绘制
        # 由 Qt 在绘制时完成格式转换
        canvas = QImage(
            bbox.width, bbox.height,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        canvas.fill(QColor(0, 0, 0))
        painter = QPainter(canvas)
        # Source：忽略源 alpha（GDI 抓帧的 alpha 可能不可靠），整块覆盖
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        for m, img in zip(monitors, results):
            if img is None or img.isNull():
                continue
            ox = m.rect.left - bbox.left
            oy = m.rect.top - bbox.top
            # 防御性裁剪，防止个别驱动返回尺寸与请求不符
            w = min(img.width(), bbox.width - ox)
            h = min(img.height(), bbox.height - oy)
            if w <= 0 or h <= 0:
                continue
            painter.drawImage(QRect(ox, oy, w, h), img, QRect(0, 0, w, h))
        painter.end()
        return canvas
