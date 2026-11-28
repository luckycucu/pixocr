"""
全局快捷键管理模块
按 Windows 虚拟键码(vk) 匹配：vk 是物理键位标识，与输入法/键盘布局/Shift 上下档无关

全局快捷键（HotkeyManager）双后端，由「高级热键」开关选择（默认开启）：
- 高级模式：Win32 RegisterHotKey 系统热键。系统级按键处理先于目标窗口，
  因此快捷键被其它软件的窗口内快捷键占用（如 VS Code 的 F1）时仍能生效。
  注册失败（已被系统级热键占用）或不宜注册（无修饰键的普通字符键）的项，
  自动回退到低级键盘钩子监听，并通过 registration_changed 上报，不再静默失效。
- 基础模式：pynput 低级键盘钩子（WH_KEYBOARD_LL）只观察按键，不拦截，
  与其它软件共享同一按键（双方都会响应）。

统一快捷键注册表（ShortcutRegistry）：
- 全局快捷键：区域截图 / 全屏截图 / OCR（可挂起）。
- 窗口内快捷键：ScreenshotOverlay / PinWindow 的 keyPressEvent 快捷键，
  注册时附带状态条件 condition(host)，匹配时「按键 + 状态」同时检查。
"""
import ctypes
import logging
import sys
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import (
    QObject, QCoreApplication, QAbstractNativeEventFilter, Signal, Qt, QEvent,
    QTimer, QT_TRANSLATE_NOOP,
)
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QWidget, QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox,
)
from pynput import keyboard


logger = logging.getLogger("PixOCR.Hotkey")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[PixOCR][Hotkey] %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)


# 左右修饰键 vk → 通用 vk（录制端 Qt 修饰键映射存的是通用值）
_MODIFIER_VK_MAP = {
    160: 16, 161: 16,   # VK_LSHIFT/VK_RSHIFT -> VK_SHIFT
    162: 17, 163: 17,   # VK_LCONTROL/VK_RCONTROL -> VK_CONTROL
    164: 18, 165: 18,   # VK_LMENU/VK_RMENU -> VK_MENU
    92: 91,             # VK_RWIN -> VK_LWIN
}

# 修饰键 vk → Qt 修饰位
_MODIFIER_MODS = (
    (17, Qt.ControlModifier),   # VK_CONTROL
    (16, Qt.ShiftModifier),     # VK_SHIFT
    (18, Qt.AltModifier),       # VK_MENU
    (91, Qt.MetaModifier),      # VK_LWIN
)

# nativeVirtualKey() 为 0 时的兜底：Qt Key 码 → Windows VK
# 注：Qt Key_A..Z / Key_0..9 与 VK 码同值（65-90 / 48-57），无需映射
_VK_FALLBACK = {
    Qt.Key_F1 + i: 112 + i for i in range(24)
} | {
    Qt.Key_Escape: 27,   # VK_ESCAPE
    Qt.Key_Return: 13,   # VK_RETURN
    Qt.Key_Enter: 13,    # VK_RETURN
    Qt.Key_Space: 32,    # VK_SPACE
    Qt.Key_Tab: 9,       # VK_TAB
    Qt.Key_Backspace: 8, # VK_BACK
    Qt.Key_Delete: 46,   # VK_DELETE
    Qt.Key_Insert: 45,   # VK_INSERT
    Qt.Key_Home: 36,     # VK_HOME
    Qt.Key_End: 35,      # VK_END
    Qt.Key_PageUp: 33,   # VK_PRIOR
    Qt.Key_PageDown: 34, # VK_NEXT
    Qt.Key_Left: 37,     # VK_LEFT
    Qt.Key_Up: 38,       # VK_UP
    Qt.Key_Right: 39,    # VK_RIGHT
    Qt.Key_Down: 40,     # VK_DOWN
}

