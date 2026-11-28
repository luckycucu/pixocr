"""
工具函数模块
"""
import os
import sys
import re
import shutil
import uuid
import getpass
import platform
import datetime
import winreg
from datetime import date, timedelta
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QImage


def copy_pixmap_to_clipboard(pixmap: QPixmap):
    """
    将 QPixmap 复制到系统剪贴板。

    Office(Word/PPT) 粘贴尺寸的计算公式为：显示尺寸 = 像素 × (屏幕 PPI / 图像 DPI)。
    屏幕像素密度通常是标称 96 DPI 的 DPR 倍（如 4K 屏物理 PPI≈128）。
    因此若把图像 DPI 写死为 96，粘贴后会放大 DPR 倍。
    这里把图像 DPI 写成“来源屏幕 96×DPR”，使官方换算后正好 1:1。
    """
    clipboard = QApplication.clipboard()
    image = pixmap.toImage()
    dpr = pixmap.devicePixelRatio()
    image.setDevicePixelRatio(1.0)
    dpi = 96.0 * max(1.0, dpr)
    image.setDotsPerMeterX(int(round(dpi / 0.0254)))
    image.setDotsPerMeterY(int(round(dpi / 0.0254)))
    clipboard.setImage(image)



def save_pixmap_to_file(pixmap: QPixmap, filepath: str, fmt: str = "PNG") -> bool:
    """保存 QPixmap 到文件"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    return pixmap.save(filepath, fmt.upper())


def format_ext(fmt: str = "PNG") -> str:
    """保存格式 → 文件扩展名"""
    ext = fmt.lower()
    return "jpg" if ext == "jpg" else ext


_BLOCK_RE = re.compile(r"\$([^$]*)\$")
_ILLEGAL_CHARS = '<>:"/\\|?*'


def _filename_values(now: datetime.datetime, width: int, height: int) -> dict:
    """取各变量当前的值；长名称在前，避免 %timestampS 误伤 %timestampMS。"""
    values = {
        "%timestampMS": str(int(now.timestamp() * 1000)),
        "%timestampS": str(int(now.timestamp())),
        "%username": getpass.getuser(),
        "%width": str(width),
        "%height": str(height),
        "%uuid": uuid.uuid4().hex,
        "%os": platform.system().lower(),
        "%Y": now.strftime("%Y"),
        "%m": now.strftime("%m"),
        "%d": now.strftime("%d"),
        "%H": now.strftime("%H"),
        "%M": now.strftime("%M"),
        "%S": now.strftime("%S"),
        "%f": now.strftime("%f")[:3],
    }
    return dict(
        sorted(values.items(), key=lambda kv: len(kv[0]), reverse=True)
    )


def render_filename(template: str, pixmap: QPixmap | None = None,
                    width: int = 0, height: int = 0) -> str:
    """解析文件名格式模板，输出不含扩展名的文件名。

    模板中 $...$ 块内支持：
      - 特殊变量：$%width$ $%height$ $%os$ $%username$ $%uuid$ $%timestampS$ $%timestampMS$
      - strftime 日期指令（%Y %m %d %H %M %S，%f 为 3 位毫秒）

    解析策略：先取各变量的值，再对 $...$ 块内容逐个 replace 替换
    （%Y 直接替换为年份，而非整串识别）；未识别指令剔除 % 前缀保留字母；
    最后统一替换文件名非法字符。
    """
    now = datetime.datetime.now()
    if pixmap is not None:
        width = int(pixmap.width())
        height = int(pixmap.height())
    values = _filename_values(now, width, height)

    def _render(match):
        content = match.group(1)
        for var, value in values.items():
            content = content.replace(var, value)
        return content.replace("%", "")

    name = _BLOCK_RE.sub(_render, template)
    for ch in _ILLEGAL_CHARS:
        name = name.replace(ch, "_")
    name = name.strip().strip(" .")
    return name or "PixOCR"


# 开机自启注册表位置与值名
_AUTOSTART_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_AUTOSTART_APP_NAME = "PixOCR"


def build_autostart_command() -> str:
    """构造当前进程对应的开机自启命令串。

    写入注册表与启动时的一致性校验共用此函数，保证两边期望值同源。
    """
    if getattr(sys, "frozen", False):
        # 打包运行：可执行文件本身即入口，无需脚本参数
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'


def normalize_command(cmd) -> str:
    """归一化命令串用于比较，忽略引号、多余空白与路径的大小写/斜杠差异。

    先把引号换成空格再按空白切分，因此带引号与不带引号的同一路径
    归一化后结果相同，避免无意义的重写。
    """
    if not isinstance(cmd, str) or not cmd:
        return ""
    tokens = cmd.replace('"', " ").split()
    return " ".join(
        os.path.normcase(os.path.normpath(tok)) for tok in tokens
    )


def get_autostart_command() -> str | None:
    """读取注册表中 PixOCR 的开机自启命令；不存在或读取失败返回 None"""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _AUTOSTART_KEY_PATH, 0, winreg.KEY_READ
        ) as key:
            value, _ = winreg.QueryValueEx(key, _AUTOSTART_APP_NAME)
        return value if isinstance(value, str) else None
    except OSError:
        return None


def set_autostart(enable: bool) -> bool:
    """Windows 开机自启（写注册表）。

    成功返回 True；失败仅打印日志，绝不向上抛出（调用方无需处理异常）。
    """
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _AUTOSTART_KEY_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enable:
                winreg.SetValueEx(
                    key, _AUTOSTART_APP_NAME, 0, winreg.REG_SZ,
                    build_autostart_command(),
                )
            else:
                try:
                    winreg.DeleteValue(key, _AUTOSTART_APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception as e:
        print(f"[PixOCR] 设置开机自启失败: {e}")
        return False


def is_autostart_enabled() -> bool:
    """检查是否已设置开机自启"""
    return get_autostart_command() is not None


def trim_working_set() -> bool:
    """修剪进程工作集：把当前物理页全部换出（任务管理器内存数值立即下降）。

    纯换出操作，不释放任何对象；被换出页在下次访问时按需载回。
    供主控制器在「无截图会话 / 无贴图窗口」以及启动预热结束后调用，
    规避 Windows 堆对已释放大块不主动归还 OS 导致的 RSS 停留峰值。

    实现说明（实测，Win10/11 多屏高 DPI）：
    旧实现用 ``SetProcessWorkingSetSize(hProcess, -1, -1)``，该调用在本机
    **恒返回 FALSE 且完全不回收**（连续 8 轮截图→回收实测 RSS 变化 0.0 MB），
    等于空转。改用 psapi 的 ``EmptyWorkingSet``：150MB→0.9MB 耗时 6~15ms，
    且**不影响截图热路径延迟**（换出的是干净页，下次访问为软缺页）。

    之所以换出工作集不会拖慢截图：截图路径的一次性初始化开销（Qt 栅格/
    字体缓存、D3D/DWM 状态等）在堆对象与内部缓存中，换出后重建代价很低；
    实测热身→回收后连续 8 轮「快捷键→遮罩可见」稳定在 99~118ms。

    非 Windows 或调用失败返回 False。
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        handle = wintypes.HANDLE(ctypes.windll.kernel32.GetCurrentProcess())
        try:
            psapi = ctypes.WinDLL("psapi")
        except OSError:
            psapi = ctypes.windll.psapi
        empty = psapi.EmptyWorkingSet
        empty.argtypes = [wintypes.HANDLE]
        empty.restype = wintypes.BOOL
        if empty(handle):
            return True
        # 兜底：个别环境下 psapi 未导出，退回 kernel32 的旧接口
        kernel32 = ctypes.windll.kernel32
        kernel32.SetProcessWorkingSetSize.restype = wintypes.BOOL
        return bool(kernel32.SetProcessWorkingSetSize(handle, -1, -1))
    except Exception:
        return False


