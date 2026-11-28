"""
国际化（i18n）支持模块 - 基于 Qt 翻译体系（QTranslator + .ts/.qm）

- 翻译文件统一存放于项目 i18n/ 目录：zh_CN.ts / en_US.ts（编译为对应 .qm）
- zh_CN 为源语言（代码内字符串即简体中文），运行时不安装翻译器；
  其它语言按配置加载 i18n/<lang>.qm
- 语言项显示名保持各语言原生写法（简体中文 / English），不做翻译
"""
import os

from PySide6.QtCore import QTranslator, QCoreApplication

# 支持的语言：(代码, 原生显示名)
LANGUAGES = (
    ("zh_CN", "简体中文"),
    ("en_US", "English"),
)
DEFAULT_LANGUAGE = "zh_CN"

# 翻译文件目录（项目根/i18n）
_I18N_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "i18n"
)

# 模块级持有引用，防止 QTranslator 被垃圾回收后翻译失效
_translator: QTranslator | None = None
_active: str = DEFAULT_LANGUAGE


def normalize(value) -> str:
    """归一化语言代码：非法/缺失值回退默认语言"""
    if isinstance(value, str) and value in dict(LANGUAGES):
        return value
    return DEFAULT_LANGUAGE


def language_display(code: str) -> str:
    """语言的原生显示名（未知代码回退代码本身）"""
    return dict(LANGUAGES).get(normalize(code), str(code))


def i18n_dir() -> str:
    return _I18N_DIR


def active_language() -> str:
    """当前已安装翻译器对应的语言"""
    return _active


def install(language: str) -> None:
    """按语言安装/卸载翻译器（幂等）。

    zh_CN 为源语言：卸载现有翻译器即可；其它语言加载 i18n/<lang>.qm，
    加载失败时保持源语言显示。
    """
    global _translator, _active
    lang = normalize(language)

    app = QCoreApplication.instance()
    if app is None:
        # QApplication 尚未创建（如纯单元测试）：仅记录目标语言
        _active = lang
        return

    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None

    if lang != DEFAULT_LANGUAGE:
        translator = QTranslator(app)
        if translator.load(os.path.join(_I18N_DIR, f"{lang}.qm")):
            app.installTranslator(translator)
            _translator = translator
    _active = lang
