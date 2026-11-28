# pixocr/ui/app_icon.py
"""应用 Logo 图标共享入口。

Logo 为 resources/icon/logo.svg 编译进 Qt 资源，QIcon 按请求尺寸
实时渲染 SVG，托盘 / 任务栏 / 窗口内嵌显示共用此入口。
"""
from PySide6.QtGui import QIcon, QPixmap

import pixocr.resources_rc  # noqa: F401  注册 Qt 资源（主题模块未必先于本模块导入）

LOGO_PATH = ":/resources/icon/logo.svg"


def app_icon() -> QIcon:
    """应用 Logo 图标（用于托盘 / 窗口任务栏图标）。"""
    return QIcon(LOGO_PATH)


def logo_pixmap(size: int) -> QPixmap:
    """指定边长的 Logo 位图（用于界面内嵌显示，如设置标题栏）。"""
    return QIcon(LOGO_PATH).pixmap(size, size)