# 窗口内可配置快捷键定义表：(config_key, 显示名称, 默认规范, 类别)
# 类别值：capture=截图 / edit=编辑 / pin=贴图 / other=其他（设置页按此分组），注册端只取 config_key
# 7 个绘制工具默认用数字键 1-7，与编辑栏按钮顺序对应
# 显示名称用 QT_TRANSLATE_NOOP 包裹（上下文 HotkeyPage），由设置页在展示时翻译
WINDOW_SHORTCUT_DEFS = (
    ("shortcut/confirm", QT_TRANSLATE_NOOP("HotkeyPage", "确认截图"), {"display": "Enter", "vk": [13]}, "capture"),   # VK_RETURN
    ("shortcut/cancel", QT_TRANSLATE_NOOP("HotkeyPage", "取消 / 退出"), {"display": "Esc", "vk": [27]}, "capture"),  # VK_ESCAPE
    ("shortcut/close_pin", QT_TRANSLATE_NOOP("HotkeyPage", "关闭贴图"), {"display": "Esc", "vk": [27]}, "pin"),     # VK_ESCAPE
    ("shortcut/undo", QT_TRANSLATE_NOOP("HotkeyPage", "撤销"), {"display": "Ctrl+Z", "vk": [17, 90]}, "edit"),      # VK_Z=0x5A
    ("shortcut/redo", QT_TRANSLATE_NOOP("HotkeyPage", "重做"), {"display": "Ctrl+Y", "vk": [17, 89]}, "edit"),      # VK_Y=0x59
    ("shortcut/copy", QT_TRANSLATE_NOOP("HotkeyPage", "复制"), {"display": "Ctrl+C", "vk": [17, 67]}, "other"),      # VK_C=0x43
    ("shortcut/save", QT_TRANSLATE_NOOP("HotkeyPage", "保存"), {"display": "Ctrl+S", "vk": [17, 83]}, "other"),      # VK_S=0x53
    ("shortcut/color_hex", QT_TRANSLATE_NOOP("HotkeyPage", "复制颜色 (HEX)"), {"display": "H", "vk": [72]}, "other"),  # VK_H=0x48
    ("shortcut/color_rgb", QT_TRANSLATE_NOOP("HotkeyPage", "复制颜色 (RGB)"), {"display": "R", "vk": [82]}, "other"),  # VK_R=0x52
    ("edit/tool_shape", QT_TRANSLATE_NOOP("HotkeyPage", "形状"), {"display": "1", "vk": [49]}, "edit"),             # VK_1
    ("edit/tool_arrow", QT_TRANSLATE_NOOP("HotkeyPage", "箭头"), {"display": "2", "vk": [50]}, "edit"),             # VK_2
    ("edit/tool_pen", QT_TRANSLATE_NOOP("HotkeyPage", "画笔"), {"display": "3", "vk": [51]}, "edit"),               # VK_3
    ("edit/tool_text", QT_TRANSLATE_NOOP("HotkeyPage", "文字"), {"display": "4", "vk": [52]}, "edit"),              # VK_4
    ("edit/tool_marker", QT_TRANSLATE_NOOP("HotkeyPage", "标记"), {"display": "5", "vk": [53]}, "edit"),            # VK_5
    ("edit/tool_mosaic", QT_TRANSLATE_NOOP("HotkeyPage", "马赛克"), {"display": "6", "vk": [54]}, "edit"),          # VK_6
    ("edit/tool_eraser", QT_TRANSLATE_NOOP("HotkeyPage", "橡皮擦"), {"display": "7", "vk": [55]}, "edit"),          # VK_7
    ("edit/magnifier", QT_TRANSLATE_NOOP("HotkeyPage", "放大镜"), {"display": "", "vk": []}, "edit"),               # 默认不设置
    # 贴图常用操作（类别 pin）
    ("pin/edit", QT_TRANSLATE_NOOP("HotkeyPage", "编辑标注"), {"display": "Ctrl+E", "vk": [17, 69]}, "pin"),        # VK_E=0x45
    ("pin/toggle_top", QT_TRANSLATE_NOOP("HotkeyPage", "保持置顶"), {"display": "Ctrl+T", "vk": [17, 84]}, "pin"),  # VK_T=0x54
    ("pin/toggle_shadow", QT_TRANSLATE_NOOP("HotkeyPage", "窗口阴影"), {"display": "Ctrl+Shift+S", "vk": [17, 16, 83]}, "pin"),  # VK_S=0x53
    # 滚轮快捷键（类别 pin）：vk 仅存修饰键；空 = 无需修饰键（滚轮即生效）
    ("pin/wheel_opacity", QT_TRANSLATE_NOOP("HotkeyPage", "透明度 (滚轮)"), {"display": "Alt", "vk": [18]}, "pin"),  # VK_MENU
    ("pin/wheel_scale", QT_TRANSLATE_NOOP("HotkeyPage", "缩放 (滚轮)"), {"display": "", "vk": []}, "pin"),
)


