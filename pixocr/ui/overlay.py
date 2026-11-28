# pixocr/ui/overlay.py
"""
ScreenshotOverlay —— 跨屏截图遮罩主窗口（多屏模式，移植自 py-shot）。
单个无边框置顶窗口横跨整个虚拟桌面；底图为 mss 并行抓帧拼接的物理像素大图，
经统一缩放系数（包围盒中心屏 DPR）映射到控件逻辑坐标。

只做窗口设置 + 坐标换算 + 事件路由，具体逻辑委托给各 Helper。
"""
from __future__ import annotations

from PySide6.QtWidgets import QWidget, QApplication
from PySide6.QtGui import QPixmap, QPainter, QCursor, QImage
from PySide6.QtCore import Qt, Signal, QRect, QPoint, QSize, QTimer, QEvent

from pixocr.utils.config import AppConfig
from pixocr.ui.widgets.magnifier import MagnifierWidget
from pixocr.ui.edit_bar import EditBarManager
from pixocr.ui.widgets.size_badge import SizeBadgeWidget
from pixocr.core.editing.tools.editor import DrawTool

from pixocr.core.selection.selection_state import SelectionState, MIN_SELECTION_SIZE
from pixocr.core.selection.selection_renderer import SelectionRenderer, ResizeHandle
from pixocr.core.selection.window_finder import WindowFinder
from pixocr.core.selection.uia_finder import UiaFinder

from pixocr.core.editing.edit_controller import EditController
from pixocr.core.editing.edit_renderer import EditRenderer

from pixocr.core.capture import CaptureService
from pixocr.core.capture.monitors import Monitor, Rect, monitor_at
from pixocr.core.magnifier.magnifier_controller import MagnifierController
from pixocr.core.hotkey import Shortcut, ShortcutRegistry


