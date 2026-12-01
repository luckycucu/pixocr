# test/t_theme.py
"""验证外观主题系统：
1. dark/light 两主题组件键、NAV_ICONS/NAV_ICONS_SELECTED/TOOL_ICONS/COLORS 结构一致；
2. 两主题引用的全部资源路径存在且可加载为图标；
3. 编辑栏选中态(:checked)切白色图标（蓝底白图标）；
4. set_active 切换后 get_component / get_nav_icons / get_tool_icons / get_colors 跟随；
5. 配置默认主题为 light，支持 auto（跟随系统），非法值回退 light。
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon


def _collect_qss_urls(*modules) -> list[str]:
    urls = []
    pat = re.compile(r'url\("(:/[^"]+)"\)')
    for mod in modules:
        for qss in mod.STYLES.values():
            urls += pat.findall(qss)
    return sorted(set(urls))


def main() -> int:
    app = QApplication([])
    import pixocr.resources_rc  # noqa: F401
    from PySide6.QtCore import QFile
    from pixocr.ui.styles import dark, light
    from pixocr.ui.styles import style
    from pixocr.utils.config import AppConfig

    problems = []

    # ── 1. 组件键一致 ──
    if set(dark.STYLES) != set(light.STYLES):
        problems.append(
            f"STYLES 键不一致: 仅dark={set(dark.STYLES) - set(light.STYLES)}, "
            f"仅light={set(light.STYLES) - set(dark.STYLES)}")
    if set(dark.NAV_ICONS) != set(light.NAV_ICONS):
        problems.append("NAV_ICONS 键不一致")
    if set(dark.NAV_ICONS_SELECTED) != set(light.NAV_ICONS_SELECTED):
        problems.append("NAV_ICONS_SELECTED 键不一致")
    if set(dark.TOOL_ICONS) != set(light.TOOL_ICONS):
        problems.append("TOOL_ICONS 工具键不一致")
    for tool, styles in dark.TOOL_ICONS.items():
        if set(styles) != set(light.TOOL_ICONS.get(tool, {})):
            problems.append(f"TOOL_ICONS['{tool}'] 样式键不一致")
    if set(dark.OCR_ICONS) != set(light.OCR_ICONS):
        problems.append("OCR_ICONS 键不一致")
    for key in dark.COLORS:
        if key not in light.COLORS:
            problems.append(f"COLORS 缺少键: {key}")
    for key in ("text_enabled",):
        if key not in dark.COLORS:
            problems.append(f"dark.COLORS 缺少新键: {key}")

    # ── 2. 资源存在且可加载；黑色图标确为 #3C3C43 系（SVG 源文本替换） ──
    for path in _collect_qss_urls(dark, light):
        if not QFile.exists(path):
            problems.append(f"QSS 引用资源不存在: {path}")
    for mapping in (dark.NAV_ICONS, light.NAV_ICONS):
        for name, path in mapping.items():
            if not QFile.exists(path):
                problems.append(f"NAV_ICONS 资源不存在: {name} -> {path}")
            elif QIcon(path).isNull():
                problems.append(f"NAV_ICONS 图标加载失败: {path}")
    for mapping in (dark.NAV_ICONS_SELECTED, light.NAV_ICONS_SELECTED):
        for name, path in mapping.items():
            if not QFile.exists(path):
                problems.append(f"NAV_ICONS_SELECTED 资源不存在: {name} -> {path}")
            elif QIcon(path).isNull():
                problems.append(f"NAV_ICONS_SELECTED 图标加载失败: {path}")
    for theme_mod in (dark.TOOL_ICONS, light.TOOL_ICONS):
        for tool, styles in theme_mod.items():
            for key, path in styles.items():
                if not QFile.exists(path):
                    problems.append(f"TOOL_ICONS 资源不存在: {tool}.{key} -> {path}")
                elif QIcon(path).isNull():
                    problems.append(f"TOOL_ICONS 加载失败: {path}")

    # 浅色中性图标应指向 black 目录，语义彩色图标保持原目录
    for key in ("shape", "arrow"):
        for path in light.TOOL_ICONS[key].values():
            if "/black/" not in path:
                problems.append(f"浅色 TOOL_ICONS['{key}'] 未用黑色图标: {path}")
    for path in light.NAV_ICONS.values():
        if "/black/" not in path:
            problems.append(f"浅色 NAV_ICONS 未用黑色图标: {path}")
    # 导航选中态蓝底白图标：两主题均应指向 white 目录
    for theme_mod in (dark, light):
        for path in theme_mod.NAV_ICONS_SELECTED.values():
            if "/white/" not in path:
                problems.append(f"{theme_mod.__name__} NAV_ICONS_SELECTED 未用白色图标: {path}")
    # 浅色 OCR_ICONS 中性图标应指向 black 目录（语义蓝色 done 反馈图标除外）
    for name, path in light.OCR_ICONS.items():
        if name in ("ocrCopyCheck", "ocrWriteCheck"):
            continue
        if "/black/" not in path:
            problems.append(f"浅色 OCR_ICONS['{name}'] 未用黑色图标: {path}")
    # OCR_ICONS 资源存在性检查
    for theme_name, icons_mod in [("dark", dark), ("light", light)]:
        for name, path in icons_mod.OCR_ICONS.items():
            if not QFile.exists(path):
                problems.append(f"{theme_name} OCR_ICONS 资源不存在: {name} -> {path}")

    # ── 3. 编辑栏选中态蓝底白图标：工具/放大镜需有 :checked 白色图标规则 ──
    edit_bar = light.STYLES["edit_bar"]
    for prop in ("shape", "arrow", "pen", "text", "marker", "mosaic",
                 "eraser", "magnifier"):
        sel = (f'QPushButton[action="{prop}"]:checked' if prop == "magnifier"
               else f'QPushButton[tool="{prop}"]:checked')
        if sel not in edit_bar:
            problems.append(f"浅色编辑栏缺少选中态规则: {sel}")
    if 'background-color: #4096FF' not in edit_bar:
        problems.append("浅色编辑栏选中底色非 #4096FF")
    # 撤销/重做不随主题变灰蓝
    if ":/resources/icon/gray/action_undo.svg" not in edit_bar:
        problems.append("撤销图标规则缺失（应保持灰/蓝）")

    # ── 4. 主题切换跟随 ──
    style.set_active("light")
    assert style.ACTIVE_STYLE == "light"
    assert style.available_styles() == ("dark", "light"), \
        f"注册主题异常: {style.available_styles()}"
    assert "/black/" in style.get_nav_icons()["nav_system"]
    assert "/white/" in style.get_nav_icons_selected()["nav_system"]
    assert "/black/" in style.get_tool_icons()["shape"]["rect"]
    assert style.get_colors()["text_enabled"] == "#1F2329"
    assert "background-color: #F2F2F2" in style.get_component("edit_bar"), \
           "浅色编辑栏底色应为 Snipaste 同款 #F2F2F2（直角+细边框）"

    style.set_active("dark")
    assert "/white/" in style.get_nav_icons()["nav_system"]
    assert "/white/" in style.get_nav_icons_selected()["nav_system"]
    assert "/white/" in style.get_tool_icons()["shape"]["rect"]
    assert style.get_colors()["text_enabled"] == "#FFFFFF"

    try:
        style.set_active("nope")
        problems.append("未知主题未抛 ValueError")
    except ValueError:
        pass

    # ── 5. 配置默认与校验 ──
    cfg = AppConfig()
    if cfg.theme != "light":
        problems.append(f"默认主题应为 light，实际 {cfg.theme!r}")
    cfg.theme = "dark"
    if cfg.theme != "dark":
        problems.append("theme 写入失败")
    cfg.theme = "invalid"
    if cfg.theme != "light":
        problems.append("非法主题值未回退 light")
    # 「自动」：存 auto，实际主题由系统决定（light/dark 之一）
    cfg.theme = "auto"
    if cfg.theme != "auto":
        problems.append("theme=auto 写入失败")
    if cfg.effective_theme not in ("light", "dark"):
        problems.append(f"auto 主题解析异常: {cfg.effective_theme!r}")
    # 显式主题不受系统影响
    cfg.theme = "light"
    if cfg.effective_theme != "light":
        problems.append("显式 light 未绕过系统主题")
    cfg.reset(["appearance/theme"])

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