def spec_wheel_matches(spec, modifiers, need_modifier=False) -> bool:
    """滚轮快捷键匹配：spec.vk = 所需修饰键集合（无主键），按下修饰键 ⊇ 要求即命中。

    - need_modifier=True：vk 为空 → 不命中（透明度清空 = 禁用）
    - need_modifier=False：vk 为空 → 命中（缩放：空快捷键 = 滚轮直接生效）
    - 「禁用快捷键」开启时一律不命中
    """
    if ShortcutRegistry.is_disabled():
        return False
    if not isinstance(spec, dict):
        return False
    vks = [int(v) for v in (spec.get("vk") or [])]
    if need_modifier and not vks:
        return False
    held = {vk for vk, mod in _MODIFIER_MODS if modifiers & mod}
    return set(vks) <= held


def qt_key_to_vk(key) -> int:
    """Qt Key 码 → Windows VK（无法映射返回 0）"""
    if key in _VK_FALLBACK:
        return _VK_FALLBACK[key]
    if Qt.Key_A <= key <= Qt.Key_Z:
        return key
    if Qt.Key_0 <= key <= Qt.Key_9:
        return key
    if Qt.Key_F1 <= key <= Qt.Key_F24:
        return 112 + (key - Qt.Key_F1)
    return 0


def spec_matches_event(spec, event: QKeyEvent) -> bool:
    """Qt 按键事件是否命中快捷键规范 {"display": str, "vk": [int, ...]}

    - 修饰键：规范中要求修饰键全部按下（允许多按其它修饰键，与旧行为一致）
    - 主键：nativeVirtualKey 优先，为 0 时回退 Qt Key→VK，字母键再兜底文本
    """
    if not isinstance(spec, dict):
        return False
    vk_list = spec.get("vk")
    if not isinstance(vk_list, list) or not vk_list:
        return False
    vks = [int(v) for v in vk_list]
    main_vk = vks[-1]
    mods = set(vks[:-1])

    # 修饰键检查：规范中要求的修饰键必须全部按下，允许额外按下其它修饰键（与旧行为一致）
    for vk, mod in _MODIFIER_MODS:
        if vk in mods and not (event.modifiers() & mod):
            return False
    # 纯修饰键规范（录制时已过滤，防御性排除）
    if main_vk in dict(_MODIFIER_MODS):
        return False

    # 主键检查
    native = event.nativeVirtualKey() or 0
    if native:
        native = _MODIFIER_VK_MAP.get(native, native)
        if native == main_vk:
            return True
    if qt_key_to_vk(event.key()) == main_vk:
        return True
    if 32 <= main_vk <= 126 and event.text().lower() == chr(main_vk):
        return True
    return False


@dataclass
class Shortcut:
    """窗口内快捷键：按键规范 + 触发条件 + 处理器"""

    config_key: str
    condition: Callable[[object], bool] = None  # host 状态检查，None 表示始终可用
    handler: Callable[[object], None] = None    # 接收 host 参数

    def matches(self, event: QKeyEvent, host: object) -> bool:
        if self.condition is not None and not self.condition(host):
            return False
        return spec_matches_event(host.config.get(self.config_key), event)


