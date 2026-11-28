# pixocr/ui/widgets/magnifier.py
# 放大镜 + 取色器

from PySide6.QtWidgets import (
    QWidget, QApplication
)
from PySide6.QtGui import (
    QPixmap, QPainter, QColor, QPen, QFont
)
from PySide6.QtCore import (
    Qt, QRect, QRectF, QPoint, QTimer
)

# 放大镜参数（源区域 16x16，每像素放大 12 倍 → 显示 192x192）
_CROP = 16       # 取样的源像素区域边长
_CELL = 12       # 每个源像素放大后的边长（px）
_IMG_SIZE = _CROP * _CELL  # 放大图像区域边长

# 供宿主做翻转/钳制计算的尺寸常量（窗口 = 图像区 + 信息条）
MAG_OFFSET = 20          # 跟随鼠标的偏移
MAG_WINDOW_W = _IMG_SIZE
MAG_WINDOW_H = _IMG_SIZE + 76


class MagnifierWidget(QWidget):
    """放大镜窗口"""
    def __init__(self, config=None):
        super().__init__()
        self._config = config  # 可选：宿主配置，用于信息条快捷键提示随设置联动
        self.setWindowFlags(
            Qt.FramelessWindowHint

            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(_IMG_SIZE, _IMG_SIZE + 76)
        self._pixmap = None
        self._center_pos = QPoint(0, 0)
        self._pos_text = ""  # 鼠标全局坐标
        self._color_text = ""
        self._color = None  # 当前对准像素的 QColor
        self._copied_text = ""  # 复制成功的临时提示
        self._copied_timer = QTimer(self)
        self._copied_timer.setSingleShot(True)
        self._copied_timer.timeout.connect(self._clear_copied)
        self._screen_geo = QRect()  # 截图所在屏幕的全局几何
        # 精确模式：宿主直传的底图物理采样点（绕开全局坐标换算）
        self._sample_xy: tuple[int, int] | None = None

    def set_screen_geometry(self, geo: QRect):
        """设置截图所在屏幕的几何区域（用于坐标换算和边界限制）"""
        self._screen_geo = geo

    def update_position(
        self,
        global_pos: QPoint,
        screen_pixmap: QPixmap,
        image_pos: tuple[int, int] | None = None,
    ):
        """更新放大镜位置和图像。

        image_pos 为 None（传统模式）：全局逻辑坐标换算取样，坐标条显示
        全局坐标（截图态 / 贴图「全屏」模式使用）。
        image_pos 非空（贴图「贴图内」模式）：宿主直传的底图物理像素坐标
        （贴图左上角为原点），坐标条显示贴图内坐标，取样不经全局换算。
        """
        if screen_pixmap is None or screen_pixmap.isNull():
            return
        self._center_pos = global_pos
        self._pixmap = screen_pixmap
        if image_pos is not None:
            self._sample_xy = (int(image_pos[0]), int(image_pos[1]))
            self._pos_text = f"({image_pos[0]},{image_pos[1]})"
            self._update_color_at(screen_pixmap, *self._sample_xy)
        else:
            self._sample_xy = None
            self._pos_text = f"({global_pos.x()},{global_pos.y()})"
            self._update_color_text(screen_pixmap, global_pos)

        # 放大镜跟随鼠标（右下方偏移）
        offset = QPoint(MAG_OFFSET, MAG_OFFSET)
        pos = global_pos + offset

        # 防止超出截图所在屏幕
        screen_geo = self._screen_geo
        if screen_geo.isNull():
            screen_geo = QApplication.primaryScreen().availableGeometry()
        if pos.x() + self.width() > screen_geo.right():
            pos.setX(global_pos.x() - self.width() - MAG_OFFSET)
        if pos.y() + self.height() > screen_geo.bottom():
            pos.setY(global_pos.y() - self.height() - MAG_OFFSET)

        self.move(pos)
        # 遮罩窗口 activateWindow 后会压在放大镜之上，需持续保持置顶
        if not self.isVisible():
            self.show()
        self.raise_()
        self.update()

    def update_exact(
        self,
        sample_xy: tuple[int, int],
        place_pos: QPoint,
        pixmap: QPixmap,
        pos_text: str,
    ):
        """精确模式：采样点与显示位置由宿主直接给定。

        多屏扩展模式下 Qt 屏幕表存在"原点为物理、尺寸为逻辑"的混用，
        全局坐标经副屏会产生整体偏移；此模式完全不经全局换算。
        sample_xy: 底图物理像素采样点；
        place_pos: move() 用的目标坐标（宿主已做翻转钳制与反解映射）；
        pos_text:  信息栏显示的坐标文本（真实屏幕物理坐标）。
        """
        if pixmap is None or pixmap.isNull():
            return
        self._sample_xy = (int(sample_xy[0]), int(sample_xy[1]))
        self._center_pos = place_pos
        self._pixmap = pixmap
        self._pos_text = pos_text
        self._update_color_at(pixmap, *self._sample_xy)
        self.move(place_pos)
        if not self.isVisible():
            self.show()
        self.raise_()
        self.update()

    def _update_color_text(self, pixmap: QPixmap, global_pos: QPoint):
        """传统模式：全局逻辑坐标 → 物理像素后取色"""
        if pixmap.isNull():
            self._color_text = ""
            self._color = None
            return

        # 全局坐标 → 屏内相对坐标 → 物理像素
        dpr = pixmap.devicePixelRatio()
        px = int((global_pos.x() - self._screen_geo.x()) * dpr)
        py = int((global_pos.y() - self._screen_geo.y()) * dpr)
        self._update_color_at(pixmap, px, py)

    def _update_color_at(self, pixmap: QPixmap, px: int, py: int):
        """按底图物理像素取色。

        ★ 小区域采样：仅把采样点周边 3×3 物理像素拷贝为 QImage 后读色。
        历史实现此处对整桌面底图执行 toImage()——每个鼠标移动事件都会
        产生一次整桌面级的内存分配/释放，是内存峰值与堆碎片的主要来源。
        """
        if pixmap is None or pixmap.isNull():
            self._color_text = ""
            self._color = None
            return

        bounds = QRect(0, 0, pixmap.width(), pixmap.height())
        if not bounds.contains(px, py):
            self._color_text = ""
            self._color = None
            return

        crop = QRect(px - 1, py - 1, 3, 3).intersected(bounds)
        small = pixmap.copy(crop).toImage()
        color = small.pixelColor(px - crop.x(), py - crop.y())
        self._color = color
        self._color_text = (
            f"RGB({color.red()},{color.green()},{color.blue()})\n"
            f"#{color.red():02X}{color.green():02X}{color.blue():02X}"
        )

    def color_string(self, hex_format: bool) -> str:
        """返回当前对准像素的颜色字符串（HEX 或 RGB）"""
        if self._color is None:
            return ""
        c = self._color
        if hex_format:
            return f"#{c.red():02X}{c.green():02X}{c.blue():02X}"
        return f"({c.red()},{c.green()},{c.blue()})"

    def _shortcut_hint_text(self) -> str:
        """信息条取色快捷键提示：读当前配置，设置页修改后随重绘即时联动。"""
        def disp(key: str, fallback: str) -> str:
            spec = self._config.get(key) if self._config is not None else None
            d = spec.get("display") if isinstance(spec, dict) else ""
            return (d or "").strip() or fallback

        return self.tr("{0}: 复制HEX   {1}: 复制RGB").format(
            disp('shortcut/color_hex', 'H'), disp('shortcut/color_rgb', 'R')
        )

    def show_copied_feedback(self, text: str):
        """在提示区显示“已复制”反馈，1.2 秒后恢复"""
        self._copied_text = self.tr("已复制 {0}").format(text)
        self._copied_timer.start(1200)
        self.update()

    def _clear_copied(self):
        self._copied_text = ""
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        if self._pixmap and not self._pixmap.isNull():
            # 计算裁剪区域（底图物理像素）
            if self._sample_xy is not None:
                # 精确模式：宿主直传采样点
                cx, cy = self._sample_xy
            else:
                # 传统模式：全局坐标 → 屏内相对坐标 × DPR
                dpr = self._pixmap.devicePixelRatio()
                cx = int((self._center_pos.x() - self._screen_geo.x()) * dpr)
                cy = int((self._center_pos.y() - self._screen_geo.y()) * dpr)

            crop_rect = QRect(
                cx - _CROP // 2,
                cy - _CROP // 2,
                _CROP,
                _CROP
            )

            cropped = self._pixmap.copy(crop_rect)
            # 放大图像贴满窗口左上角（无边距）
            draw_rect = QRect(0, 0, _IMG_SIZE, _IMG_SIZE)
            painter.drawImage(draw_rect, cropped.toImage())

            # 十字准星：一个放大像素宽、浅蓝半透明，中心留空显示当前对准像素
            center_idx = _CROP // 2
            cx0 = draw_rect.left() + center_idx * _CELL
            cy0 = draw_rect.top() + center_idx * _CELL

            cross_color = QColor(120, 180, 255, 110)
            painter.setPen(Qt.NoPen)
            painter.setBrush(cross_color)
            # 垂直带（避开中心像素）
            painter.drawRect(QRectF(cx0, draw_rect.top(), _CELL, cy0 - draw_rect.top()))
            painter.drawRect(QRectF(cx0, cy0 + _CELL, _CELL, draw_rect.bottom() - (cy0 + _CELL)))
            # 水平带（避开中心像素）
            painter.drawRect(QRectF(draw_rect.left(), cy0, cx0 - draw_rect.left(), _CELL))
            painter.drawRect(QRectF(cx0 + _CELL, cy0, draw_rect.right() - (cx0 + _CELL), _CELL))
            # 中心目标像素描边
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(120, 180, 255, 220), 1))
            painter.drawRect(QRectF(cx0, cy0, _CELL, _CELL))

        # 信息区（放大图像下方，深色半透明底条）
        info_y = _IMG_SIZE
        info_h = self.height() - info_y
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(30, 30, 30, 230))
        painter.drawRect(QRect(0, info_y, self.width(), info_h))
        # 分割线（1px 实线）
        painter.fillRect(QRect(0, info_y, self.width(), 1), QColor(255, 255, 255, 60))

        # 坐标
        if self._pos_text:
            painter.setPen(Qt.white)
            painter.setFont(QFont("Consolas", 9))
            painter.drawText(QRect(0, info_y + 2, self.width(), 16), Qt.AlignCenter, self._pos_text)

        # 色块（固定左侧）+ 颜色文字（在左右对称留白中居中，右侧留白与色块等宽保持平衡）
        swatch = QRect(8, info_y + 26, 18, 18)
        painter.setBrush(self._color if self._color else QColor(60, 60, 60))
        painter.setPen(QPen(QColor(160, 160, 160), 1))
        painter.drawRect(swatch)
        if self._color_text:
            painter.setPen(Qt.white)
            painter.setFont(QFont("Consolas", 10))
            side = 8 + 18 + 8  # 左侧色块占位宽度
            painter.drawText(
                QRect(side, info_y + 22, self.width() - side * 2, 30),
                Qt.AlignVCenter | Qt.AlignCenter, self._color_text
            )

        # 快捷键提示 / 复制反馈
        painter.setFont(QFont("Microsoft YaHei", 6))
        if self._copied_text:
            painter.setPen(QColor(120, 230, 120))
            painter.drawText(QRect(0, info_y + 58, self.width(), 16), Qt.AlignCenter, self._copied_text)
        else:
            painter.setPen(QColor(180, 180, 180))
            painter.drawText(
            QRect(0, info_y + 58, self.width(), 16), Qt.AlignCenter,
            self._shortcut_hint_text(),
        )

        # 亮白色细直角边框（1px 半透，体现无边感）
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 180), 1))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

        painter.end()