# ── 系统环境探测（界面语言 / 外观主题的「自动」模式） ──

# Win32 LANGID 的主语言 ID（语言 ID 位于低 10 位）：中文含简体 0x0804、
# 繁体 0x0404 / 0x0C04(香港) / 0x1404(澳门)，一律归到简体中文界面
_LANGID_CHINESE = 0x04

# Windows 应用主题开关：AppsUseLightTheme = 1 浅色 / 0 深色
_THEME_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_THEME_REG_VALUE = "AppsUseLightTheme"


def system_language() -> str:
    """系统显示语言 → 应用界面语言：中文（简体或繁体）→ "zh_CN"，其余 → "en_US"。

    优先走 Win32 ``GetUserDefaultUILanguage``：它返回的是「显示语言」，
    而 ``QLocale.system()`` 取的是「区域格式」，二者在多语言系统上可能不一致。
    非 Windows / 调用失败时退回 QLocale，再失败兜底 "en_US"。

    纯读取、失败只回退不抛出，任何情况下都不得影响应用启动。
    """
    try:
        if sys.platform == "win32":
            import ctypes
            langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            if langid:
                primary = langid & 0x3FF
                return "zh_CN" if primary == _LANGID_CHINESE else "en_US"
    except Exception:
        pass
    try:
        from PySide6.QtCore import QLocale
        return ("zh_CN" if QLocale.system().language() == QLocale.Chinese
                else "en_US")
    except Exception:
        return "en_US"