class ShortcutRegistry:
    """统一快捷键注册表：按宿主窗口类分组注册窗口内快捷键"""

    _window_map: dict[type, list[Shortcut]] = {}
    _disabled: bool = False  # 托盘「禁用快捷键」总开关（含滚轮快捷键匹配）

    @classmethod
    def set_disabled(cls, disabled: bool):
        """禁用/启用全部窗口内快捷键（键盘 + 滚轮），不影响托盘菜单等鼠标操作"""
        cls._disabled = bool(disabled)

    @classmethod
    def is_disabled(cls) -> bool:
        return cls._disabled

    @classmethod
    def register(cls, host_cls: type, shortcut: Shortcut):
        cls._window_map.setdefault(host_cls, []).append(shortcut)

    @classmethod
    def host_classes(cls) -> tuple[type, ...]:
        """返回已注册快捷键的全部宿主窗口类。"""
        return tuple(cls._window_map)

    @classmethod
    def match_window(cls, host_cls: type, event: QKeyEvent, host: object):
        """返回命中的第一个快捷键（按键 + 状态条件均满足），否则 None"""
        if cls._disabled:
            return None
        for sc in cls._window_map.get(host_cls, []):
            if sc.matches(event, host):
                return sc
        return None


# 输入控件类型：焦点落在这些控件时不触发窗口快捷键（文字标注编辑器 / 数值框等）
_EDITABLE_WIDGET_TYPES = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)


class HostShortcutDispatcher(QObject):
    """应用级窗口内快捷键兜底分发器。

    背景：截图遮罩 / 贴图窗口及其 owned 子窗口（编辑栏、工具设置栏、
    放大镜设置子框）均为 Qt.Tool 无边框窗口。子窗口激活或宿主焦点
    漂移后，按键不再进入宿主 keyPressEvent，导致窗口内快捷键失效
    （如贴图编辑态的放大镜开关）。

    本分发器在应用级拦截 KeyPress：从焦点控件沿父链回溯所属宿主，
    命中注册表则执行并消费事件；焦点在输入控件（文字编辑 / 数值框）
    或无宿主归属时不干预。与宿主 keyPressEvent 的直接分发互不冲突：
    已匹配事件被消费不会二次触发，未匹配事件走原路径。
    """

    def eventFilter(self, obj, event):
        if event.type() != QEvent.KeyPress or not isinstance(obj, QWidget):
            return False
        if isinstance(obj, _EDITABLE_WIDGET_TYPES):
            return False
        host = self._host_of(obj)
        if host is None:
            return False
        # 文字标注编辑器（QTextEdit 子类已覆盖）及其宿主挂载的活动编辑器兜底
        if self._points_to_editor(obj, host):
            return False
        sc = ShortcutRegistry.match_window(type(host), event, host)
        if sc is None:
            return False
        sc.handler(host)
        return True

    @staticmethod
    def _host_of(w: QWidget):
        """沿父链回溯查找按键所属的快捷键宿主实例。"""
        classes = ShortcutRegistry.host_classes()
        while w is not None:
            for cls in classes:
                if isinstance(w, cls):
                    return w
            w = w.parentWidget()
        return None

    @staticmethod
    def _points_to_editor(obj: QWidget, host) -> bool:
        """焦点控件是否属于当前激活的文字标注编辑器。"""
        tm = getattr(getattr(host, "edit_ctrl", None), "text_mgr", None)
        active_editor = getattr(tm, "active_editor", None)
        if active_editor is None:
            return False
        w = obj
        while w is not None:
            if w is active_editor:
                return True
            w = w.parentWidget()
        return False


# ==================== 全局热键后端 ====================

# Win32 RegisterHotKey 修饰键掩码
_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_SHIFT = 0x0004
_MOD_WIN = 0x0008
_MOD_NOREPEAT = 0x4000

_WM_HOTKEY = 0x0312                # WM_HOTKEY
_ERROR_ALREADY_REGISTERED = 1409   # ERROR_HOTKEY_ALREADY_REGISTERED

# vk → Win32 修饰键掩码（修饰键已由 _MODIFIER_VK_MAP 归一为左右通用值）
_VK_MOD_BITS = {
    17: _MOD_CONTROL,   # VK_CONTROL
    16: _MOD_SHIFT,     # VK_SHIFT
    18: _MOD_ALT,       # VK_MENU
    91: _MOD_WIN,       # VK_LWIN
}

# 无修饰键时仍允许注册为系统热键的按键：功能键 F1-F24 / PrtSc / Pause / ScrollLock。
# 普通字符键（单独 A、1 等）若被系统热键抢占会整键吞掉、破坏正常输入，改走钩子监听。
_NO_MOD_OK_VKS = set(range(112, 136)) | {44, 19, 145}

_user32 = None


