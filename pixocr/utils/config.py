"""
配置管理模块 - 使用 ~/.pixocr/config.json 持久化
"""
import os
import sys
import json
from PySide6.QtCore import QDir
from PySide6.QtGui import QColor

from pixocr.utils.i18n import LANGUAGES
from pixocr.utils.utils import (
    build_autostart_command,
    get_autostart_command,
    normalize_command,
    set_autostart,
    system_language,
    system_theme,
)

# 「自动（跟随系统）」：界面语言 / 外观主题的缺省选项，实际取值见
# AppConfig.effective_language / effective_theme
AUTO = "auto"

# 可选的界面语言：auto=跟随系统，其余为 i18n.LANGUAGES 中的具体语言码
LANGUAGE_OPTIONS = (AUTO,) + tuple(code for code, _ in LANGUAGES)
# 可选的外观主题：auto=跟随系统，其余为 ui.styles.style 已注册的主题名
THEME_OPTIONS = (AUTO, "light", "dark")

# 翻译目标语言旧配置值（locale 代码）→ 模型注册表语言代码
_LEGACY_TARGET_LANGS = {"zh_CN": "zh", "en_US": "en"}


class AppConfig:
    """应用配置管理"""

    _dir = os.path.join(QDir.homePath(), ".pixocr")
    _path = os.path.join(_dir, "config.json")

    def __init__(self):
        self._defaults = {
            # 热键：{"display": 用户可见字符串, "vk": Windows 虚拟键码数组}
            "hotkey/screenshot": {"display": "F1", "vk": [112]},   # VK_F1=0x70
            "hotkey/fullscreen": {"display": "F3", "vk": [114]},   # VK_F3=0x72
            "hotkey/ocr": {"display": "F4", "vk": [115]},         # VK_F4=0x73
            "hotkey/clipboard": {"display": "Alt+V", "vk": [18, 86]},  # Alt+V
            # 托盘「禁用快捷键」：勾选后所有快捷键（全局热键 + 窗口内）不生效
            "hotkey/disabled": False,
            # 高级热键：用 Win32 RegisterHotKey 注册系统热键（被其它软件占用时也生效）；
            # 取消勾选则退回 pynput 低级键盘钩子监听（不抢占按键）
            "hotkey/advanced": True,
            # 窗口内快捷键（截图窗口 / 贴图窗口 keyPressEvent，统一注册表）
            "shortcut/confirm": {"display": "Enter", "vk": [13]},   # VK_RETURN
            "shortcut/cancel": {"display": "Esc", "vk": [27]},      # VK_ESCAPE
            "shortcut/close_pin": {"display": "Esc", "vk": [27]},   # VK_ESCAPE
            "shortcut/undo": {"display": "Ctrl+Z", "vk": [17, 90]}, # VK_Z=0x5A
            "shortcut/redo": {"display": "Ctrl+Y", "vk": [17, 89]}, # VK_Y=0x59
            "shortcut/copy": {"display": "Ctrl+C", "vk": [17, 67]}, # VK_C=0x43
            "shortcut/save": {"display": "Ctrl+S", "vk": [17, 83]}, # VK_S=0x53
            "shortcut/color_hex": {"display": "H", "vk": [72]},     # VK_H=0x48
            "shortcut/color_rgb": {"display": "R", "vk": [82]},     # VK_R=0x52
            # 编辑栏快捷键（工具默认 1-7 对应按钮顺序，放大镜默认不设置）
            "edit/tool_shape": {"display": "1", "vk": [49]},  # VK_1
            "edit/tool_arrow": {"display": "2", "vk": [50]},  # VK_2
            "edit/tool_pen": {"display": "3", "vk": [51]},    # VK_3
            "edit/tool_text": {"display": "4", "vk": [52]},   # VK_4
            "edit/tool_marker": {"display": "5", "vk": [53]}, # VK_5
            "edit/tool_mosaic": {"display": "6", "vk": [54]}, # VK_6
            "edit/tool_eraser": {"display": "7", "vk": [55]}, # VK_7
            "edit/magnifier": {"display": "", "vk": []},      # 放大镜：默认不设置
            # 外观主题：auto=跟随系统（浅色/深色），light=浅色（默认），dark=深色
            "appearance/theme": "light",
            # 界面语言：auto=跟随系统（默认，中文系统→简体中文，其余→English），
            # zh_CN=简体中文（源语言），en_US=English
            "general/language": AUTO,
            "save/path": os.path.join(QDir.homePath(), "Pictures", "PixOCR"),
            "save/format": "PNG",
            "save/filename_format": "PixOCR_$%Y%m%d_%H%M%S_%f$",
            "autostart": False,
            "history/enabled": True,
            "history/max_count": 50,
            "history/max_days": 30,
            "history/cleanup_mode": "count",
            "history/path": os.path.join(QDir.homePath(), "Pictures", "PixOCR", "history"),
            "capture/snap_enabled": True,
            "capture/snap_threshold": 10,
            "capture/smart_select_enabled": True,
            "capture/smart_select_titlebar": True,
            "capture/smart_select_level": "element",
            # 智能框选层级：window=整个窗口 / control=子窗口级（面板、工具栏等）/ element=控件元素级（按钮、文本框等）
            # 全屏截图（F3）范围：screen=鼠标所在屏幕，all=所有屏幕拼接
            "capture/fullscreen_scope": "screen",
            "capture/select_color": "#4096ff",
            "capture/select_width": 4,
            "capture/smart_select_color": "#ffffff",
            # 智能框选双色相间边框的副色（默认黑，与主色白交替）
            "capture/smart_select_color2": "#000000",
            "capture/smart_select_width": 1,
            "capture/crosshair_enabled": False,
            "capture/crosshair_color": "#00a8ff",
            "capture/crosshair_width": 1,
            "capture/handle_color": "#00a8ff",
            "capture/handle_outline_color": "#ffffff",
            "capture/handle_outline_width": 1,
            "capture/handle_size": 6,
            "pin/default_opacity": 100,
            "pin/show_scale": True,
            "pin/show_opacity": True,
            "pin/glow_focus_color": "#0066cc",
            "pin/glow_unfocus_color": "#8c96a0",
            "pin/edit": {"display": "Ctrl+E", "vk": [17, 69]},                      # VK_E=0x45
            "pin/toggle_top": {"display": "Ctrl+T", "vk": [17, 84]},                # VK_T=0x54
            "pin/toggle_shadow": {"display": "Ctrl+Shift+S", "vk": [17, 16, 83]},   # VK_S=0x53
            # 滚轮快捷键（vk 仅存修饰键；空 = 滚轮直接生效）
            "pin/wheel_opacity": {"display": "Alt", "vk": [18]},   # VK_MENU
            "pin/wheel_scale": {"display": "", "vk": []},
            # 编辑工具默认设置（工具栏调整实时写回，无设置页 UI）
            "edit/color": "#ff0000",
            "edit/pen_width": 3,
            "edit/pen_style": "pencil",
            "edit/shape_style": "rect",
            "edit/arrow_style": "standard",
            "edit/mosaic_style": "original",
            "edit/mosaic_size": 6,
            "edit/shape_filled": False,
            "edit/shape_radius": 0,
            "edit/marker_circle_type": "HOLLOW",
            "edit/marker_number_type": "ARABIC",
            "edit/marker_start": 1,
            "edit/marker_radius": 14,
            "edit/marker_stroke": 2,
            "edit/marker_padding": 2,
            "edit/marker_fill_color": "#FF0000",
            "edit/marker_border_color": "#FF0000",
            "edit/marker_text_color": "#FF0000",
            "edit/marker_font_family": "Arial",
            "edit/marker_bold": False,
            "edit/marker_italic": False,
            "edit/font_size": 14,
            "edit/font_family": "Microsoft YaHei",
            "edit/font_bold": False,
            "edit/font_italic": False,
            # OCR
            "ocr/model": "ppocrv6_small",  # oxocr 模型 id（模型管理页可下载/切换）
            # 模型存储目录：空 = 默认（源码运行 <项目根>/models，打包后 <exe>/models）；
            # 模型管理页「修改目录」写入绝对路径，重置回退默认
            "ocr/model_dir": "",
            "ocr/backend": "inprocess",  # 推理模式：inprocess=进程内常驻 / subprocess=子进程一次性
            "ocr/layout": "para",  # 结果排版：raw/line/para/layout
            "ocr/use_cls": True,
            "ocr/text_score": 0.5,
            "ocr/num_threads": 0,  # 0=自动（默认CPU核心数一半）
            "ocr/dark_convert": True,  # 识别前自动检测深色截图并转为浅色
            "ocr/history_max_entries": 100,
            "ocr/history_dir": os.path.join(
                QDir.homePath(), "Pictures", "PixOCR", "ocr_history"
            ),
            # OCR 手动框选边框样式（独立于普通截图的 capture/select_*）
            "ocr/select_color": "#4096ff",
            "ocr/select_width": 2,
            # OCR 模式智能选框开关（默认关闭，仅手动拖拽框选）
            "ocr/smart_select_enabled": False,
            # OCR 模式框选放大镜开关（默认关闭）
            "ocr/magnifier_enabled": False,
            # 剪贴板记录：仅记录文字内容（复制文件时记录路径文本）
            "clipboard/enabled": True,
            "clipboard/max_count": 1000,
            # 剪贴板记录窗口置顶（标题栏按钮切换后持久化，下次遵循配置）
            "clipboard/pinned": True,
            # 记录文件为该目录下 clipboard_history.json；默认与配置同目录
            "clipboard/history_dir": os.path.join(QDir.homePath(), ".pixocr"),
            # 翻译（OpenAI 兼容大模型接口）：服务列表，支持多套配置
            "translate/providers": [
                {
                    "type": "openai",  # 服务类型
                    "name": "OpenAI",
                    "api_url": "http://127.0.0.1:8000/v1",
                    "api_key": "llama",
                    "model": "qwen3.5-4b",
                    "thinking": True,  # 是否思考；关闭时请求附带禁用思考字段
                    "timeout": 120,  # 单次请求超时（秒），与 core/translate.TIMEOUT 一致
                    "enabled": True,  # 是否启用；未启用的服务不参与翻译
                },
            ],
            # 打开翻译面板即自动翻译（默认关闭，需手动点击「翻译」）
            "translate/auto_translate": False,
            "translate/source_lang": "auto",  # 源语言：auto=自动检测
            # 目标语言：模型注册表语言代码（默认 en=英文），清单见
            # core/translate.target_lang_options；兼容旧值 zh_CN/en_US
            "translate/target_lang": "en",
        }
        self._data = self._load()

    def _load(self) -> dict:
        """从 JSON 文件加载配置，失败时返回空 dict（使用默认值）"""
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def _save(self):
        """原子写入 JSON 配置文件"""
        try:
            os.makedirs(self._dir, exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)
        except OSError:
            pass

    def get(self, key: str, default=None):
        if key in self._data:
            return self._data[key]
        if default is None:
            default = self._defaults.get(key)
        return default

    def set(self, key: str, value):
        self._data[key] = value
        self._save()

    def reset(self, keys):
        """删除指定配置键，使其回退到默认值"""
        changed = False
        for key in keys:
            if key in self._data:
                del self._data[key]
                changed = True
        if changed:
            self._save()

    def get_bool(self, key: str) -> bool:
        val = self.get(key)
        if isinstance(val, str):
            return val.lower() in ("true", "1", "yes")
        return bool(val)

    def get_int(self, key: str) -> int:
        try:
            return int(self.get(key))
        except (ValueError, TypeError):
            return 0

    def get_str(self, key: str) -> str:
        return str(self.get(key) or "")

    # ---------- 便捷属性 ----------

    def _hotkey_spec(self, key: str) -> dict:
        """返回热键规范 {"display": str, "vk": [int, ...]}，无效/未设置时为空规范"""
        val = self.get(key)
        if isinstance(val, dict) and isinstance(val.get("vk"), list):
            return val
        return {"display": "", "vk": []}

    def _set_hotkey(self, key: str, val):
        """写入热键规范；非 dict 视为清空"""
        if isinstance(val, dict) and isinstance(val.get("vk"), list):
            self.set(key, val)
        else:
            self.set(key, {"display": "", "vk": []})

    @property
    def screenshot_hotkey(self) -> dict:
        return self._hotkey_spec("hotkey/screenshot")

    @screenshot_hotkey.setter
    def screenshot_hotkey(self, val):
        self._set_hotkey("hotkey/screenshot", val)

    @property
    def fullscreen_hotkey(self) -> dict:
        return self._hotkey_spec("hotkey/fullscreen")

    @fullscreen_hotkey.setter
    def fullscreen_hotkey(self, val):
        self._set_hotkey("hotkey/fullscreen", val)

    @property
    def hotkey_ocr(self) -> dict:
        return self._hotkey_spec("hotkey/ocr")

    @hotkey_ocr.setter
    def hotkey_ocr(self, val):
        self._set_hotkey("hotkey/ocr", val)

    @property
    def clipboard_hotkey(self) -> dict:
        return self._hotkey_spec("hotkey/clipboard")

    @clipboard_hotkey.setter
    def clipboard_hotkey(self, val):
        self._set_hotkey("hotkey/clipboard", val)

    @property
    def clipboard_enabled(self) -> bool:
        """剪贴板记录开关：关闭后暂停记录（已有记录仍可查看）。"""
        return self.get_bool("clipboard/enabled")

    @clipboard_enabled.setter
    def clipboard_enabled(self, val: bool):
        self.set("clipboard/enabled", bool(val))

    @property
    def clipboard_max_count(self) -> int:
        """剪贴板记录保留条数上限。"""
        return max(1, self.get_int("clipboard/max_count") or 1000)

    @clipboard_max_count.setter
    def clipboard_max_count(self, val: int):
        self.set("clipboard/max_count", max(1, int(val)))

    @property
    def clipboard_pinned(self) -> bool:
        """剪贴板记录窗口置顶状态（标题栏切换后持久化，默认置顶）。"""
        return self.get_bool("clipboard/pinned")

    @clipboard_pinned.setter
    def clipboard_pinned(self, val: bool):
        self.set("clipboard/pinned", bool(val))

    @property
    def clipboard_history_dir(self) -> str:
        """剪贴板记录保存目录（记录文件为该目录下 clipboard_history.json）。"""
        path = self.get_str("clipboard/history_dir") or os.path.join(
            QDir.homePath(), ".pixocr"
        )
        os.makedirs(path, exist_ok=True)
        return path

    @clipboard_history_dir.setter
    def clipboard_history_dir(self, val: str):
        self.set("clipboard/history_dir", val)

    @property
    def shortcuts_disabled(self) -> bool:
        """托盘「禁用快捷键」：True 时所有快捷键不生效（默认 False）。"""
        return self.get_bool("hotkey/disabled")

    @shortcuts_disabled.setter
    def shortcuts_disabled(self, val: bool):
        self.set("hotkey/disabled", bool(val))

    @property
    def hotkey_advanced(self) -> bool:
        """高级热键模式：True=系统热键注册（默认），False=低级键盘钩子监听。"""
        return self.get_bool("hotkey/advanced")

    @hotkey_advanced.setter
    def hotkey_advanced(self, val: bool):
        self.set("hotkey/advanced", bool(val))

    @property
    def save_path(self) -> str:
        path = self.get_str("save/path")
        os.makedirs(path, exist_ok=True)
        return path

    @save_path.setter
    def save_path(self, val: str):
        self.set("save/path", val)

    @property
    def save_format(self) -> str:
        return self.get_str("save/format") or "PNG"

    @save_format.setter
    def save_format(self, val: str):
        self.set("save/format", val)

    @property
    def filename_format(self) -> str:
        return self.get_str("save/filename_format") or "PixOCR_$%Y%m%d_%H%M%S_%f$"

    @filename_format.setter
    def filename_format(self, val: str):
        self.set("save/filename_format", val)

    @property
    def autostart(self) -> bool:
        return self.get_bool("autostart")

    @autostart.setter
    def autostart(self, val: bool):
        self.set("autostart", val)

    def sync_autostart(self) -> bool:
        """启动时校验开机自启注册表项，指向的路径不是当前程序时自动接管。

        注册表里的命令是「勾选那一刻」的 ``sys.executable`` + 脚本路径拼成的。
        便携版更新（换目录 / 换文件名）或仓库、venv 搬迁后，该项仍指向旧路径，
        开机自启会拉起旧版本，甚至因文件已不存在而静默失效。

        策略为**以最新为准，只接管不误删**：

        - 已开启且注册表项缺失 → 按当前路径补写
        - 已开启且指向的路径与当前不一致 → 按当前路径重写（接管到最新版）
        - 已开启且指向当前路径 → 不写入（幂等）
        - 已关闭 → 保持原样，**不删除**注册表条目（打包版与源码版共用同一份
          config.json，残留条目可能属于另一份安装，删除会误伤）

        返回是否发生了实际写入。非 Windows 与 OCR 子进程直接跳过。
        """
        if sys.platform != "win32" or "--ocr-worker" in sys.argv[1:]:
            return False
        try:
            return self._sync_autostart_win()
        except Exception as e:
            # 校验属尽力而为的维护动作，任何异常都不得影响应用启动
            print(f"[PixOCR] 校验开机自启设置失败: {e}")
            return False

    def _sync_autostart_win(self) -> bool:
        """Windows 下的接管实现（调用方已做平台与子进程判断）。

        读写的失败分别被 get_autostart_command / set_autostart 兜住并转为
        None / False，此处只按返回值决策，不存在未捕获异常。
        """
        if not self.autostart:
            # 已关闭：保持原样，不删除注册表条目（可能属于另一份安装）
            return False

        current = get_autostart_command()
        expected = build_autostart_command()
        if (current is not None
                and normalize_command(current) == normalize_command(expected)):
            return False

        reason = "注册表项缺失" if current is None \
            else f"路径已变更（原值：{current}）"
        if not set_autostart(True):
            # 写入失败仅告警，绝不因注册表被占用/无权限而阻断应用启动
            print("[PixOCR] 开机自启接管失败（不影响启动）")
            return False
        print(f"[PixOCR] 开机自启已接管到当前版本（{reason}）-> {expected}")
        return True

    @property
    def theme(self) -> str:
        """用户选择的外观主题：auto=跟随系统，light=浅色（默认），dark=深色。

        注意存的是「用户选择」，实际生效的主题见 :attr:`effective_theme`。
        """
        val = self.get_str("appearance/theme")
        return val if val in THEME_OPTIONS else "light"

    @theme.setter
    def theme(self, val: str):
        self.set("appearance/theme",
                 val if val in THEME_OPTIONS else "light")

    @property
    def effective_theme(self) -> str:
        """实际生效的外观主题（"light" / "dark"）。

        theme 为 auto 时按当前系统主题判定；每次现算，不落盘——用户在
        设置里改动 Windows 主题后，下一次读取即反映最新系统状态。
        """
        if self.theme == AUTO:
            return system_theme()
        return self.theme

    @property
    def language(self) -> str:
        """用户选择的界面语言：auto=跟随系统（默认），zh_CN=简体中文，en_US=English。

        注意存的是「用户选择」，实际生效的语言见 :attr:`effective_language`。
        """
        val = self.get_str("general/language")
        return val if val in LANGUAGE_OPTIONS else AUTO

    @language.setter
    def language(self, val: str):
        self.set("general/language",
                 val if val in LANGUAGE_OPTIONS else AUTO)

    @property
    def effective_language(self) -> str:
        """实际生效的界面语言（"zh_CN" / "en_US"）。

        language 为 auto 时按系统显示语言判定：简体或繁体中文系统用简体中文，
        其余一律 English。每次现算，不落盘。
        """
        if self.language == AUTO:
            return system_language()
        return self.language

    @property
    def history_enabled(self) -> bool:
        return self.get_bool("history/enabled")

    @property
    def history_max_count(self) -> int:
        return self.get_int("history/max_count") or 50

    @property
    def history_max_days(self) -> int:
        return self.get_int("history/max_days") or 30

    @property
    def history_cleanup_mode(self) -> str:
        mode = self.get_str("history/cleanup_mode")
        return mode if mode in ("count", "days") else "count"

    @property
    def history_dir(self) -> str:
        path = self.get_str("history/path") or os.path.join(
            QDir.homePath(), "Pictures", "PixOCR", "history"
        )
        os.makedirs(path, exist_ok=True)
        return path

    @property
    def snap_enabled(self) -> bool:
        return self.get_bool("capture/snap_enabled")

    @property
    def snap_threshold(self) -> int:
        return self.get_int("capture/snap_threshold") or 10

    @property
    def smart_select_enabled(self) -> bool:
        return self.get_bool("capture/smart_select_enabled")

    @smart_select_enabled.setter
    def smart_select_enabled(self, val: bool):
        self.set("capture/smart_select_enabled", val)

    @property
    def smart_select_titlebar(self) -> bool:
        return self.get_bool("capture/smart_select_titlebar")

    @smart_select_titlebar.setter
    def smart_select_titlebar(self, val: bool):
        self.set("capture/smart_select_titlebar", val)

    @property
    def smart_select_level(self) -> str:
        level = self.get_str("capture/smart_select_level")
        return level if level in ("window", "control", "element") else "window"

    @smart_select_level.setter
    def smart_select_level(self, val: str):
        self.set("capture/smart_select_level", val)

    @property
    def fullscreen_scope(self) -> str:
        """全屏截图范围：screen=鼠标所在屏幕，all=所有屏幕拼接。"""
        scope = self.get_str("capture/fullscreen_scope")
        return scope if scope in ("screen", "all") else "screen"

    @fullscreen_scope.setter
    def fullscreen_scope(self, val: str):
        self.set("capture/fullscreen_scope",
                 val if val in ("screen", "all") else "screen")

    def _color_attr(self, key: str, fallback: str) -> QColor:
        """读取颜色配置：无效时回退到默认值。"""
        name = self.get_str(key)
        color = QColor(name)
        return color if color.isValid() else QColor(fallback)

    def _set_color(self, key: str, val, fallback: str):
        color = QColor(val) if isinstance(val, str) else QColor(val)
        self.set(key, color.name(QColor.HexRgb) if color.isValid() else fallback)

    @property
    def select_color(self) -> QColor:
        return self._color_attr("capture/select_color", "#4096ff")

    @select_color.setter
    def select_color(self, val):
        self._set_color("capture/select_color", val, "#4096ff")

    @property
    def select_width(self) -> int:
        return self.get_int("capture/select_width")

    @select_width.setter
    def select_width(self, val: int):
        self.set("capture/select_width", int(val))

    @property
    def smart_select_color(self) -> QColor:
        return self._color_attr("capture/smart_select_color", "#ffffff")

    @smart_select_color.setter
    def smart_select_color(self, val):
        self._set_color("capture/smart_select_color", val, "#ffffff")

    @property
    def smart_select_color2(self) -> QColor:
        return self._color_attr("capture/smart_select_color2", "#000000")

    @smart_select_color2.setter
    def smart_select_color2(self, val):
        self._set_color("capture/smart_select_color2", val, "#000000")

    @property
    def smart_select_width(self) -> int:
        return self.get_int("capture/smart_select_width")

    @smart_select_width.setter
    def smart_select_width(self, val: int):
        self.set("capture/smart_select_width", int(val))

    @property
    def crosshair_enabled(self) -> bool:
        """区域截图框选时是否显示十字线（默认关闭）。"""
        return self.get_bool("capture/crosshair_enabled")

    @crosshair_enabled.setter
    def crosshair_enabled(self, val: bool):
        self.set("capture/crosshair_enabled", bool(val))

    @property
    def crosshair_color(self) -> QColor:
        return self._color_attr("capture/crosshair_color", "#00a8ff")

    @crosshair_color.setter
    def crosshair_color(self, val):
        self._set_color("capture/crosshair_color", val, "#00a8ff")

    @property
    def crosshair_width(self) -> int:
        return self.get_int("capture/crosshair_width")

    @crosshair_width.setter
    def crosshair_width(self, val: int):
        self.set("capture/crosshair_width", int(val))

    @property
    def handle_color(self) -> QColor:
        return self._color_attr("capture/handle_color", "#00a8ff")

    @handle_color.setter
    def handle_color(self, val):
        self._set_color("capture/handle_color", val, "#00a8ff")

    @property
    def handle_outline_color(self) -> QColor:
        return self._color_attr("capture/handle_outline_color", "#ffffff")

    @handle_outline_color.setter
    def handle_outline_color(self, val):
        self._set_color("capture/handle_outline_color", val, "#ffffff")

    @property
    def handle_outline_width(self) -> int:
        return self.get_int("capture/handle_outline_width")

    @handle_outline_width.setter
    def handle_outline_width(self, val: int):
        self.set("capture/handle_outline_width", int(val))

    @property
    def handle_size(self) -> int:
        return self.get_int("capture/handle_size")

    @handle_size.setter
    def handle_size(self, val: int):
        self.set("capture/handle_size", int(val))

    @property
    def pin_default_opacity(self) -> int:
        return self.get_int("pin/default_opacity")

    @property
    def pin_glow_focus_color(self) -> QColor:
        return self._color_attr("pin/glow_focus_color", "#0066cc")

    @pin_glow_focus_color.setter
    def pin_glow_focus_color(self, val):
        self._set_color("pin/glow_focus_color", val, "#0066cc")

    @property
    def pin_glow_unfocus_color(self) -> QColor:
        return self._color_attr("pin/glow_unfocus_color", "#8c96a0")

    @pin_glow_unfocus_color.setter
    def pin_glow_unfocus_color(self, val):
        self._set_color("pin/glow_unfocus_color", val, "#8c96a0")

    # ---------- 编辑工具默认设置 ----------

    @property
    def edit_color(self) -> QColor:
        name = self.get_str("edit/color")
        color = QColor(name)
        return color if color.isValid() else QColor("#ff0000")

    @edit_color.setter
    def edit_color(self, val):
        color = QColor(val) if isinstance(val, str) else QColor(val)
        self.set("edit/color", color.name(QColor.HexRgb) if color.isValid()
                 else "#ff0000")

    @property
    def edit_pen_width(self) -> int:
        return self.get_int("edit/pen_width")

    @edit_pen_width.setter
    def edit_pen_width(self, val: int):
        self.set("edit/pen_width", int(val))

    @property
    def edit_pen_style(self) -> str:
        return self.get_str("edit/pen_style")

    @edit_pen_style.setter
    def edit_pen_style(self, val: str):
        self.set("edit/pen_style", val)

    @property
    def edit_shape_style(self) -> str:
        return self.get_str("edit/shape_style")

    @edit_shape_style.setter
    def edit_shape_style(self, val: str):
        self.set("edit/shape_style", val)

    @property
    def edit_arrow_style(self) -> str:
        return self.get_str("edit/arrow_style")

    @edit_arrow_style.setter
    def edit_arrow_style(self, val: str):
        self.set("edit/arrow_style", val)

    @property
    def edit_mosaic_style(self) -> str:
        return self.get_str("edit/mosaic_style")

    @edit_mosaic_style.setter
    def edit_mosaic_style(self, val: str):
        self.set("edit/mosaic_style", val)

    @property
    def edit_mosaic_size(self) -> int:
        return self.get_int("edit/mosaic_size")

    @edit_mosaic_size.setter
    def edit_mosaic_size(self, val: int):
        self.set("edit/mosaic_size", int(val))

    @property
    def edit_shape_filled(self) -> bool:
        return self.get_bool("edit/shape_filled")

    @edit_shape_filled.setter
    def edit_shape_filled(self, val: bool):
        self.set("edit/shape_filled", bool(val))

    @property
    def edit_shape_radius(self) -> int:
        return self.get_int("edit/shape_radius")

    @edit_shape_radius.setter
    def edit_shape_radius(self, val: int):
        self.set("edit/shape_radius", int(val))

    @property
    def edit_marker_circle_type(self) -> str:
        return self.get_str("edit/marker_circle_type")

    @edit_marker_circle_type.setter
    def edit_marker_circle_type(self, val: str):
        self.set("edit/marker_circle_type", val)

    @property
    def edit_marker_number_type(self) -> str:
        return self.get_str("edit/marker_number_type")

    @edit_marker_number_type.setter
    def edit_marker_number_type(self, val: str):
        self.set("edit/marker_number_type", val)

    @property
    def edit_marker_start(self) -> int:
        return self.get_int("edit/marker_start")

    @edit_marker_start.setter
    def edit_marker_start(self, val: int):
        self.set("edit/marker_start", int(val))

    @property
    def edit_marker_radius(self) -> int:
        return self.get_int("edit/marker_radius")

    @edit_marker_radius.setter
    def edit_marker_radius(self, val: int):
        self.set("edit/marker_radius", int(val))

    @property
    def edit_marker_stroke(self) -> int:
        return self.get_int("edit/marker_stroke")

    @edit_marker_stroke.setter
    def edit_marker_stroke(self, val: int):
        self.set("edit/marker_stroke", int(val))

    @property
    def edit_marker_padding(self) -> int:
        return self.get_int("edit/marker_padding")

    @edit_marker_padding.setter
    def edit_marker_padding(self, val: int):
        self.set("edit/marker_padding", int(val))

    @property
    def edit_marker_fill_color(self) -> str:
        return self.get_str("edit/marker_fill_color")

    @edit_marker_fill_color.setter
    def edit_marker_fill_color(self, val: str):
        self.set("edit/marker_fill_color", val)

    @property
    def edit_marker_border_color(self) -> str:
        return self.get_str("edit/marker_border_color")

    @edit_marker_border_color.setter
    def edit_marker_border_color(self, val: str):
        self.set("edit/marker_border_color", val)

    @property
    def edit_marker_text_color(self) -> str:
        return self.get_str("edit/marker_text_color")

    @edit_marker_text_color.setter
    def edit_marker_text_color(self, val: str):
        self.set("edit/marker_text_color", val)

    @property
    def edit_marker_font_family(self) -> str:
        return self.get_str("edit/marker_font_family")

    @edit_marker_font_family.setter
    def edit_marker_font_family(self, val: str):
        self.set("edit/marker_font_family", val)

    @property
    def edit_marker_bold(self) -> bool:
        return self.get_bool("edit/marker_bold")

    @edit_marker_bold.setter
    def edit_marker_bold(self, val: bool):
        self.set("edit/marker_bold", bool(val))

    @property
    def edit_marker_italic(self) -> bool:
        return self.get_bool("edit/marker_italic")

    @edit_marker_italic.setter
    def edit_marker_italic(self, val: bool):
        self.set("edit/marker_italic", bool(val))

    @property
    def edit_font_size(self) -> int:
        return self.get_int("edit/font_size")

    @edit_font_size.setter
    def edit_font_size(self, val: int):
        self.set("edit/font_size", int(val))

    @property
    def edit_font_family(self) -> str:
        return self.get_str("edit/font_family")

    @edit_font_family.setter
    def edit_font_family(self, val: str):
        self.set("edit/font_family", val)

    @property
    def edit_font_bold(self) -> bool:
        return self.get_bool("edit/font_bold")

    @edit_font_bold.setter
    def edit_font_bold(self, val: bool):
        self.set("edit/font_bold", bool(val))

    @property
    def edit_font_italic(self) -> bool:
        return self.get_bool("edit/font_italic")

    @edit_font_italic.setter
    def edit_font_italic(self, val: bool):
        self.set("edit/font_italic", bool(val))

    # ---------- OCR ----------

    @property
    def ocr_model(self) -> str:
        """OCR 模型 id（oxocr 注册表命名，如 ppocrv6_small；默认 ppocrv6_small）。

        旧版本配置值（PP-OCRv6_small 等）映射为对应 oxocr id；
        未知 id 回退默认值。
        """
        val = self.get_str("ocr/model")
        from pixocr.core.ocr.model_registry import normalize_model_id

        return normalize_model_id(val)

    @ocr_model.setter
    def ocr_model(self, val: str):
        from pixocr.core.ocr.model_registry import normalize_model_id

        self.set("ocr/model", normalize_model_id(val))

    @property
    def ocr_backend(self) -> str:
        """OCR 推理模式："inprocess"=进程内常驻（默认），"subprocess"=子进程一次性。"""
        val = self.get_str("ocr/backend")
        return val if val in ("inprocess", "subprocess") else "inprocess"

    @ocr_backend.setter
    def ocr_backend(self, val: str):
        self.set("ocr/backend",
                 val if val in ("inprocess", "subprocess") else "inprocess")

    @property
    def ocr_layout(self) -> str:
        """OCR 结果排版模式：raw/line/para/layout（默认 para）。"""
        val = self.get_str("ocr/layout")
        return val if val in ("raw", "line", "para", "layout") else "para"

    @ocr_layout.setter
    def ocr_layout(self, val: str):
        self.set("ocr/layout",
                 val if val in ("raw", "line", "para", "layout") else "para")

    @property
    def ocr_use_cls(self) -> bool:
        """是否使用方向识别模型（默认 True）。"""
        return self.get_bool("ocr/use_cls")

    @ocr_use_cls.setter
    def ocr_use_cls(self, val: bool):
        self.set("ocr/use_cls", bool(val))

    @property
    def ocr_text_score(self) -> float:
        """文本框置信度阈值（0.0~1.0，默认 0.5）。"""
        val = self.get("ocr/text_score")
        try:
            v = float(val)
        except (TypeError, ValueError):
            v = 0.5
        return max(0.0, min(1.0, v))

    @ocr_text_score.setter
    def ocr_text_score(self, val: float):
        self.set("ocr/text_score", max(0.0, min(1.0, float(val))))

    @property
    def ocr_num_threads(self) -> int:
        """ONNX 推理线程数（0=自动，CPU核心数一半）。"""
        return self.get_int("ocr/num_threads")

    @ocr_num_threads.setter
    def ocr_num_threads(self, val: int):
        self.set("ocr/num_threads", max(0, int(val)))

    @property
    def ocr_dark_convert(self) -> bool:
        """识别前是否自动检测深色截图并转换为浅色（默认 True）。"""
        return self.get_bool("ocr/dark_convert")

    @ocr_dark_convert.setter
    def ocr_dark_convert(self, val: bool):
        self.set("ocr/dark_convert", bool(val))

    @property
    def ocr_history_max_entries(self) -> int:
        """OCR 历史记录最大条数（默认 500）。"""
        val = self.get_int("ocr/history_max_entries")
        return val if val > 0 else 500

    @ocr_history_max_entries.setter
    def ocr_history_max_entries(self, val: int):
        self.set("ocr/history_max_entries", max(1, int(val)))

    @property
    def ocr_history_dir(self) -> str:
        """OCR 历史记录保存目录。"""
        path = self.get_str("ocr/history_dir") or os.path.join(
            QDir.homePath(), "Pictures", "PixOCR", "ocr_history"
        )
        os.makedirs(path, exist_ok=True)
        return path

    @ocr_history_dir.setter
    def ocr_history_dir(self, val: str):
        self.set("ocr/history_dir", val)

    @property
    def ocr_select_color(self) -> QColor:
        """OCR 手动框选边框颜色。"""
        return self._color_attr("ocr/select_color", "#4096ff")

    @ocr_select_color.setter
    def ocr_select_color(self, val):
        self._set_color("ocr/select_color", val, "#4096ff")

    @property
    def ocr_select_width(self) -> int:
        """OCR 手动框选边框宽度。"""
        return self.get_int("ocr/select_width")

    @ocr_select_width.setter
    def ocr_select_width(self, val: int):
        self.set("ocr/select_width", int(val))

    @property
    def ocr_smart_select_enabled(self) -> bool:
        """OCR 模式智能选框开关（默认关闭，仅手动拖拽框选）。"""
        return self.get_bool("ocr/smart_select_enabled")

    @ocr_smart_select_enabled.setter
    def ocr_smart_select_enabled(self, val: bool):
        self.set("ocr/smart_select_enabled", bool(val))

    @property
    def ocr_magnifier_enabled(self) -> bool:
        """OCR 模式框选放大镜开关（默认关闭）。"""
        return self.get_bool("ocr/magnifier_enabled")

    @ocr_magnifier_enabled.setter
    def ocr_magnifier_enabled(self, val: bool):
        self.set("ocr/magnifier_enabled", bool(val))

    # ---------- 翻译（OpenAI 兼容大模型接口） ----------

    @property
    def translate_providers(self) -> list[dict]:
        """翻译服务配置列表（已归一化）。

        [{type, name, api_url, api_key, model, thinking, timeout, enabled}]
        """
        val = self.get("translate/providers")
        out: list[dict] = []
        if isinstance(val, list):
            for item in val:
                if not isinstance(item, dict):
                    continue
                try:
                    timeout = int(item.get("timeout", 120))
                except (TypeError, ValueError):
                    timeout = 120
                out.append({
                    "type": str(item.get("type") or "").strip() or "openai",
                    "name": str(item.get("name") or "").strip() or "OpenAI",
                    "api_url": str(item.get("api_url") or "").strip(),
                    "api_key": str(item.get("api_key") or ""),
                    "model": str(item.get("model") or "").strip(),
                    "thinking": bool(item.get("thinking", True)),
                    "timeout": max(1, min(600, timeout)),
                    "enabled": bool(item.get("enabled", True)),
                })
        return out

    @translate_providers.setter
    def translate_providers(self, val: list):
        self.set("translate/providers", list(val))

    @property
    def translate_auto_translate(self) -> bool:
        """打开翻译面板即自动翻译（默认关闭）。"""
        return self.get_bool("translate/auto_translate")

    @translate_auto_translate.setter
    def translate_auto_translate(self, val: bool):
        self.set("translate/auto_translate", bool(val))

    @property
    def translate_source_lang(self) -> str:
        """翻译源语言：auto=自动检测（默认）/ zh_CN / en_US。"""
        val = self.get_str("translate/source_lang")
        return val if val in ("auto", "zh_CN", "en_US") else "auto"

    @translate_source_lang.setter
    def translate_source_lang(self, val: str):
        self.set("translate/source_lang",
                 val if val in ("auto", "zh_CN", "en_US") else "auto")

    @property
    def translate_target_lang(self) -> str:
        """翻译目标语言：模型注册表语言代码（默认 en=英文）。

        兼容旧配置值（zh_CN/en_US 自动映射）；非法值回退默认英文。
        可选清单见 core/translate.target_lang_options。
        """
        val = _LEGACY_TARGET_LANGS.get(self.get_str("translate/target_lang"),
                                       self.get_str("translate/target_lang"))
        if val in ("zh", "en"):
            return val  # 内置回退项恒可用（注册表缺失时清单仅含这两项）
        try:
            from pixocr.core.ocr.model_registry import supported_languages
            if any(l["code"] == val for l in supported_languages()):
                return val
        except Exception:  # noqa: BLE001 注册表缺失时仅接受内置项
            pass
        return "en"

    @translate_target_lang.setter
    def translate_target_lang(self, val: str):
        self.set("translate/target_lang",
                 _LEGACY_TARGET_LANGS.get(val, val) or "en")
