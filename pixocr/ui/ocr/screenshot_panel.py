# pixocr/ui/ocr/screenshot_panel.py
"""OCR 工具窗口 — 右侧原图查看视图。

标题栏右侧「保存」按钮支持 PNG / JPG 两种格式导出（保存当前查看的
原始截图），交互样式同公式预览面板。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QImage
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QSizePolicy, QPushButton, QFileDialog,
)

from pixocr.ui.ocr.base import _title_bar_frame, _save_format_menu
from pixocr.ui.widgets import message_dialog


class ImageViewer(QWidget):
    """原图查看器：棋盘格背景 + 滚轮缩放（光标锚定）+ 拖拽平移 + 双击适配。"""

    ZOOM_MIN = 0.1
    ZOOM_MAX = 10.0
    FIT_MAX = 4.0

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self._pixmap = QPixmap(pixmap)
        dpr = self._pixmap.devicePixelRatio() or 1.0
        # 逻辑尺寸（设备无关像素），缩放/居中计算均基于它
        self._logical_w = max(1.0, self._pixmap.width() / dpr)
        self._logical_h = max(1.0, self._pixmap.height() / dpr)
        self.setMinimumSize(200, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.scale_factor = 1.0
        self.offset = QPointF(0, 0)
        self._drag_start: QPointF | None = None
        self._fitted = False

    def set_pixmap(self, pixmap: QPixmap):
        """替换查看的图片并复位为适配缩放（单窗口复用时使用）。"""
        self._pixmap = QPixmap(pixmap)
        dpr = self._pixmap.devicePixelRatio() or 1.0
        self._logical_w = max(1.0, self._pixmap.width() / dpr)
        self._logical_h = max(1.0, self._pixmap.height() / dpr)
        self.offset = QPointF(0, 0)
        self.fit()

    def fit(self):
        """重置为适配窗口的缩放并居中。"""
        w, h = self.width(), self.height()
        if w < 40 or h < 40:
            return
        s = min((w - 24) / self._logical_w,
                (h - 24) / self._logical_h, self.FIT_MAX)
        self.scale_factor = max(s, self.ZOOM_MIN)
        self.offset = QPointF(0, 0)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        cell_size = 16
        w, h = self.width(), self.height()
        color1, color2 = QColor("#ffffff"), QColor("#e8e8e8")
        for y in range(0, h, cell_size):
            for x in range(0, w, cell_size):
                is_alt = ((x // cell_size) + (y // cell_size)) % 2 == 1
                painter.fillRect(x, y, cell_size, cell_size,
                                 color2 if is_alt else color1)
        painter.setPen(QPen(QColor("#cccccc"), 1))
        painter.drawRect(0, 0, w - 1, h - 1)
        if not self._pixmap.isNull():
            pm_w = self._logical_w * self.scale_factor
            pm_h = self._logical_h * self.scale_factor
            center_x = (w - pm_w) / 2
            center_y = (h - pm_h) / 2
            target_rect = QRectF(center_x + self.offset.x(),
                                 center_y + self.offset.y(), pm_w, pm_h)
            painter.drawPixmap(target_rect, self._pixmap,
                               QRectF(self._pixmap.rect()))

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        factor = 1.15 if delta > 0 else 1 / 1.15
        old_scale = self.scale_factor
        new_scale = max(self.ZOOM_MIN, min(self.ZOOM_MAX, old_scale * factor))
        if new_scale != old_scale:
            mouse_pos = event.position()
            center = QPointF(self.width() / 2, self.height() / 2)
            rel_mouse = mouse_pos - center - self.offset
            ratio = new_scale / old_scale
            self.offset -= rel_mouse * (ratio - 1)
            self.scale_factor = new_scale
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._pixmap.isNull():
            self._drag_start = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None:
            delta = event.position() - self._drag_start
            self.offset += delta
            self._drag_start = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start = None
            self.setCursor(Qt.ArrowCursor)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.fit()
            return
        super().mouseDoubleClickEvent(event)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self._fitted and not self._pixmap.isNull():
            self._fitted = True
            self.fit()


class ScreenshotPanel(QWidget):
    """原图查看视图：标题栏（标题+保存菜单）+ 可缩放/拖拽的图片查看器。"""

    def __init__(self, image: QImage, parent=None):
        super().__init__(parent)
        self._image = image  # 当前查看的原始截图（保存用）
        self._build_ui(image)

    def _build_ui(self, image: QImage):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(_title_bar_frame(self.tr("原始截图"), self._build_save_btn()))
        self.image_viewer = ImageViewer(QPixmap.fromImage(image))
        lay.addWidget(self.image_viewer, 1)

    def _build_save_btn(self):
        """标题栏保存按钮：点击弹出 PNG / JPG 格式选择菜单。"""
        self.save_btn = QPushButton()
        self.save_btn.setObjectName("panelSaveBtn")
        self.save_btn.setFixedSize(24, 22)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setToolTip(self.tr("保存原图"))
        self.save_btn.clicked.connect(self._show_save_menu)
        return self.save_btn

    def set_image(self, image: QImage):
        """替换原图并复位缩放（单窗口复用时使用）。"""
        self._image = image
        self.image_viewer.set_pixmap(QPixmap.fromImage(image))

    # ── 保存（PNG / JPG） ─────────────────────
    def _show_save_menu(self):
        _save_format_menu(self.save_btn, (
            (self.tr("保存为 PNG"), self._save_png),
            (self.tr("保存为 JPG"), self._save_jpg),
        ))

    def _save_png(self):
        self._save_image("PNG", "screenshot.png",
                         self.tr("保存为 PNG"), "PNG (*.png)")

    def _save_jpg(self):
        # JPG 不支持 alpha 通道，落盘前转 RGB32（截图图像通常本就是不透明）
        self._save_image("JPG", "screenshot.jpg",
                         self.tr("保存为 JPG"), "JPEG (*.jpg *.jpeg)",
                         flatten=True)

    def _save_image(self, fmt: str, default_name: str,
                    dialog_title: str, file_filter: str, flatten: bool = False):
        """按格式保存当前原图；flatten=True 时去除 alpha 通道（JPG 用）。"""
        if self._image.isNull():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, dialog_title, default_name, file_filter)
        if not path:
            return
        img = self._image.convertToFormat(QImage.Format_RGB32) if flatten \
            else self._image
        try:
            if not img.save(path, fmt):
                raise OSError(f"QImage.save({fmt}) failed")
        except Exception as e:  # noqa: BLE001 磁盘/格式错误统一提示
            message_dialog.show_error(
                self, "PixOCR", self.tr("保存失败：{0}").format(e))