def _win32():
    """懒加载 user32（RegisterHotKey / UnregisterHotKey）；非 Windows 或加载失败返回 None。"""
    global _user32
    if _user32 is None and sys.platform == "win32":
        try:
            dll = ctypes.WinDLL("user32", use_last_error=True)
            dll.RegisterHotKey.argtypes = [
                wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
            dll.RegisterHotKey.restype = wintypes.BOOL
            dll.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            dll.UnregisterHotKey.restype = wintypes.BOOL
            _user32 = dll
        except (OSError, AttributeError):
            logger.exception("加载 user32 失败，高级模式不可用")
            _user32 = False
    return _user32 or None


def win32_supported() -> bool:
    """当前环境是否可用 Win32 系统热键（高级模式）。"""
    return _win32() is not None


def spec_to_hotkey_args(spec):
    """快捷键规范 → (Win32 修饰键掩码, 主键 vk)；不适用系统热键时返回 None。

    不适用的三种情形：无按键 / 纯修饰键 / 无修饰键的普通字符键（不抢占系统输入）。
    """
    if not isinstance(spec, dict):
        return None
    try:
        vks = [int(v) for v in (spec.get("vk") or [])]
    except (TypeError, ValueError):
        return None
    if not vks:
        return None
    main_vk = _MODIFIER_VK_MAP.get(vks[-1], vks[-1])
    if main_vk in _VK_MOD_BITS:
        return None
    mods = 0
    for vk in vks[:-1]:
        bit = _VK_MOD_BITS.get(_MODIFIER_VK_MAP.get(vk, vk))
        if bit is None:
            return None  # 主键前出现非修饰键：系统热键无法表达
        mods |= bit
    if not mods and main_vk not in _NO_MOD_OK_VKS:
        return None
    return mods, main_vk


def pynput_key_vk(key):
    """pynput 按键 → 归一化 vk（左右修饰键合并）；KeyCode 取 vk，Key 枚举取 value.vk"""
    if isinstance(key, keyboard.KeyCode):
        vk = key.vk
    elif isinstance(key, keyboard.Key):
        vk = getattr(key.value, "vk", None)
    else:
        vk = None
    if vk:
        vk = _MODIFIER_VK_MAP.get(vk, vk)
    return vk


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    """接收 GUI 线程消息队列里的 WM_HOTKEY（RegisterHotKey 以 hwnd=None 注册）"""

    def __init__(self, backend):
        super().__init__()
        self._backend = backend

    def nativeEventFilter(self, event_type, message):
        if event_type != b"windows_generic_MSG":
            return False, 0
        try:
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if msg.message != _WM_HOTKEY:
                return False, 0
            return self._backend.handle_hotkey(int(msg.wParam or 0)), 0
        except (TypeError, ValueError, OSError):
            # 解析异常不能吞掉后续原生消息
            logger.exception("WM_HOTKEY 消息解析失败")
            return False, 0


class Win32HotkeyBackend:
    """Win32 系统热键后端（高级模式）：RegisterHotKey + 原生事件过滤接收 WM_HOTKEY。

    系统热键在按键送达目标窗口之前先行处理，因此目标软件把同一按键当作自身
    快捷键使用（如 VS Code 的 F1）时本程序仍能生效；代价是该按键不再送达目标窗口。
    已被系统级热键占用的组合注册失败，由调用方安排回退。
    """

    def __init__(self, on_trigger: Callable[[str], None]):
        self._on_trigger = on_trigger
        self._names: dict[int, str] = {}   # hotkey id → 槽位名
        self._next_id = 1
        self._filter = None

    def apply(self, specs: dict) -> list[str]:
        """全量重注册给定快捷键，返回注册失败的槽位名列表。"""
        dll = _win32()
        if dll is None:
            return list(specs)
        self.clear()
        self._install_filter()
        failures: list[str] = []
        for name, spec in specs.items():
            args = spec_to_hotkey_args(spec)
            if args is None:
                failures.append(name)
                continue
            hotkey_id = self._next_id
            self._next_id += 1
            if not self._register(dll, hotkey_id, *args):
                failures.append(name)
                continue
            self._names[hotkey_id] = name
        if failures:
            logger.info("系统热键注册失败: %s", failures)
        return failures

    @staticmethod
    def _register(dll, hotkey_id: int, mods: int, vk: int) -> bool:
        """注册单个热键；优先带 MOD_NOREPEAT（长按不连发），不支持时退回普通注册。"""
        if dll.RegisterHotKey(None, hotkey_id, mods | _MOD_NOREPEAT, vk):
            return True
        err = ctypes.get_last_error()
        if err == _ERROR_ALREADY_REGISTERED:
            logger.info("系统热键已被占用: id=%s vk=%s mods=%s", hotkey_id, vk, mods)
            return False
        if dll.RegisterHotKey(None, hotkey_id, mods, vk):
            return True
        logger.warning("RegisterHotKey 失败: vk=%s mods=%s err=%s", vk, mods,
                       ctypes.get_last_error())
        return False

    def handle_hotkey(self, hotkey_id: int) -> bool:
        """命中已注册热键：投递到事件循环触发（不在原生消息过滤中直接执行截图）"""
        name = self._names.get(hotkey_id)
        if name is None:
            return False
        QTimer.singleShot(0, lambda n=name: self._on_trigger(n))
        return True

    def clear(self):
        dll = _win32()
        if dll is not None:
            for hotkey_id in self._names:
                dll.UnregisterHotKey(None, hotkey_id)
        self._names.clear()

    def stop(self):
        self.clear()
        self._remove_filter()

    def _install_filter(self):
        if self._filter is not None:
            return
        app = QCoreApplication.instance()
        if app is None:
            return
        self._filter = _WinHotkeyFilter(self)
        app.installNativeEventFilter(self._filter)

    def _remove_filter(self):
        if self._filter is None:
            return
        app = QCoreApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self._filter)
        self._filter = None


