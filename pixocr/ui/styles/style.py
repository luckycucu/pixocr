# pixocr/ui/styles/style.py
"""QSS 样式注册表：统一管理所有外观主题。

用法：
    style.get("dark", "edit_bar")      # 指定主题取组件 QSS
    style.get_component("edit_bar")    # 按当前激活主题取组件 QSS
    style.set_active("dark")           # 切换全局激活主题
    style.available_styles()           # 已注册主题列表
"""

from __future__ import annotations

from . import dark, light

_STYLE_MODULES: dict[str, object] = {
    "dark": dark,
    "light": light,
}

ACTIVE_STYLE = "light"


def get_colors(style_name: str | None = None) -> dict[str, str]:
    """返回指定（默认当前激活）主题的色板。

    主题未定义 COLORS 时回退 dark 主题，保证向后兼容。
    """
    name = style_name or ACTIVE_STYLE
    module = _STYLE_MODULES.get(name)
    colors = getattr(module, "COLORS", None) if module is not None else None
    if colors is None:
        colors = getattr(dark, "COLORS", {})
    return colors


def get_nav_icons(style_name: str | None = None) -> dict[str, str]:
    """返回指定（默认当前激活）主题的导航图标映射。

    主题未定义 NAV_ICONS 时回退 dark 主题（默认主题），保证向后兼容。
    """
    name = style_name or ACTIVE_STYLE
    module = _STYLE_MODULES.get(name)
    icons = getattr(module, "NAV_ICONS", None) if module is not None else None
    if icons is None:
        icons = getattr(dark, "NAV_ICONS", {})
    return icons


def get_nav_icons_selected(style_name: str | None = None) -> dict[str, str]:
    """返回指定（默认当前激活）主题的导航选中态图标映射（蓝底白图标）。

    主题未定义 NAV_ICONS_SELECTED 时回退 dark 主题，保证向后兼容。
    """
    name = style_name or ACTIVE_STYLE
    module = _STYLE_MODULES.get(name)
    icons = (getattr(module, "NAV_ICONS_SELECTED", None)
             if module is not None else None)
    if icons is None:
        icons = getattr(dark, "NAV_ICONS_SELECTED", {})
    return icons


def get_tool_icons(style_name: str | None = None) -> dict[str, dict[str, str]]:
    """返回指定（默认当前激活）主题的工具设置栏图标映射：工具 → 样式键 → 资源路径。

    主题未定义 TOOL_ICONS 时回退 dark 主题（默认主题），保证向后兼容。
    """
    name = style_name or ACTIVE_STYLE
    module = _STYLE_MODULES.get(name)
    icons = getattr(module, "TOOL_ICONS", None) if module is not None else None
    if icons is None:
        icons = getattr(dark, "TOOL_ICONS", {})
    return icons


def get_ocr_icons(style_name: str | None = None) -> dict[str, str]:
    """返回指定（默认当前激活）主题的 OCR 窗口图标映射：objectName → 资源路径。

    主题未定义 OCR_ICONS 时回退 dark 主题（默认主题），保证向后兼容。
    """
    name = style_name or ACTIVE_STYLE
    module = _STYLE_MODULES.get(name)
    icons = getattr(module, "OCR_ICONS", None) if module is not None else None
    if icons is None:
        icons = getattr(dark, "OCR_ICONS", {})
    return icons


def get_tooltip_qss(style_name: str | None = None) -> str:
    """返回指定（默认当前激活）主题的按钮级 tooltip QSS。

    Qt 怪癖：窗口/组件样式表内的 QToolTip 规则对 tooltip 不生效，
    须由带 tooltip 的组件自身 setStyleSheet 挂载（见 ServiceCard
    写入按钮），主题切换时调用方需同步刷新。
    """
    name = style_name or ACTIVE_STYLE
    module = _STYLE_MODULES.get(name)
    qss = getattr(module, "TOOLTIP_QSS", None) if module is not None else None
    if qss is None:
        qss = getattr(dark, "TOOLTIP_QSS", "")
    return qss


def neutral_icon_path(name: str, style_name: str | None = None) -> str:
    """按主题返回中性图标资源路径：light→black/，dark→white/。

    name 为不含扩展名的图标名，如 "marker_radius"。
    用于二级设置面板的文字→图标替换控件（NumericWidget/ColorBlockButton）。
    """
    s = style_name or ACTIVE_STYLE
    sub = "black" if s == "light" else "white"
    return f":/resources/icon/{sub}/{name}.svg"


def get(style_name: str, component: str) -> str:
    """返回指定外观主题下某组件的 QSS；主题或组件不存在时返回空串。"""
    module = _STYLE_MODULES.get(style_name)
    if module is None:
        return ""
    styles = getattr(module, "STYLES", {})
    return styles.get(component, "")


def get_component(component: str) -> str:
    """按当前激活主题返回组件 QSS（调用处简写）。"""
    return get(ACTIVE_STYLE, component)


def set_active(style_name: str) -> None:
    """切换全局激活主题；未知主题抛 ValueError。"""
    global ACTIVE_STYLE
    if style_name not in _STYLE_MODULES:
        raise ValueError(f"未知主题: {style_name!r}，可用: {available_styles()}")
    ACTIVE_STYLE = style_name


def available_styles() -> tuple[str, ...]:
    """返回全部已注册主题名。"""
    return tuple(_STYLE_MODULES)