class ScreenshotOverlay(QWidget):
    """
    跨屏半透明遮罩（覆盖整个虚拟桌面），鼠标框选截图区域。
    状态模型（单一截图态）：
    - 框选完成 → 显示编辑栏，编辑画布 = 整个虚拟桌面底图。
    - 绘制工具 / 放大镜激活 → 冻结选区，鼠标路由给编辑控制器。
    - 工具 NONE → 选区可拖动 / 拉伸 / 重选。
    - 贴图 / 保存 / 复制 = 底图 + 标注合成后裁剪选区。
    """

    captured = Signal(QPixmap, QPoint)
    edit_requested = Signal(QPixmap, QPoint)
    ocr_region_captured = Signal(QPixmap)
    ocr_requested = Signal(QPixmap)
    cancelled = Signal()

    # ── 初始化 ────────────────────────────────
    def __init__(
        self,
        config: AppConfig,
        base_image: QImage,
        bbox: Rect,
        scale: float,
        monitors: list[Monitor],
        ocr_mode: bool = False,
    ):
        super().__init__()
        self.config = config
        # OCR 模式：选区完成后直接进入OCR；智能选框由
        # ocr/smart_select_enabled 独立控制（默认关闭，见 _smart_select_enabled）
        self._ocr_mode = ocr_mode

        # 窗口属性
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setCursor(QCursor(Qt.CrossCursor))
        self.setMouseTracking(True)

        # ★ 多屏数据：物理像素大图 + 包围盒 + 统一缩放系数
        self._bbox = bbox
        self._scale = max(scale, 0.01)
        self._monitors = monitors
        # 抓帧直出 ARGB32_Premultiplied（见 ScreenCapture.capture_virtual_desktop）
        # → 直接别名，零拷贝；仅保留「暗图 + 底图 pixmap」两份常驻缓冲，
        # 选区内亮度还原由底图 pixmap 提供（不再持有独立的亮图 QImage）
        img = base_image
        if img.format() != QImage.Format.Format_ARGB32_Premultiplied:
            img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self._dark_image = SelectionRenderer.bake_dark_image(img)
        self._base_pixmap = QPixmap.fromImage(img)
        self._base_pixmap.setDevicePixelRatio(self._scale)

        # 几何 = 包围盒 / 缩放系数（支持负坐标副屏）
        self.setGeometry(self.desktop_geo())
        self.setUpdatesEnabled(False)
        # 初始提示文字居中于主屏（物理原点 0,0 的显示器）
        self._hint_rect = self._primary_local_rect()

        # ★ 委托对象（选区工作在控件本地逻辑坐标，边界即虚拟桌面）
        self.selection = SelectionState(
            self.rect(), config.snap_threshold, config.snap_enabled,
            config.handle_size,
        )
        self.selection_renderer = SelectionRenderer(config, ocr_mode=ocr_mode)
        self.window_finder = WindowFinder(self._collect_own_winids())
        self.uia_finder = UiaFinder(self._collect_own_winids())
        self._press_pos = QPoint(0, 0)
        self.edit_ctrl = EditController(self)
        self.edit_ctrl.edit_pixmap = self._base_pixmap
        self.edit_renderer = EditRenderer()
        self.capture_svc = CaptureService(self, config)
        self.magnifier_ctrl = MagnifierController(
            MagnifierWidget(config), self.desktop_geo(),
        )
        self.magnifier = self.magnifier_ctrl.magnifier
        self.magnifier.set_screen_geometry(self.desktop_geo())

        # UI 子组件
        # attach_to_host=False：截图态行为（显示关闭截图、放大镜不弹子框）；
        # parent_to_host=True：编辑栏/设置栏挂靠本窗口（owned 窗口，与颜色对话框
        # 同 z 序组，模态选色时不再被系统隐藏——与贴图态同机制）
        self.edit_bar_mgr = EditBarManager(
            self, attach_to_host=False, parent_to_host=True,
        )

        # 选区尺寸徽章：框选完成后左上角可编辑 宽×高（OCR 模式不显示）
        self._size_badge = SizeBadgeWidget(self)
        self._size_badge.hide()
        self._size_badge.size_edited.connect(self._apply_badge_size)
        # 悬停徽章时隐藏放大镜（复用遮罩 eventFilter 的 Enter 处理）
        for _w in (self._size_badge, self._size_badge.w_spin,
                   self._size_badge.h_spin):
            self.install_event_filter(_w)
        # 尺寸变化后编辑栏重排计时器（滚轮连击合并，避免连续标定落位卡顿）
        self._bar_reposition_timer = QTimer(self)
        self._bar_reposition_timer.setSingleShot(True)
        self._bar_reposition_timer.setInterval(120)
        self._bar_reposition_timer.timeout.connect(self.edit_bar_mgr.reposition)

    # ─────────────────────────────────────────────
    # 坐标换算（本地逻辑 ↔ 虚拟桌面物理像素）
    # ─────────────────────────────────────────────
    def desktop_geo(self) -> QRect:
        """覆盖窗应占的逻辑几何：包围盒 / 缩放系数。"""
        s = self._scale
        b = self._bbox
        return QRect(
            round(b.left / s), round(b.top / s),
            round(b.width / s), round(b.height / s),
        )

    def local_to_physical(self, pos: QPoint) -> tuple[int, int]:
        """控件本地逻辑坐标 → 虚拟桌面物理像素坐标。"""
        return (
            self._bbox.left + round(pos.x() * self._scale),
            self._bbox.top + round(pos.y() * self._scale),
        )

    def phys_rect_to_local(self, rect: QRect) -> QRect:
        """虚拟桌面物理像素矩形 → 控件本地逻辑矩形（裁剪到窗内）。"""
        s = self._scale
        ox, oy = self._bbox.left, self._bbox.top
        x0 = round((rect.left() - ox) / s)
        y0 = round((rect.top() - oy) / s)
        x1 = round((rect.right() + 1 - ox) / s)   # Win32 右下边为开区间
        y1 = round((rect.bottom() + 1 - oy) / s)
        return QRect(x0, y0, max(0, x1 - x0), max(0, y1 - y0)) \
            .intersected(self.rect())

    def scale_factor(self) -> float:
        return self._scale

    def _primary_local_rect(self) -> QRect:
        """主屏在控件内的本地矩形（Windows 约定物理原点 0,0 的即为主屏）。

        用于初始提示文字居中显示；未命中时回退整个画布。
        """
        for m in self._monitors:
            if m.rect.left == 0 and m.rect.top == 0:
                r = self.phys_rect_to_local(
                    QRect(m.rect.left, m.rect.top,
                          m.rect.width, m.rect.height)
                )
                if r.isValid() and not r.isNull():
                    return r
                break
        return QRect(QPoint(0, 0), self.desktop_geo().size())

    def native_to_qt_global(self, nx: int, ny: int) -> QPoint:
        """物理像素 → Qt 逻辑全局坐标（按本机屏幕表反解）。

        多屏扩展下 Qt 屏幕表存在"原点为物理、尺寸为逻辑"的混用：
        mapToGlobal/move 经副屏区域会产生整体偏移，须逐屏反解绕开。
        """
        mon = monitor_at(self._monitors, nx, ny)
        if mon is None:
            # 屏间缝隙：取中心最近的显示器
            mon = min(
                self._monitors,
                key=lambda m: (abs(nx - (m.rect.left + m.rect.width // 2))
                               + abs(ny - (m.rect.top + m.rect.height // 2))),
            )
        s = self._scale
        return QPoint(
            round(mon.rect.left + (nx - mon.rect.left) / s),
            round(mon.rect.top + (ny - mon.rect.top) / s),
        )

    def _magnifier_place_native(self, nx: int, ny: int) -> tuple[int, int]:
        """放大镜窗口原生位置：跟随鼠标右下方，越界翻转（虚拟桌面物理边界）。"""
        from pixocr.ui.widgets.magnifier import MAG_OFFSET, MAG_WINDOW_W, MAG_WINDOW_H
        b = self._bbox
        px, py = nx + MAG_OFFSET, ny + MAG_OFFSET
        if px + MAG_WINDOW_W > b.right:
            px = nx - MAG_WINDOW_W - MAG_OFFSET
        if py + MAG_WINDOW_H > b.bottom:
            py = ny - MAG_WINDOW_H - MAG_OFFSET
        return px, py

    def _magnifier_exact_update(self, local: QPoint, pixmap) -> None:
        """放大镜精确更新：事件本地坐标直推采样点与原生位置。"""
        if not self._magnifier_enabled:
            return  # OCR 模式未启用放大镜：所有更新路径均不再唤出
        if pixmap is None or pixmap.isNull():
            return  # 会话已拆除（closeEvent 释放缓冲）时的遗留定时器触发
        nx, ny = self.local_to_physical(local)
        px, py = self._magnifier_place_native(nx, ny)
        self.magnifier_ctrl.update_screen_position_exact(
            (nx - self._bbox.left, ny - self._bbox.top),
            self.native_to_qt_global(px, py),
            pixmap,
            f"({nx},{ny})",
        )

    def _cursor_local(self) -> QPoint:
        """真实光标的控件本地坐标（OS 级 GetCursorPos，绕开失真的全局换算）。"""
        import ctypes
        import ctypes.wintypes as wt
        pt = wt.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        s = self._scale
        lx = round((pt.x - self._bbox.left) / s)
        ly = round((pt.y - self._bbox.top) / s)
        r = self.rect()
        return QPoint(max(r.left(), min(lx, r.right())),
                      max(r.top(), min(ly, r.bottom())))

    # ─────────────────────────────────────────────
    # 绘制
    # ─────────────────────────────────────────────
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # 先绘制压暗底图 / 选区（py-shot 式：暗图 + 选区内还原亮度）
        self.selection_renderer.render(
            painter, self.selection,
            self._base_pixmap, self._dark_image,
            self.width(), self.height(),
            self._scale,
            self._hint_rect,
            hint_text=(
                "拖动鼠标框选要识别的文字区域\n ESC 取消"
                if self._ocr_mode else None
            ),
            # 尺寸徽章可见时跳过绘制文本标签，避免两者同屏重复
            show_size_label=not self._size_badge.isVisible(),
        )
        # 存在标注时，在遮罩之上叠加标注层（整桌面画布，不重复绘制底图）
        if self._has_annotations():
            self.edit_renderer.render(
                painter, self.edit_ctrl, self,
                draw_border=False, draw_base=False,
            )
        painter.end()

    # ─────────────────────────────────────────────
    # 鼠标事件路由
    # ─────────────────────────────────────────────
    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        self._press_pos = pos

        # 关闭下拉菜单
        if self.edit_bar_mgr.dropdown is not None:
            self.edit_bar_mgr.close_dropdown()

        self.edit_ctrl.text_mgr.commit_input()

        # ★ 截图态：绘制工具 / 放大镜激活 → 冻结选区，整屏画布交给编辑控制器
        if self._editing_active():
            if event.button() == Qt.LeftButton:
                self.edit_ctrl.on_mouse_press(self.view_to_canvas(pos))
            return

        # ★ 框选模式
        if event.button() == Qt.LeftButton:
            if self.selection.selected:
                handle = self.selection.get_resize_handle(pos)
                if handle != ResizeHandle.NONE:
                    self.selection.begin_resize(handle)
                    self.setCursor(SelectionState.get_resize_cursor(handle))
                    # 拖动期间隐藏子栏，松开按新位置恢复
                    self.edit_bar_mgr.set_suspended(True)
                    self._size_badge.hide()
                    self.magnifier.hide()
                    return
                if self.selection.rect.contains(pos):
                    self.selection.begin_move(pos)
                    self.setCursor(Qt.SizeAllCursor)
                    self.edit_bar_mgr.set_suspended(True)
                    self._size_badge.hide()
                    self.magnifier.hide()
                else:
                    self._reset_selection()
                return
            self.selection.start_select(pos)

        elif event.button() == Qt.RightButton:
            if self.selection.selected:
                self._reset_selection()
            else:
                self.capture_svc.cancel()

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        self.selection.current_pos = pos

        if self._editing_active():
            self.edit_ctrl.on_mouse_move(self.view_to_canvas(pos))
            return

        if self.selection.resizing:
            # 子栏挂起中，松开时统一按新选区重排
            self.selection.apply_resize(pos, self.width(), self.height())
            self.update()
            return

        if self.selection.moving:
            self.selection.update_move(pos, self.width(), self.height())
            self.update()
            return

        if self.selection.selecting:
            self.selection.update_select(pos)
            self.update()

        elif self.selection.selected:
            handle = self.selection.get_resize_handle(pos)
            if handle != ResizeHandle.NONE:
                self.setCursor(SelectionState.get_resize_cursor(handle))
            elif self.selection.rect.contains(pos):
                self.setCursor(Qt.SizeAllCursor)
            else:
                self.setCursor(Qt.CrossCursor)
            self.magnifier.hide()
            return

        # 智能框选：空闲态悬停检测候选窗口（本地坐标直推，不经全局换算；
        # 开关按模式区分：OCR 用独立选项，默认关闭）
        gp = self.mapToGlobal(pos)
        if self._smart_select_enabled and not self.selection.selecting:
            self._update_pending(pos)

        if self.is_over_toolbar(gp):
            self.magnifier.hide()
        else:
            # 精确模式：本地坐标直推，绕开多屏副屏的全局换算偏移
            self._magnifier_exact_update(pos, self._base_pixmap)

    def mouseReleaseEvent(self, event):
        if self._editing_active():
            if event.button() == Qt.LeftButton:
                self.edit_ctrl.on_mouse_release(
                    self.view_to_canvas(event.position().toPoint())
                )
            return

        if self.selection.resizing:
            if event.button() == Qt.LeftButton:
                self.selection.end_resize()
                self.setCursor(Qt.CrossCursor)
                self.edit_bar_mgr.set_suspended(False)
                self._update_size_badge()
            return

        if self.selection.moving:
            if event.button() == Qt.LeftButton:
                self.selection.end_move()
                self._restore_cursor_after_move()
                self.edit_bar_mgr.set_suspended(False)
                self._update_size_badge()
            return

        if event.button() == Qt.LeftButton and self.selection.selecting:
            # ★ 智能框选：单击（无拖拽）命中候选窗口 → 直接选中该窗口
            if self._is_click(event.position().toPoint()):
                if self.selection.apply_pending():
                    self.magnifier.hide()
                    self.update()
                    self._enter_capture_state()
                    return
                if self._smart_select_enabled:
                    # 单击空白处：不取消截图，保持悬停检测
                    self.selection.clear_pending()
                    self.update()
                    return
            if self.selection.finish_select():
                self.selection.clear_pending()
                self.magnifier.hide()
                self.update()
                self._enter_capture_state()
            else:
                self.capture_svc.cancel()

    def mouseDoubleClickEvent(self, event):
        if self._editing_active():
            if event.button() == Qt.LeftButton:
                self.edit_ctrl.on_double_click(
                    self.view_to_canvas(event.position().toPoint())
                )
            return
        if self.selection.selected and event.button() == Qt.LeftButton:
            self.capture_svc.confirm_capture()

    # ─────────────────────────────────────────────
    # 滚轮：编辑态调节当前工具粗细（选中圆形光标的四种工具）
    # ─────────────────────────────────────────────
    def wheelEvent(self, event):
        if self._editing_active():
            delta = event.angleDelta().y()
            if delta == 0:
                pixel_delta = event.pixelDelta()
                if not pixel_delta.isNull():
                    delta = pixel_delta.y()
            if delta != 0:
                self.edit_ctrl.adjust_tool_width(1 if delta > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    # ─────────────────────────────────────────────
    # 键盘（统一快捷键注册表：按键 + 状态条件匹配）
    # ─────────────────────────────────────────────
    def keyPressEvent(self, event):
        sc = ShortcutRegistry.match_window(type(self), event, self)
        if sc is not None:
            sc.handler(self)
            return
        super().keyPressEvent(event)

    def _copy_color(self, hex_format: bool) -> None:
        text = self.magnifier.color_string(hex_format)
        if text:
            QApplication.clipboard().setText(text)
            self.magnifier.show_copied_feedback(text)

    def changeEvent(self, event):
        """点击其它软件导致失活时，提交未完成的文字输入。"""
        if event.type() == QEvent.ActivationChange:
            self.edit_ctrl.text_mgr.commit_input()
        super().changeEvent(event)

    # ─────────────────────────────────────────────
    # 事件过滤（文字编辑器）
    # ─────────────────────────────────────────────
    def eventFilter(self, obj, event):
        tm = self.edit_ctrl.text_mgr
        if obj is tm.active_editor:
            return tm.handle_key_event(event)
        if event.type() == QEvent.Enter:
            self.magnifier.hide()
        return super().eventFilter(obj, event)

    # ─────────────────────────────────────────────
    # 截图态控制（供 editbar / 内部路由调用）
    # ─────────────────────────────────────────────
    def _editing_active(self) -> bool:
        """截图态是否处于「编辑模式」：有选区且绘制工具 / 放大镜激活（冻结选区）。"""
        ctrl = self.edit_ctrl
        return (
            self.selection.selected
            and (ctrl.current_tool != DrawTool.NONE or ctrl.edit_magnifier_on)
        )

    def _has_annotations(self) -> bool:
        """是否存在需要叠加绘制的标注内容（已保存 / 绘制中 / 文字编辑中 / 标记预览）。"""
        ctrl = self.edit_ctrl
        return bool(
            ctrl.shapes or ctrl.drawing or ctrl.text_mgr.is_editing
            or ctrl.marker_preview_pos is not None
        )

    def leaveEvent(self, event):
        """鼠标离开遮罩：清除标记预览，避免残留。"""
        self.edit_ctrl.clear_marker_preview()
        super().leaveEvent(event)

    def _enter_capture_state(self) -> None:
        """选框完成 → 截图态：显示编辑栏（替换旧工具栏），可即时整屏标注。"""
        if self._ocr_mode:
            # OCR 模式：不进编辑态，直接裁剪选区交给OCR流程
            self._finish_ocr_selection()
            return
        ctrl = self.edit_ctrl
        ctrl.text_mgr.commit_input()
        ctrl.editing = True
        ctrl.current_tool = DrawTool.NONE
        ctrl._apply_cursor()
        self.edit_bar_mgr.show_editbar()
        self._update_size_badge()

    def set_edit_tool(self, tool: DrawTool):
        """设置编辑工具（委托给 EditController）。"""
        self.edit_ctrl.set_tool(tool)

    def _finish_ocr_selection(self) -> None:
        """OCR 模式收尾：裁剪选区 → 立即关闭遮罩 → 发信号弹 OCR 窗口。

        遮罩必须先关：ocr_region_captured 直连主控制器的同步槽，若先
        emit，构建 OCR 窗口（首次还有惰性导入）期间遮罩仍全屏可见，
        用户会盯着冻结的截图界面等。与 on_bar_ocr 保持同一顺序。"""
        pixmap = self.capture_svc.crop_selection()
        self.capture_svc.cancel()
        if not pixmap.isNull():
            self.ocr_region_captured.emit(pixmap)

    def toggle_edit_magnifier(self, checked: bool):
        """切换编辑放大镜（委托给 EditController）。"""
        self.edit_ctrl.toggle_magnifier(checked)

    # ─────────────────────────────────────────────
    # EditHost 接口（ScreenshotOverlay 与 PinWindow 共用编辑管线）
    # ─────────────────────────────────────────────
    def host_widget(self):
        return self

    def install_event_filter(self, target):
        target.installEventFilter(self)

    def set_cursor(self, shape):
        self.setCursor(shape)

    def edit_zoom(self) -> float:
        return 1.0

    def canvas_size(self) -> QSize:
        pm = self.edit_ctrl.edit_pixmap
        if pm is None or pm.isNull():
            return QSize(0, 0)
        dpr = pm.devicePixelRatio()
        # round 而非 int：与 desktop_geo 的换算保持一致（非整数 DPR 下避免 1px 偏差）
        return QSize(round(pm.width() / dpr), round(pm.height() / dpr))

    def canvas_rect_in_view(self) -> QRect:
        return QRect(QPoint(0, 0), self.canvas_size())

    def canvas_origin_in_view(self) -> QPoint:
        """截图遮罩无阴影边距：内容原点即视图原点。"""
        return QPoint(0, 0)

    def edit_bar_anchor_rect(self) -> QRect:
        """编辑栏锚点：截图态贴选区（选区未选定时退回整个画布）。"""
        if self.selection.rect.isValid():
            return self.selection.rect
        return QRect(QPoint(0, 0), self.canvas_size())

    def canvas_to_view(self, p: QPoint) -> QPoint:
        return p

    def view_to_canvas(self, p: QPoint) -> QPoint:
        """整桌面画布：视图坐标 == 画布坐标，钳制到桌面内（防标注画出边界）。"""
        c = self.canvas_size()
        return QPoint(
            max(0, min(c.width() - 1, p.x())),
            max(0, min(c.height() - 1, p.y())),
        )

    def render_setup(self, painter):
        """编辑态下视图坐标 == 画布坐标，无需额外变换。"""

    def canvas_top_left_global(self) -> QPoint:
        return self.mapToGlobal(QPoint(0, 0))

    def map_to_global(self, p: QPoint) -> QPoint:
        return self.mapToGlobal(p)

    def map_from_global(self, gp: QPoint) -> QPoint:
        return self.mapFromGlobal(gp)

    def screen_geometry(self) -> QRect:
        return self.desktop_geo()

    def placement_bounds(self) -> QRect:
        """子栏钳制边界：编辑栏等均为本窗子窗口，定位以宿主本地坐标表达，
        边界用画布本地矩形（见 is_child_bars_local）。"""
        return self.canvas_rect_in_view()

    # 编辑栏/设置栏/下拉均为本窗 owned 窗口：锚点/边界按宿主本地坐标处理
    is_child_bars_local = True

    def calibrated_move(self, widget, nx: int, ny: int) -> None:
        """把 owned 子窗口精确移动到虚拟桌面原生坐标 (nx, ny)。

        本机上 owned 顶层窗口 move() 参数的坐标解释随屏幕表状态变化
        （父偏移是否参与、逐屏表原点物理/逻辑混用），无固定公式可依；
        故在目标附近实测「move 参数 → 原生位置」的线性映射（两次探针
        位移求斜率与截距）后求逆写回，对任何状态均成立。
        """
        import ctypes
        import ctypes.wintypes as wt

        hwnd = int(widget.winId())
        user32 = ctypes.windll.user32
        GetWindowRect = user32.GetWindowRect
        GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]

        def native_top_left() -> tuple[int, int]:
            rc = wt.RECT()
            GetWindowRect(hwnd, ctypes.byref(rc))
            return rc.left, rc.top

        g0 = self.native_to_qt_global(nx, ny)
        widget.move(g0)
        QApplication.processEvents()
        n1x, n1y = native_top_left()

        dx, dy = QPoint(64, 0), QPoint(0, 48)
        widget.move(g0 + dx)
        QApplication.processEvents()
        n2x, _ = native_top_left()
        widget.move(g0 + dy)
        QApplication.processEvents()
        _, n3y = native_top_left()

        kx = (n2x - n1x) / 64.0 if n2x != n1x else self._scale
        ky = (n3y - n1y) / 48.0 if n3y != n1y else self._scale
        if abs(kx) < 1e-6:
            kx = self._scale
        if abs(ky) < 1e-6:
            ky = self._scale

        gx = round(g0.x() + (nx - n1x) / kx)
        gy = round(g0.y() + (ny - n1y) / ky)
        widget.move(QPoint(gx, gy))
        QApplication.processEvents()

    def magnifier_set_edit(self, pixmap):
        self.magnifier_ctrl.set_edit_region(pixmap, self.canvas_top_left_global())

    def update_edit_magnifier(self, view_pos: QPoint):
        gp = self.map_to_global(view_pos)
        if self.is_over_toolbar(gp):
            self.magnifier.hide()
            return
        # 精确模式：画布采样点与原生位置均由本地坐标直推
        s = self._scale
        nx, ny = self.local_to_physical(view_pos)
        px, py = self._magnifier_place_native(nx, ny)
        self.magnifier_ctrl.update_edit_position_exact(
            (round(view_pos.x() * s), round(view_pos.y() * s)),
            self.native_to_qt_global(px, py),
            self.edit_ctrl.edit_pixmap,
            f"({nx},{ny})",
        )

    def magnifier_disable(self):
        self.magnifier_ctrl.restore_to_screen()
        self.magnifier.hide()

    def magnifier_hide(self):
        self.magnifier.hide()

    # ── 放大镜「贴图内 / 全屏」：截图态不支持，no-op（协议补齐） ──
    magnifier_outside = False

    def set_magnifier_outside(self, checked: bool):
        pass

    def window_pos(self) -> QPoint:
        return self.pos()

    def begin_window_drag(self, canvas_pos: QPoint):
        self._drag_start_global = self.mapToGlobal(canvas_pos)
        self._drag_origin_global = self.pos()

    def drag_window_to(self, canvas_pos: QPoint):
        delta = self.mapToGlobal(canvas_pos) - self._drag_start_global
        self.move(self._drag_origin_global + delta)
        self.reposition_bars()

    def end_window_drag(self):
        pass

    def on_bar_confirm(self):
        self.capture_svc.confirm_capture()

    def on_bar_copy(self):
        self.capture_svc.on_copy()

    def on_bar_save(self):
        self.capture_svc.on_save()

    def on_bar_exit(self):
        self.capture_svc.cancel_screenshot()

    def on_bar_ocr(self):
        """编辑栏「OCR」：裁剪选区 → 退出截图 → 弹出 OCR 界面。"""
        pixmap = self.capture_svc.crop_selection()
        self.capture_svc.cancel_screenshot()
        if not pixmap.isNull():
            self.ocr_requested.emit(pixmap)

    # ─────────────────────────────────────────────
    # 选区尺寸徽章（框选完成后左上角可编辑 宽×高）
    # ─────────────────────────────────────────────
    def _update_size_badge(self) -> None:
        """按选区状态显示/隐藏徽章，并同步位置与数值（物理像素）。

        框选拖拽/拖动/拉伸期间隐藏，由渲染器文本标签接管实时反馈。
        """
        badge = self._size_badge
        sel = self.selection
        if (self._ocr_mode or not sel.selected or not sel.rect.isValid()
                or sel.selecting or sel.moving or sel.resizing):
            badge.hide()
            return
        badge.adjustSize()
        r = sel.rect
        x = r.left()
        y = r.top() - badge.height() - 6
        if y < 0:
            # 贴顶放不下：转入选区内侧（与绘制标签同规则）
            y = r.top() + 8
        x = max(0, min(x, self.width() - badge.width()))
        y = max(0, min(y, self.height() - badge.height()))
        badge.move(x, y)
        s = self._scale
        badge.set_values(round(r.width() * s), round(r.height() * s))
        if not badge.isVisible():
            badge.show()
            badge.raise_()

    def _apply_badge_size(self, w_phys: int, h_phys: int) -> None:
        """徽章提交新尺寸：左上角锚定，钳制到桌面边界与最小选区。"""
        sel = self.selection
        if not sel.selected or not sel.rect.isValid():
            return
        r = sel.rect
        s = self._scale
        new_w = min(max(round(w_phys / s), MIN_SELECTION_SIZE),
                    self.width() - r.left())
        new_h = min(max(round(h_phys / s), MIN_SELECTION_SIZE),
                    self.height() - r.top())
        if new_w != r.width() or new_h != r.height():
            r.setWidth(new_w)
            r.setHeight(new_h)
            sel.start_pos = r.topLeft()
            sel.end_pos = r.bottomRight()
            self.update()
        self._update_size_badge()  # 回写实际值（四舍五入/钳制差异）
        if self.edit_bar_mgr.editbar is not None:
            self._bar_reposition_timer.start()

    # ─────────────────────────────────────────────
    # 内部辅助
    # ─────────────────────────────────────────────
    CLICK_THRESHOLD = 5  # 按下-释放位移阈值：小于视为单击

    def _collect_own_winids(self) -> set:
        """本进程所有顶层窗口句柄，智能框选时跳过自身窗口。"""
        ids = {w.winId() for w in QApplication.topLevelWidgets()}
        return ids

    def _is_click(self, pos: QPoint) -> bool:
        return (pos - self._press_pos).manhattanLength() < self.CLICK_THRESHOLD

    @property
    def _smart_select_enabled(self) -> bool:
        """当前会话的智能选框开关：OCR 模式用独立选项，普通截图用全局开关。"""
        if self._ocr_mode:
            return self.config.ocr_smart_select_enabled
        return self.config.smart_select_enabled

    @property
    def _magnifier_enabled(self) -> bool:
        """当前会话的放大镜开关：OCR 模式用独立选项（默认关闭），普通截图恒开。"""
        if self._ocr_mode:
            return self.config.ocr_magnifier_enabled
        return True

    def _update_pending(self, local_pos: QPoint) -> None:
        """悬停检测候选窗口；候选裁剪到鼠标所在显示器（自动框选不跨屏）。

        local_pos: 控件本地坐标（鼠标事件直传，绕开多屏全局换算偏移）。
        """
        if self.is_over_toolbar(self.mapToGlobal(local_pos)):
            if self.selection.pending_rect.isValid():
                self.selection.clear_pending()
                self.update()
            return

        px, py = self.local_to_physical(local_pos)

        # 鼠标所在显示器（找不到则视为无效区域）
        mon = monitor_at(self._monitors, px, py)
        if mon is None:
            if self.selection.pending_rect.isValid():
                self.selection.clear_pending()
                self.update()
            return

        if self.config.smart_select_level == "element":
            rect = self._find_element(px, py)
        elif self.config.smart_select_level == "control":
            rect = self.window_finder.find_control_rect(
                px, py,
                include_titlebar=self.config.smart_select_titlebar,
            )
        else:
            rect = self.window_finder.find_window_rect(
                px, py,
                include_titlebar=self.config.smart_select_titlebar,
            )
        if rect is None or rect.isNull():
            pending = QRect()
        else:
            # 物理 → 本地逻辑，并裁剪到所在显示器与窗内
            pending = self.phys_rect_to_local(rect)
            mon_geo = QRect(mon.rect.left, mon.rect.top,
                            mon.rect.width, mon.rect.height)
            pending = pending.intersected(self.phys_rect_to_local(mon_geo))
        if pending != self.selection.pending_rect:
            self.selection.set_pending(pending)
            self.update()

    def _find_element(self, px: int, py: int) -> QRect | None:
        """控件元素级识别：窗口切换时由 UiaFinder 缓存内过滤，失败回退子窗口级。"""
        root = self.window_finder.window_at(px, py)
        if root:
            rect = self.uia_finder.find_element_rect(root, px, py)
            if rect is not None:
                return rect
        return self.window_finder.find_control_rect(
            px, py,
            include_titlebar=self.config.smart_select_titlebar,
        )

    def reposition_bars(self):
        self.edit_bar_mgr.reposition()

    def is_over_toolbar(self, global_pos: QPoint) -> bool:
        return self.edit_bar_mgr.is_over_any(global_pos)

    def _reset_selection(self):
        self.selection.reset()
        self.edit_bar_mgr.hide_editbar()
        self._size_badge.hide()
        self.edit_ctrl.reset_edit_state()
        self.edit_ctrl.edit_pixmap = self._base_pixmap
        # OS 级光标位置反推本地坐标（精确模式）
        self._magnifier_exact_update(self._cursor_local(), self._base_pixmap)
        self.update()

    def _restore_cursor_after_move(self):
        if self.edit_ctrl.editing:
            self.edit_ctrl._apply_cursor()
        else:
            self.setCursor(Qt.CrossCursor)

    # ─────────────────────────────────────────────
    # 生命周期
    # ─────────────────────────────────────────────
    def closeEvent(self, event):
        self.edit_bar_mgr.hide_editbar()
        if hasattr(self, "magnifier"):
            self.magnifier_ctrl.restore_to_screen()
            self.magnifier.close()
            # 释放放大镜引用的整桌面底图（随会话结束立即归还，不等包装器回收）
            self.magnifier._pixmap = None
        # 会话结束即释放大缓冲：编辑画布/标注/暗图/底图
        # （captured 已在 close 前发出，贴图窗口持有隐式共享副本，不受影响）
        self.edit_ctrl.reset_edit_state()
        self._dark_image = None
        self._base_pixmap = None
        super().closeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.setUpdatesEnabled(True)
        def _init_mag():
            if not self.selection.selected:
                self._magnifier_exact_update(self._cursor_local(),
                                             self._base_pixmap)
        QTimer.singleShot(0, _init_mag)


# ─────────────────────────────────────────────
# 快捷键注册（截图窗口：键 + 状态条件，设置页可配置）
# ─────────────────────────────────────────────
_OVERLAY_TOOL_KEYS = {
    "edit/tool_shape": DrawTool.SHAPE,
    "edit/tool_arrow": DrawTool.ARROW,
    "edit/tool_pen": DrawTool.PEN,
    "edit/tool_text": DrawTool.TEXT,
    "edit/tool_marker": DrawTool.MARKER,
    "edit/tool_mosaic": DrawTool.MOSAIC,
    "edit/tool_eraser": DrawTool.ERASER,
}


def _register_overlay_shortcuts():
    reg = ShortcutRegistry.register
    host = ScreenshotOverlay
    sel = lambda h: h.selection.selected
    reg(host, Shortcut("shortcut/cancel",
                       handler=lambda h: h.capture_svc.cancel()))
    reg(host, Shortcut("shortcut/confirm", condition=sel,
                       handler=lambda h: h.capture_svc.confirm_capture()))
    reg(host, Shortcut("shortcut/undo", condition=sel,
                       handler=lambda h: h.edit_ctrl.undo()))
    reg(host, Shortcut("shortcut/redo", condition=sel,
                       handler=lambda h: h.edit_ctrl.redo()))
    reg(host, Shortcut("shortcut/copy", condition=sel,
                       handler=lambda h: h.capture_svc.on_copy()))
    reg(host, Shortcut("shortcut/save", condition=sel,
                       handler=lambda h: h.capture_svc.on_save()))
    mag = lambda h: h.edit_ctrl.edit_magnifier_on or not h.selection.selected
    reg(host, Shortcut("shortcut/color_hex", condition=mag,
                       handler=lambda h: h._copy_color(True)))
    reg(host, Shortcut("shortcut/color_rgb", condition=mag,
                       handler=lambda h: h._copy_color(False)))
    # 编辑栏：7 个绘制工具 + 放大镜（状态 = 存在选区）
    for cfg_key, tool in _OVERLAY_TOOL_KEYS.items():
        reg(host, Shortcut(cfg_key, condition=sel,
                           handler=lambda h, t=tool: h.edit_bar_mgr.activate_tool(t)))
    reg(host, Shortcut("edit/magnifier", condition=sel,
                       handler=lambda h: h.edit_bar_mgr.activate_magnifier()))


_register_overlay_shortcuts()