class PynputHotkeyBackend:
    """低级键盘钩子后端（pynput / WH_KEYBOARD_LL）：观察按键序列，不拦截按键。

    与其它软件共享同一按键（双方都会响应）；被其它低级钩子吞掉、或目标窗口
    以更高完整性级别运行时可能收不到事件，即传统「静默失效」场景。
    """

    def __init__(self, on_trigger: Callable[[str], None]):
        self._on_trigger = on_trigger
        self._specs: dict[str, list[int]] = {}
        self._pressed_vks: set[int] = set()
        self._listener = None

    def apply(self, specs: dict) -> list[str]:
        """按新快捷键表重建监听；空表则停止钩子线程。永远无失败。"""
        self.stop()
        self._specs = {
            name: [int(v) for v in (spec.get("vk") or [])]
            for name, spec in specs.items()
        }
        if not any(self._specs.values()):
            return []
        self._listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._listener.daemon = True
        self._listener.start()
        return []

    def stop(self):
        if self._listener:
            self._listener.stop()
            self._listener = None
        self._pressed_vks.clear()

    def _on_press(self, key):
        vk = pynput_key_vk(key)
        if vk:
            self._pressed_vks.add(vk)
        self._check()

    def _on_release(self, key):
        vk = pynput_key_vk(key)
        if vk:
            self._pressed_vks.discard(vk)

    def _check(self):
        """当前按下集合包含某个快捷键的全部 vk 即命中（按槽位声明顺序取首个）"""
        for name, vks in self._specs.items():
            if vks and set(vks) <= self._pressed_vks:
                self._on_trigger(name)
                return


# 全局热键槽位 → 日志用名称（不参与 UI 展示，无需翻译）
_SLOT_LABELS = {"screenshot": "区域截图", "fullscreen": "全屏截图",
                "ocr": "OCR", "clipboard": "剪贴板记录"}


