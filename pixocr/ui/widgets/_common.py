# pixocr/ui/widgets/_common.py
"""通用小组件共享辅助：主题取色函数与尺寸常量。"""

from pixocr.ui.styles import style

BTN_SIZE = 30  # 按钮宽高30×30px


def colors(key: str) -> str:
    """按当前激活主题取色板值（调用时动态解析，支持主题切换）。"""
    return style.get_colors().get(key, "")