def _system_theme_from_registry() -> str:
    """读 Windows 应用主题开关（AppsUseLightTheme）；读不到按浅色处理。"""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _THEME_REG_PATH, 0, winreg.KEY_READ
        ) as key:
            value, _ = winreg.QueryValueEx(key, _THEME_REG_VALUE)
        return "light" if int(value) else "dark"
    except Exception:
        return "light"


def system_theme() -> str:
    """系统主题 → "light" / "dark"（跟随 Windows 的应用配色）。

    先用 Qt 的 ``QStyleHints.colorScheme()``（Qt 6.5+ 直接反映系统配色）；
    尚未创建 QApplication 或返回 Unknown 时退回注册表 ``AppsUseLightTheme``；
    再失败兜底 "light"（浅色为本应用默认主题）。
    """
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app is not None:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
    except Exception:
        pass
    return _system_theme_from_registry()


def save_history(pixmap: QPixmap, config) -> str:
    """保存截图到自动保存目录"""
    if not config.history_enabled:
        return ""
    history_dir = config.history_dir
    save_dir = _history_target_dir(history_dir, config)
    filename = f"{render_filename(config.filename_format, pixmap)}.{format_ext(config.save_format)}"
    filepath = _unique_path(os.path.join(save_dir, filename))
    pixmap.save(filepath, config.save_format.upper())

    # 按配置清理旧文件
    if config.history_cleanup_mode == "days":
        _cleanup_history_by_days(history_dir, config.history_max_days)
    else:
        _cleanup_history(history_dir, config.history_max_count)
    return filepath


def _unique_path(filepath: str) -> str:
    """若文件已存在，在扩展名前追加 _1、_2… 避免重名覆盖"""
    if not os.path.exists(filepath):
        return filepath
    root, ext = os.path.splitext(filepath)
    i = 1
    while os.path.exists(f"{root}_{i}{ext}"):
        i += 1
    return f"{root}_{i}{ext}"


def _history_target_dir(base: str, config) -> str:
    """按模式返回实际保存目录：天模式创建日期子目录，数量模式直接用根目录"""
    if config.history_cleanup_mode == "days":
        sub = datetime.datetime.now().strftime("%Y-%m-%d")
        folder = os.path.join(base, sub)
        os.makedirs(folder, exist_ok=True)
        return folder
    os.makedirs(base, exist_ok=True)
    return base


def _cleanup_history(directory: str, max_count: int):
    """数量模式：只清理根目录下的图片文件，不处理子文件夹"""
    ext = (".png", ".jpg", ".jpeg", ".bmp")
    try:
        files = [
            os.path.join(directory, f)
            for f in os.listdir(directory)
            if os.path.isfile(os.path.join(directory, f))
            and os.path.splitext(f)[1].lower() in ext
        ]
        files.sort(key=os.path.getmtime, reverse=True)
        for old_file in files[max_count:]:
            os.remove(old_file)
    except Exception:
        pass


def _try_parse_date(name: str):
    """尝试把文件夹名解析为日期，失败返回 None"""
    try:
        return datetime.datetime.strptime(name, "%Y-%m-%d").date()
    except ValueError:
        return None


def _cleanup_history_by_days(directory: str, max_days: int):
    """天模式：只遍历一级日期子文件夹，删除日期超出 max_days 的整个文件夹"""
    cutoff = date.today() - timedelta(days=max_days)
    try:
        for name in os.listdir(directory):
            folder = os.path.join(directory, name)
            if not os.path.isdir(folder):
                continue
            folder_date = _try_parse_date(name)
            if folder_date is None:
                folder_date = date.fromtimestamp(os.path.getmtime(folder))
            if folder_date < cutoff:
                shutil.rmtree(folder, ignore_errors=True)
    except Exception:
        pass