class HotkeyManager(QObject):
    """全局快捷键管理器：高级模式（系统热键）+ 低级键盘钩子回退。

    - advanced=True（默认）：能用 RegisterHotKey 表达的快捷键走系统热键，
      被其它软件占用时仍生效；注册失败或不适用于系统热键的（如单独 A 键）
      自动回退到低级钩子监听，失败清单经 registration_changed 上报 UI。
    - advanced=False：全部走低级钩子（不抢占按键，与其它软件共享）。
    """

    screenshot_triggered = Signal()
    fullscreen_triggered = Signal()
    ocr_triggered = Signal()
    clipboard_triggered = Signal()
    #: 注册异常槽位变化（如 ["screenshot"]）：非空表示部分快捷键回退到监听模式
    registration_changed = Signal(list)

    _SLOTS = ("screenshot", "fullscreen", "ocr", "clipboard")

    def __init__(self, screenshot_key=None, fullscreen_key=None, ocr_key=None,
                 clipboard_key=None, advanced: bool = True):
        super().__init__()
        self._specs = {
            "screenshot": screenshot_key or {},
            "fullscreen": fullscreen_key or {},
            "ocr": ocr_key or {},
            "clipboard": clipboard_key or {},
        }
        self._signals = {
            "screenshot": self.screenshot_triggered,
            "fullscreen": self.fullscreen_triggered,
            "ocr": self.ocr_triggered,
            "clipboard": self.clipboard_triggered,
        }
        self._suspended = False
        self._advanced = bool(advanced)
        self._fallback: list[str] = []
        self._hook = PynputHotkeyBackend(self._trigger)
        self._win = Win32HotkeyBackend(self._on_win_hotkey) if self.advanced_available() else None
        self._apply()

    @staticmethod
    def advanced_available() -> bool:
        """本机是否支持高级模式（仅 Windows 且 user32 可用）。"""
        return win32_supported()

    # ==================== 模式与注册 ====================

    @property
    def advanced(self) -> bool:
        """当前是否以高级模式运行（不可用时自动降级为 False）。"""
        return self._advanced and self._win is not None

    @property
    def fallback_slots(self) -> list[str]:
        """高级模式下未能注册为系统热键、已回退到钩子监听的槽位名。"""
        return list(self._fallback)

    def set_advanced(self, advanced: bool):
        """切换高级/基础模式（设置页复选框）"""
        advanced = bool(advanced)
        if advanced == self._advanced:
            return
        self._advanced = advanced
        self._apply()

    def set_suspended(self, suspended: bool):
        """挂起/恢复全局快捷键（如设置面板录制快捷键、托盘「禁用快捷键」时屏蔽）。

        高级模式下挂起会注销系统热键，否则系统会吞掉按键，录制框收不到击键事件。
        """
        suspended = bool(suspended)
        if suspended == self._suspended:
            return
        self._suspended = suspended
        self._apply()

    def update_hotkeys(self, screenshot_key=None, fullscreen_key=None, ocr_key=None,
                       clipboard_key=None):
        """更新快捷键并立即重新注册"""
        self._specs["screenshot"] = screenshot_key or {}
        self._specs["fullscreen"] = fullscreen_key or {}
        self._specs["ocr"] = ocr_key or {}
        self._specs["clipboard"] = clipboard_key or {}
        self._apply()

    def _apply(self):
        """按当前模式与状态全量重建两端注册：系统热键优先，其余走低级钩子。"""
        specs = {} if self._suspended else {
            name: self._specs[name] for name in self._SLOTS
            if (self._specs[name] or {}).get("vk")
        }
        fallback: list[str] = []
        if self.advanced:
            win_specs = {}
            hook_specs = {}
            for name, spec in specs.items():
                if spec_to_hotkey_args(spec) is None:
                    hook_specs[name] = spec   # 系统热键无法表达：静默走钩子
                else:
                    win_specs[name] = spec
            failed = self._win.apply(win_specs)
            for name in failed:
                hook_specs[name] = specs[name]
            fallback = failed
            self._hook.apply(hook_specs)
        else:
            if self._win is not None:
                self._win.stop()
            self._hook.apply(specs)
        if fallback != self._fallback:
            self._fallback = fallback
            self.registration_changed.emit(list(fallback))

    # ==================== 触发 ====================

    def _on_win_hotkey(self, name: str):
        self._trigger(name)

    def _trigger(self, name: str):
        if self._suspended:
            return
        signal = self._signals.get(name)
        if signal is None:
            return
        logger.info("触发: %s（%s）", _SLOT_LABELS.get(name, name),
                    "系统热键" if (name not in self._fallback and self.advanced)
                    else "键盘监听")
        signal.emit()

    def stop(self):
        self._hook.stop()
        if self._win is not None:
            self._win.stop()
