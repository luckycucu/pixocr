# PixOCR/ui/pin_window.py
import ctypes
import sys

from PySide6.QtWidgets import (
    QWidget, QApplication, QFileDialog
)
from PySide6.QtGui import (
    QPixmap, QPainter, QColor, QPen, QFont, QTransform, QCursor, QPainterPath
)
from PySide6.QtCore import Qt, QPoint, QRect, QRectF, QSize, QTimer, QEvent, Signal

from pixocr.core.editing.edit_controller import EditController
from pixocr.core.editing.edit_renderer import EditRenderer
from pixocr.core.editing.canvas_transform import ROT_CW, ROT_CCW, FLIP_H, FLIP_V
from pixocr.core.capture.screen import ScreenCapture
from pixocr.ui.edit_bar import EditBarManager
from pixocr.core.editing.tools.editor import DrawTool
from pixocr.ui.widgets.magnifier import MagnifierWidget
from pixocr.ui.widgets.pin_context_menu import PinContextMenu
from pixocr.core.magnifier.magnifier_controller import MagnifierController
from pixocr.core.hotkey import Shortcut, ShortcutRegistry, spec_wheel_matches
from pixocr.utils.config import AppConfig


class PinWindow(QWidget):
    """
    置顶贴图窗口（单一 widget，贴图状态与编辑状态共用）。

    - 无边框、默认不置顶（正常窗口层级）
    - 左键拖动 + 点击前置
    - 滚轮缩放（10%~500%），缩放同时作用于底图与标注层；滚轮快捷键（修饰键+滚轮
      调节透明度）由 core/hotkey.py 统一管理，默认 Alt+滚轮（10~100，100=不透明）
    - 双击关闭（编辑态双击=文字标注编辑）
    - 右键菜单（含「置顶」开关 / 缩放 / 旋转 / 透明度 / 编辑）
    - 编辑：原地进入 EditBar 编辑，标注以矢量数据叠加在底图上，
      Ctrl+Z/Y 撤销，完成/取消后贴图仍保留标注

    架构（EditHost 实现，与 ScreenshotOverlay 共用编辑管线）：
        base_pixmap（底图） ──┬── 渲染于同一 widget
        shapes（标注数据层） ─┘
        scale / opacity 等变换同时作用于两层
    """

    LABEL_HIDE_DELAY = 2000  # 标签消失延迟 ms
    ocr_requested = Signal(QPixmap)

    # ★ 发光阴影参数（模拟 CSS box-shadow）
    SHADOW_SIZE = 8                  # 画布四周发光边距（窗口 = 画布 + 2*边距）
    GLOW_LAYERS = 18                 # 发光叠层数（越多颜色越深）
    GLOW_RADIUS = 3.0                # 基础圆角（≈ CSS border-radius）
    # 聚焦/未聚焦阴影颜色由设置页配置（config.py 管理）：鼠标聚焦/激活 → 聚焦色，
    # 鼠标离开/窗口失活 → 未聚焦色

    def __init__(self, pixmap: QPixmap, pos: QPoint = None, opacity: int = 100,
                 config: AppConfig = None):
        """
        Args:
            pixmap: 贴图图像
            pos: 初始位置
            opacity: 透明度 (100=不透明, 10=最透明)
            config: 应用配置（快捷键等），缺省自建
        """
        super().__init__()
        self.config = config or AppConfig()
        self.original_pixmap = pixmap
        self._pristine_pixmap = QPixmap(pixmap)
        self.scale = 1.0
        self.min_scale = 0.1
        self.max_scale = 5.0

        # 透明度：100 = 不透明, 10 = 最透明
        self.opacity = max(10, min(100, opacity))

        self.dragging = False
        self.drag_pos = QPoint(0, 0)

        # 悬停状态：鼠标聚焦贴图 → 蓝光，否则灰光
        self._hovered = False
        # 激活状态：点击过贴图（保持激活）即使移开鼠标仍为蓝光
        self._active = False
        # 阴影开关：默认开启；取消后阴影变透明空白（边距仍保留，逻辑不变）
        self._shadow_enabled = True

        # 置顶状态：默认置顶
        self._always_on_top = True

        # 临时标签状态
        self._label_text = ""
        self._label_visible = False
        self._label_timer = QTimer(self)
        self._label_timer.setSingleShot(True)
        self._label_timer.timeout.connect(self._hide_label)

        # 窗口属性（★ 默认置顶：WindowStaysOnTopHint）
        self.setWindowFlags(
            Qt.FramelessWindowHint

            | Qt.Tool
            | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)

        self._update_size()
        self._apply_opacity()

        # ★ 阴影边距补偿：pos 视为「画布左上角」，向左上偏移边距宽度，
        #   使贴图/编辑内容与原截图区域完全重合（不向右下漂移）
        m = self.SHADOW_SIZE
        if pos is None:
            screen_geo = QApplication.primaryScreen().availableGeometry()
            pos = screen_geo.center() - QPoint(self.width() // 2, self.height() // 2)
        else:
            pos = QPoint(pos.x() - m, pos.y() - m)
        self.move(pos)

        # ── ★ 编辑管线（共用 EditHost） ──
        self._drag_start_global = QPoint()
        self._drag_origin_global = QPoint()
        self.edit_ctrl = EditController(self)
        self.edit_ctrl.edit_pixmap = self.original_pixmap
        self.edit_renderer = EditRenderer()
        self.edit_bar_mgr = EditBarManager(self)
        screen = self.screen()
        geo = screen.geometry() if screen is not None else QRect()
        self.magnifier_ctrl = MagnifierController(
            MagnifierWidget(self.config), geo)
        self.magnifier = self.magnifier_ctrl.magnifier

        # ── 放大镜「贴图内 / 全屏」 ──
        # 全屏：放大镜跟随鼠标放大整个屏幕（鼠标移出贴图窗口后靠轮询继续跟随）
        self._magnifier_outside = False
        self._screen_pixmap: QPixmap | None = None
        self._magnifier_timer = QTimer(self)
        self._magnifier_timer.setInterval(30)
        self._magnifier_timer.timeout.connect(self._poll_magnifier)

        self.context_menu = PinContextMenu(self)

    # ── 尺寸 & 透明度 ──

    def _update_size(self):
        """根据缩放比例更新窗口尺寸（=画布尺寸+四周发光阴影边距）。"""
        dpr = self.original_pixmap.devicePixelRatio()
        w = int(self.original_pixmap.width() / dpr * self.scale)
        h = int(self.original_pixmap.height() / dpr * self.scale)
        m = self.SHADOW_SIZE
        self.resize(max(1, w + 2 * m), max(1, h + 2 * m))

    def _apply_opacity(self):
        """将 opacity(10~100) 直接映射为 windowOpacity(0.1~1.0)"""
        self.setWindowOpacity(self.opacity / 100.0)

    # ── ★ 置顶切换 ──

    def _set_topmost(self, top: bool) -> bool:
        """
        Win32 SetWindowPos 强制同步 Z 序（HWND_TOPMOST / NOTOPMOST）。
        显式声明 argtypes，确保 64 位下 -1/-2 句柄值正确传递；
        返回调用是否成功；非 Windows 返回 False。
        """
        if sys.platform != "win32":
            return False
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = ctypes.c_bool
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        ok = user32.SetWindowPos(
            int(self.winId()),
            ctypes.c_void_p(-1 if top else -2),
            0, 0, 0, 0,
            SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE,
        )
        return bool(ok)

    def _toggle_always_on_top(self, checked: bool):
        """
        右键菜单“保持置顶”：特殊情况，保证在所有图层最上面。
        勾选 → Windows 置顶标志（真正最顶）；取消 → 回落到默认智能层级。

        主路径走 QWindow 层 setFlags：QPA 直接改原生样式，不销毁重建
        窗口（无闪烁），且 Qt 缓存与原生状态一致；原生 SetWindowPos 兜底
        强制同步 Z 序；两者皆不可用才回退 QWidget 层（会重建窗口）。
        """
        if checked == self._always_on_top:
            return
        self._always_on_top = checked

        done = False
        # 主路径：QWindow 层标志同步（不重建窗口、无闪烁）
        wh = self.windowHandle()
        if wh is not None:
            flags = wh.flags()
            if checked:
                flags |= Qt.WindowStaysOnTopHint
            else:
                flags &= ~Qt.WindowStaysOnTopHint
            wh.setFlags(flags)
            done = True
        # 兜底：原生强制同步 Z 序（覆盖 QPA 版本差异）
        if self._set_topmost(checked):
            done = True
        if not done:
            # 终极回退：QWidget 层（销毁重建原生窗口）
            flags = self.windowFlags()
            if checked:
                flags |= Qt.WindowStaysOnTopHint
            else:
                flags &= ~Qt.WindowStaysOnTopHint
            self.setWindowFlags(flags)
            self.show()
        self.raise_()
        self._show_label(self.tr("保持置顶: 开") if checked
                         else self.tr("保持置顶: 关"))

    def _toggle_shadow(self, checked: bool):
        """右键菜单“取消阴影”：默认开启；取消后发光变透明空白（边距保留）"""
        self._shadow_enabled = checked
        self.update()
        self._show_label(self.tr("阴影: 开") if checked else self.tr("阴影: 关"))

    def changeEvent(self, e):
        """默认智能层级：聚焦其它窗口时，贴图保持在活动窗口下一层（不置底）。"""
        if e.type() == QEvent.ActivationChange:
            # 点击其它应用（本窗失活）→ 灰光；点击贴图（激活）→ 蓝光
            QTimer.singleShot(0, self._on_activation_changed)
            if not self._always_on_top:
                QTimer.singleShot(0, self._apply_smart_top)
        super().changeEvent(e)

    def _on_activation_changed(self):
        """失活（点击其它应用）后阴影转灰；激活（点击贴图）恢复蓝光"""
        # 应用级判断：只在点击其它应用（本应用整体失活）时转灰，
        # 同应用内多张贴图互不影响
        self.edit_ctrl.text_mgr.commit_input()
        active = QApplication.activeWindow() is not None
        if active != self._active:
            self._active = active
            self.update()

    def _apply_smart_top(self):
        if not self._always_on_top:
            self.raise_()

    # ── 临时标签 ──

    def _show_label(self, text: str):
        """显示临时标签并重置 2 秒倒计时"""
        self._label_text = text
        self._label_visible = True
        self._label_timer.start(self.LABEL_HIDE_DELAY)
        self.update()

    def _hide_label(self):
        """隐藏临时标签"""
        self._label_visible = False
        self._label_text = ""
        self.update()

    # ── 绘制（发光阴影 + 底图 + 标注层叠画） ──

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        # ★ 发光阴影（无实线边框）：悬停或激活 → 蓝光；否则灰光
        if self._shadow_enabled:
            self._draw_glow(
                painter, self.canvas_rect_in_view(), self._hovered or self._active
            )

        # 底图 + 标注（render_setup 内部处理内缩 / 缩放 / 裁剪）
        self.edit_renderer.render(
            painter, self.edit_ctrl, self, draw_border=False
        )

        # 右上角临时标签
        if self._label_visible and self._label_text:
            self._draw_label(painter)

        painter.end()

    # ★ 发光阴影（提取自旧版 PinWindow，模拟 CSS box-shadow）
    def _draw_glow(self, painter: QPainter, canvas_rect: QRect, blue: bool):
        """
        - 高斯式 alpha 衰减：(1-t)²，无硬台阶
        - 圆角随扩散距离递增
        - 无实线边框，纯发光
        """
        base = (self.config.pin_glow_focus_color if blue
                else self.config.pin_glow_unfocus_color)
        spread = self.SHADOW_SIZE
        layers = self.GLOW_LAYERS
        painter.setBrush(Qt.NoBrush)

        for i in range(layers):
            # t: 0(紧贴画布) → 1(最外圈)
            t = (i + 1) / layers
            offset = spread * t

            alpha = int(120 * (1.0 - t) ** 2)
            if alpha <= 1:
                continue

            c = QColor(base.red(), base.green(), base.blue(), alpha)
            painter.setPen(QPen(c, 1.0))

            # 圆角随距离微增，保持外圈圆润
            r = self.GLOW_RADIUS + offset * 0.5
            rect_f = QRectF(canvas_rect).adjusted(-offset, -offset, offset, offset)

            path = QPainterPath()
            path.addRoundedRect(rect_f, r, r)
            painter.drawPath(path)

    def _draw_label(self, painter: QPainter):
        """在画布右上角绘制临时信息标签"""
        label = self._label_text
        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        fm = painter.fontMetrics()

        tw = fm.horizontalAdvance(label) + 14
        th = fm.height() + 8

        canvas = self.canvas_rect_in_view()
        x = max(canvas.left() + 2, canvas.right() - tw - 2)
        y = canvas.top() + 4
        label_rect = QRect(x, y, tw, th)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 180))
        painter.drawRoundedRect(label_rect, 4, 4)

        painter.setPen(Qt.white)
        painter.drawText(label_rect, Qt.AlignCenter, label)

    # ── 拖动 / 事件路由（编辑态与非编辑态） ──

    def mousePressEvent(self, event):
        if self.edit_ctrl.editing:
            if event.button() == Qt.LeftButton:
                self._route_edit_press(event.position().toPoint())
            return

        if event.button() == Qt.LeftButton:
            self.raise_()
            self.activateWindow()

            self.dragging = True
            self.drag_pos = event.globalPosition().toPoint() - self.pos()
            event.accept()

    def _route_edit_press(self, pos: QPoint):
        """编辑态左键：工具绘制或（NONE 工具）拖动窗口"""
        ctrl = self.edit_ctrl
        ctrl.text_mgr.commit_input()
        canvas_pos = self.view_to_canvas(pos)
        if (ctrl.current_tool == DrawTool.NONE
                and not ctrl.edit_magnifier_on
                and ctrl.selection_rect.contains(canvas_pos)):
            ctrl.begin_window_move(canvas_pos)
        else:
            ctrl.on_mouse_press(canvas_pos)

    def mouseMoveEvent(self, event):
        if self.edit_ctrl.editing:
            ctrl = self.edit_ctrl
            canvas_pos = self.view_to_canvas(event.position().toPoint())
            if ctrl.moving_window:
                ctrl.update_window_move(canvas_pos)
                return
            ctrl.on_mouse_move(canvas_pos)
            return

        if self.dragging and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.edit_ctrl.editing:
            ctrl = self.edit_ctrl
            if ctrl.moving_window and event.button() == Qt.LeftButton:
                ctrl.end_window_move()
                self._restore_edit_cursor()
                return
            if event.button() == Qt.LeftButton:
                ctrl.on_mouse_release(
                    self.view_to_canvas(event.position().toPoint())
                )
            return

        self.dragging = False

    def mouseDoubleClickEvent(self, event):
        """编辑态双击＝文字标注编辑；非编辑态双击关闭"""
        if event.button() != Qt.LeftButton:
            return
        if self.edit_ctrl.editing:
            self.edit_ctrl.on_double_click(
                self.view_to_canvas(event.position().toPoint())
            )
            return
        self.close()

    # ── 滚轮：缩放 / 透明度（作用于两层，快捷键由 core/hotkey.py 统一管理） ──

    def _wheel_delta(self, event) -> int:
        """滚轮方向：angleDelta 优先，回退 pixelDelta；0 = 水平滚动"""
        delta = event.angleDelta().y()
        if delta == 0:
            pixel_delta = event.pixelDelta()
            if not pixel_delta.isNull():
                delta = pixel_delta.y()
        return delta

    def _adjust_opacity(self, delta: int):
        """滚轮调节透明度（步长 5）"""
        step = 5 if delta > 0 else -5
        self.opacity = max(10, min(100, self.opacity + step))
        self._apply_opacity()
        if self.config.get_bool("pin/show_opacity"):
            self._show_label(self.tr("透明度: {0}%").format(self.opacity))

    def _adjust_scale(self, event, delta: int):
        """滚轮缩放（鼠标锚点，标注层同步缩放，100% 吸附）"""
        step = 0.05 if delta > 0 else -0.05
        new_scale = round(self.scale + step, 2)
        # 跨越 100%（或浮点误差贴近 100%）时吸附到 100%，保证滚轮缩放总能精确回到 100%
        if ((new_scale < 1.0 and self.scale > 1.0)
                or (new_scale > 1.0 and self.scale < 1.0)
                or abs(new_scale - 1.0) < 0.005):
            new_scale = 1.0
        new_scale = max(self.min_scale, min(self.max_scale, new_scale))

        if abs(new_scale - self.scale) > 0.001:
            self.edit_ctrl.text_mgr.commit_input()
            mouse_pos = event.position().toPoint()
            old_size = self.size()
            self.scale = new_scale
            self._update_size()
            self.edit_ctrl.text_mgr.sync_all_widgets()
            new_size = self.size()

            ratio_x = mouse_pos.x() / max(1, old_size.width())
            ratio_y = mouse_pos.y() / max(1, old_size.height())
            dx = int((new_size.width() - old_size.width()) * ratio_x)
            dy = int((new_size.height() - old_size.height()) * ratio_y)
            self.move(self.pos().x() - dx, self.pos().y() - dy)

            self.edit_bar_mgr.reposition()
            if self.edit_ctrl.edit_magnifier_on:
                self.magnifier_ctrl.set_edit_region(
                    self.edit_ctrl.edit_pixmap,
                    self.canvas_top_left_global(),
                    self.scale,
                )
            if self.config.get_bool("pin/show_scale"):
                self._show_label(f"{round(self.scale * 100)}%")

    def wheelEvent(self, event):
        ctrl = self.edit_ctrl
        cfg = self.config
        delta = self._wheel_delta(event)
        if delta == 0:
            event.accept()
            return

        if ctrl.editing:
            # 编辑态：滚轮快捷键（修饰键+滚轮）→ 透明度；普通滚轮 → 调节当前工具粗细
            if spec_wheel_matches(
                cfg.get("pin/wheel_opacity"),
                QApplication.keyboardModifiers(), need_modifier=True,
            ):
                self._adjust_opacity(delta)
            else:
                new = ctrl.adjust_tool_width(1 if delta > 0 else -1)
                if new is not None:
                    if ctrl.current_tool == DrawTool.MARKER:
                        self._show_label(self.tr("标记大小: {0}").format(new))
                    else:
                        self._show_label(self.tr("粗细: {0}").format(new))
            event.accept()
            return

        # 非编辑态：透明度（需修饰键）优先，否则缩放（空规范 = 滚轮直接生效）
        modifiers = QApplication.keyboardModifiers()
        if spec_wheel_matches(
            cfg.get("pin/wheel_opacity"), modifiers, need_modifier=True,
        ):
            self._adjust_opacity(delta)
        elif spec_wheel_matches(cfg.get("pin/wheel_scale"), modifiers):
            self._adjust_scale(event, delta)
        event.accept()

    # ── 键盘（统一快捷键注册表：按键 + 状态条件匹配） ──

    def keyPressEvent(self, event):
        sc = ShortcutRegistry.match_window(type(self), event, self)
        if sc is not None:
            sc.handler(self)
            return
        super().keyPressEvent(event)

    # ── 事件过滤（文字编辑器 / 放大镜） ──

    def enterEvent(self, event):
        """鼠标聚焦贴图 → 蓝光阴影"""
        if not self._hovered:
            self._hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """鼠标移开贴图：仅移开（未点击其它）保持蓝光；灰光由失活触发"""
        if self._hovered:
            self._hovered = False
            self.update()
        self.edit_ctrl.clear_marker_preview()
        super().leaveEvent(event)

    def eventFilter(self, obj, event):
        tm = self.edit_ctrl.text_mgr
        if obj is tm.active_editor:
            return tm.handle_key_event(event)
        if event.type() == QEvent.Enter:
            self.magnifier.hide()
        return super().eventFilter(obj, event)

    # ── ★ 编辑模式 进入 / 退出 ──

    def _enter_edit(self):
        """贴图原地进入编辑模式（不隐藏窗口、不新建 overlay）"""
        ctrl = self.edit_ctrl
        ctrl.text_mgr.commit_input()
        if ctrl.edit_pixmap is not self.original_pixmap:
            ctrl.edit_pixmap = self.original_pixmap
        ctrl.enter_edit_mode()
        self.edit_bar_mgr.show_editbar()
        # 右键菜单进入等场景下窗口可能已失活，先激活再聚焦，
        # 保证窗口内快捷键（放大镜开关 / H·R 取色）立即可用
        self.activateWindow()
        self.setFocus()
        self.update()

    def _exit_edit(self):
        """退出编辑模式：保留标注层，贴图常态显示"""
        ctrl = self.edit_ctrl
        ctrl.text_mgr.commit_input()
        ctrl.editing = False
        ctrl.current_tool = DrawTool.NONE
        ctrl.edit_magnifier_on = False
        self.edit_bar_mgr.hide_editbar()
        self.magnifier_ctrl.restore_to_screen()
        self.magnifier.hide()
        self._sync_magnifier_timer()
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def _toggle_edit(self, checked: bool):
        """右键菜单“编辑标注”开关：勾选进入编辑，取消退出编辑"""
        if checked == self.edit_ctrl.editing:
            return
        if checked:
            self._enter_edit()
        else:
            self._exit_edit()

    def _restore_edit_cursor(self):
        ctrl = self.edit_ctrl
        ctrl._apply_cursor()
        if ctrl.edit_magnifier_on:
            self.update_edit_magnifier(self.map_from_global(QCursor.pos()))

    # ── ★ 旋转 / 翻转（底图与标注层同步变换） ──

    def _rotate_pixmap(self, angle: int):
        """
        旋转底图（±90°），标注同步矢量变换，保持窗口中心不变。
        angle: 90 = 向右（顺时针），-90 = 向左（逆时针）
        """
        old = self.canvas_size()
        transform = QTransform().rotate(angle)
        dpr = self.original_pixmap.devicePixelRatio()
        img = self.original_pixmap.toImage().transformed(
            transform, Qt.SmoothTransformation
        )
        out = QPixmap.fromImage(img)
        out.setDevicePixelRatio(dpr)
        self.original_pixmap = out
        self.edit_ctrl.transform_shapes(
            ROT_CW if angle > 0 else ROT_CCW,
            old.width(), old.height(),
        )
        self.edit_ctrl.edit_pixmap = self.original_pixmap
        center = self.geometry().center()
        self._update_size()
        self.move(center - QPoint(self.width() // 2, self.height() // 2))
        self.edit_ctrl.text_mgr.sync_all_widgets()
        self._show_label(self.tr("旋转 {0}{1}°").format(
            "+" if angle > 0 else "", angle))

    def _flip_pixmap(self, horizontal: bool):
        """
        翻转底图，同步矢量变换标注层。
        horizontal=True  → 水平翻转（左右镜像）
        horizontal=False → 垂直翻转（上下镜像）
        """
        self.edit_ctrl.text_mgr.commit_input()
        old = self.canvas_size()
        dpr = self.original_pixmap.devicePixelRatio()
        img = self.original_pixmap.toImage().mirrored(horizontal, not horizontal)
        out = QPixmap.fromImage(img)
        out.setDevicePixelRatio(dpr)
        self.original_pixmap = out
        self.edit_ctrl.transform_shapes(
            FLIP_H if horizontal else FLIP_V,
            old.width(), old.height(),
        )
        self.edit_ctrl.edit_pixmap = self.original_pixmap
        self._update_size()
        self.edit_ctrl.text_mgr.sync_all_widgets()
        self._show_label(self.tr("水平翻转") if horizontal
                         else self.tr("垂直翻转"))

    def _base_pixel_size(self) -> QSize:
        """底图物理像素尺寸（与保存到文件一致）。"""
        pm = self.original_pixmap
        return QSize(max(1, int(pm.width())), max(1, int(pm.height())))

    # ── 右键菜单 ──
    def contextMenuEvent(self, event):
        self.context_menu.show(event.globalPos())

    # ── 菜单操作 ──
    def _set_scale(self, scale: float):
        """设置缩放比例（保持中心不变，标注层随显示同步缩放）"""
        self.edit_ctrl.text_mgr.commit_input()
        center = self.geometry().center()
        self.scale = round(max(self.min_scale, min(self.max_scale, scale)), 2)
        self._update_size()
        self.edit_ctrl.text_mgr.sync_all_widgets()
        self.move(center - QPoint(self.width() // 2, self.height() // 2))
        self.edit_bar_mgr.reposition()
        if self.config.get_bool("pin/show_scale"):
            self._show_label(f"{round(self.scale * 100)}%")

    def _set_opacity(self, val: int):
        """设置透明度 (10~100)"""
        self.opacity = max(10, min(100, val))
        self._apply_opacity()
        if self.config.get_bool("pin/show_opacity"):
            self._show_label(self.tr("透明度: {0}%").format(self.opacity))

    # ── 复制 & 保存（合并「画布 + 贴图」） ──

    def _merged_pixmap(self) -> QPixmap:
        """当前视图（缩放后，所见即所得）：底图 + 标注 合成"""
        return EditRenderer.merge(self.edit_ctrl, self)

    def _on_copy(self):
        from pixocr.utils.utils import copy_pixmap_to_clipboard
        pm = self._pristine_pixmap
        if not pm.isNull():
            copy_pixmap_to_clipboard(pm)

    def _on_copy_scaled(self):
        from pixocr.utils.utils import copy_pixmap_to_clipboard
        pm = self._merged_pixmap()
        if not pm.isNull():
            copy_pixmap_to_clipboard(pm)
            self.edit_bar_mgr.flash_button(self.edit_bar_mgr.btn_copy)

    def _on_save(self):
        from pixocr.utils.utils import save_pixmap_to_file, render_filename, format_ext

        config = AppConfig()
        pm = self._pristine_pixmap
        default_name = f"{render_filename(config.filename_format, pm)}.{format_ext(config.save_format)}"
        filepath, _ = QFileDialog.getSaveFileName(
            self, self.tr("保存贴图"),
            f"{config.save_path}/{default_name}",
            "PNG (*.png);;JPEG (*.jpg);;BMP (*.bmp)"
        )
        if filepath:
            fmt = filepath.split(".")[-1].upper()
            if not pm.isNull():
                save_pixmap_to_file(pm, filepath, fmt)

    def _on_save_scaled(self):
        from pixocr.utils.utils import save_pixmap_to_file, render_filename, format_ext

        config = AppConfig()
        pm = self._merged_pixmap()
        default_name = f"{render_filename(config.filename_format, pm)}.{format_ext(config.save_format)}"
        filepath, _ = QFileDialog.getSaveFileName(
            self, self.tr("保存贴图"),
            f"{config.save_path}/{default_name}",
            "PNG (*.png);;JPEG (*.jpg);;BMP (*.bmp)"
        )
        if filepath:
            fmt = filepath.split(".")[-1].upper()
            if not pm.isNull():
                save_pixmap_to_file(pm, filepath, fmt)
                self.edit_bar_mgr.flash_button(self.edit_bar_mgr.btn_save)

    # ══════════════════════════════════════════
    # EditHost 实现（与 ScreenshotOverlay 共用编辑管线）
    # ══════════════════════════════════════════

    def host_widget(self):
        return self

    def install_event_filter(self, target):
        target.installEventFilter(self)

    def set_cursor(self, shape):
        self.setCursor(shape)

    def edit_zoom(self) -> float:
        return self.scale

    def canvas_size(self) -> QSize:
        pm = self.edit_ctrl.edit_pixmap
        if pm is None or pm.isNull():
            return QSize(0, 0)
        dpr = pm.devicePixelRatio()
        return QSize(int(pm.width() / dpr), int(pm.height() / dpr))

    def canvas_rect_in_view(self) -> QRect:
        s = self.canvas_size()
        m = self.SHADOW_SIZE
        return QRect(
            m, m,
            max(0, round(s.width() * self.scale)),
            max(0, round(s.height() * self.scale)),
        )

    def canvas_origin_in_view(self) -> QPoint:
        """画布内容原点 = 阴影边距（文字框等常驻子控件的钳制基准）。"""
        return QPoint(self.SHADOW_SIZE, self.SHADOW_SIZE)

    def edit_bar_anchor_rect(self) -> QRect:
        return self.canvas_rect_in_view()

    def canvas_to_view(self, p: QPoint) -> QPoint:
        m = self.SHADOW_SIZE
        return QPoint(
            m + round(p.x() * self.scale),
            m + round(p.y() * self.scale),
        )

    def view_to_canvas(self, p: QPoint) -> QPoint:
        s = self.scale
        m = self.SHADOW_SIZE
        c = self.canvas_size()
        x = int(round((p.x() - m) / s)) if s else 0
        y = int(round((p.y() - m) / s)) if s else 0
        # 四边对称钳制到画布内（左上/右下一致，避免绘制出界）
        x = max(0, min(c.width() - 1, x))
        y = max(0, min(c.height() - 1, y))
        return QPoint(x, y)

    def render_setup(self, painter: QPainter):
        """画布（SHADOW_SIZE,SHADOW_SIZE）起点 · 缩放 · 裁剪到画布区域（避让发光边距）"""
        m = self.SHADOW_SIZE
        painter.translate(m, m)
        painter.scale(self.scale, self.scale)
        s = self.canvas_size()
        if s.width() > 0 and s.height() > 0:
            painter.setClipRect(QRectF(0, 0, s.width(), s.height()))

    def canvas_top_left_global(self) -> QPoint:
        return self.mapToGlobal(QPoint(self.SHADOW_SIZE, self.SHADOW_SIZE))

    def map_to_global(self, p: QPoint) -> QPoint:
        return self.mapToGlobal(p)

    def map_from_global(self, gp: QPoint) -> QPoint:
        return self.mapFromGlobal(gp)

    def screen_geometry(self) -> QRect:
        screen = self.screen()
        if screen is not None:
            return screen.geometry()
        primary = QApplication.primaryScreen()
        return primary.geometry() if primary is not None else QRect()

    def placement_bounds(self) -> QRect:
        """子栏定位边界：单窗口宿主与 screen_geometry 同系，行为不变。"""
        return self.screen_geometry()

    def is_over_toolbar(self, global_pos: QPoint) -> bool:
        return self.edit_bar_mgr.is_over_any(global_pos)

    def set_edit_tool(self, tool: DrawTool):
        self.edit_ctrl.set_tool(tool)

    def toggle_edit_magnifier(self, checked: bool):
        self.edit_ctrl.toggle_magnifier(checked)
        if checked and self._magnifier_outside:
            # 全屏模式：开启时刷新屏幕截图，保证取色为最新画面
            self._screen_pixmap = ScreenCapture.grab_screen(self.screen())
        self._sync_magnifier_timer()

    @property
    def magnifier_outside(self) -> bool:
        return self._magnifier_outside

    def set_magnifier_outside(self, checked: bool):
        """切换放大镜「全屏」模式：勾选=跟随鼠标放大整个屏幕。"""
        self._magnifier_outside = checked
        if checked:
            self._screen_pixmap = ScreenCapture.grab_screen(self.screen())
            self.magnifier_ctrl.restore_to_screen()
        else:
            self.magnifier_ctrl.set_edit_region(
                self.edit_ctrl.edit_pixmap, self.canvas_top_left_global(), self.scale
            )
        if self.edit_ctrl.editing and self.edit_ctrl.edit_magnifier_on:
            self.update_edit_magnifier(self.map_from_global(QCursor.pos()))
        self._sync_magnifier_timer()

    def _poll_magnifier(self):
        """全屏模式轮询：鼠标在贴图窗口外时持续跟随放大镜。"""
        ctrl = self.edit_ctrl
        if not (ctrl.editing and ctrl.edit_magnifier_on and self._magnifier_outside):
            self._sync_magnifier_timer()
            return
        self.update_edit_magnifier(self.map_from_global(QCursor.pos()))

    def _sync_magnifier_timer(self):
        """根据 编辑中+放大镜开+全屏 状态启停轮询定时器。"""
        ctrl = self.edit_ctrl
        active = bool(
            ctrl.editing and ctrl.edit_magnifier_on and self._magnifier_outside
        )
        if active and not self._magnifier_timer.isActive():
            self._magnifier_timer.start()
        elif not active and self._magnifier_timer.isActive():
            self._magnifier_timer.stop()

    def magnifier_set_edit(self, pixmap):
        self.magnifier_ctrl.set_edit_region(
            pixmap, self.canvas_top_left_global(), self.scale
        )

    def update_edit_magnifier(self, view_pos: QPoint):
        gp = self.map_to_global(view_pos)
        if self.is_over_toolbar(gp):
            self.magnifier.hide()
        elif self._magnifier_outside:
            # 全屏：放大整个屏幕（含贴图），鼠标可移出贴图窗口
            if self._screen_pixmap is None or self._screen_pixmap.isNull():
                self._screen_pixmap = ScreenCapture.grab_screen(self.screen())
            self.magnifier_ctrl.restore_to_screen()
            self.magnifier_ctrl.update_screen_position(gp, self._screen_pixmap)
        else:
            self.magnifier_ctrl.update_edit_position(
                gp, self.edit_ctrl.edit_pixmap, self.canvas_top_left_global(),
                self.scale,
            )

    def magnifier_disable(self):
        self.magnifier_ctrl.restore_to_screen()
        self.magnifier.hide()

    def magnifier_hide(self):
        self.magnifier.hide()

    def window_pos(self) -> QPoint:
        return self.pos()

    def begin_window_drag(self, canvas_pos: QPoint):
        self._drag_start_global = self.map_to_global(self.canvas_to_view(canvas_pos))
        self._drag_origin_global = self.pos()

    def drag_window_to(self, canvas_pos: QPoint):
        gp = self.map_to_global(self.canvas_to_view(canvas_pos))
        self.move(self._drag_origin_global + (gp - self._drag_start_global))
        self.reposition_bars()

    def end_window_drag(self):
        pass

    def reposition_bars(self):
        self.edit_bar_mgr.reposition()

    # ── 编辑栏操作按钮 ——
    def on_bar_confirm(self):
        self._exit_edit()

    def _copy_color(self, hex_format: bool):
        """复制放大镜当前对准像素的颜色（HEX / RGB），与截图窗口同款反馈。"""
        text = self.magnifier.color_string(hex_format)
        if text:
            QApplication.clipboard().setText(text)
            self.magnifier.show_copied_feedback(text)

    def on_bar_copy(self):
        self._on_copy_scaled()

    def on_bar_save(self):
        self._on_save_scaled()

    def on_bar_exit(self):
        self._exit_edit()

    def on_bar_ocr(self):
        """编辑栏「OCR」：用贴图原图弹出 OCR 界面。"""
        if not self.original_pixmap.isNull():
            self.ocr_requested.emit(self.original_pixmap)

    # ── 生命周期 ──

    def closeEvent(self, event):
        self._magnifier_timer.stop()
        self.edit_bar_mgr.hide_editbar()
        self.magnifier_ctrl.restore_to_screen()
        self.magnifier.close()
        # 会话结束即释放大缓冲：编辑画布/标注/放大镜底图/屏幕截图/贴图本体
        # （不必等 Python 包装器与 C++ 对象销毁时序）
        self.magnifier._pixmap = None
        self.edit_ctrl.reset_edit_state()
        self._screen_pixmap = None
        self.original_pixmap = QPixmap()
        self._pristine_pixmap = QPixmap()
        super().closeEvent(event)


# ─────────────────────────────────────────────
# 快捷键注册（贴图窗口：键 + 状态条件，设置页可配置）
# 编辑态快捷键与截图窗口共用同一组配置键；非编辑态 Esc 关闭贴图
# ─────────────────────────────────────────────
_PIN_TOOL_KEYS = {
    "edit/tool_shape": DrawTool.SHAPE,
    "edit/tool_arrow": DrawTool.ARROW,
    "edit/tool_pen": DrawTool.PEN,
    "edit/tool_text": DrawTool.TEXT,
    "edit/tool_marker": DrawTool.MARKER,
    "edit/tool_mosaic": DrawTool.MOSAIC,
    "edit/tool_eraser": DrawTool.ERASER,
}


def _register_pin_shortcuts():
    reg = ShortcutRegistry.register
    host = PinWindow
    editing = lambda h: h.edit_ctrl.editing
    reg(host, Shortcut("shortcut/cancel", condition=editing,
                       handler=lambda h: h._exit_edit()))
    reg(host, Shortcut("shortcut/close_pin",
                       handler=lambda h: h.close()))
    reg(host, Shortcut("shortcut/confirm", condition=editing,
                       handler=lambda h: h._exit_edit()))
    reg(host, Shortcut("shortcut/undo", condition=editing,
                       handler=lambda h: h.edit_ctrl.undo()))
    reg(host, Shortcut("shortcut/redo", condition=editing,
                       handler=lambda h: h.edit_ctrl.redo()))
    reg(host, Shortcut("shortcut/copy",
                       handler=lambda h: h._on_copy_scaled()))
    reg(host, Shortcut("shortcut/save",
                       handler=lambda h: h._on_save_scaled()))
    # 取色复制（与截图窗口共用配置键）：编辑态 + 放大镜开启时可用
    mag_on = lambda h: h.edit_ctrl.editing and h.edit_ctrl.edit_magnifier_on
    reg(host, Shortcut("shortcut/color_hex", condition=mag_on,
                       handler=lambda h: h._copy_color(True)))
    reg(host, Shortcut("shortcut/color_rgb", condition=mag_on,
                       handler=lambda h: h._copy_color(False)))
    # 贴图常用操作：编辑标注（编辑中=完成编辑）、保持置顶、窗口阴影
    reg(host, Shortcut("pin/edit",
                       handler=lambda h: h._exit_edit() if h.edit_ctrl.editing
                       else h._enter_edit()))
    reg(host, Shortcut("pin/toggle_top",
                       handler=lambda h: h._toggle_always_on_top(
                           not h._always_on_top)))
    reg(host, Shortcut("pin/toggle_shadow",
                       handler=lambda h: h._toggle_shadow(
                           not h._shadow_enabled)))
    # 编辑栏：7 个绘制工具 + 放大镜（状态 = 编辑态）
    for cfg_key, tool in _PIN_TOOL_KEYS.items():
        reg(host, Shortcut(cfg_key, condition=editing,
                           handler=lambda h, t=tool: h.edit_bar_mgr.activate_tool(t)))
    reg(host, Shortcut("edit/magnifier", condition=editing,
                       handler=lambda h: h.edit_bar_mgr.activate_magnifier()))


_register_pin_shortcuts()