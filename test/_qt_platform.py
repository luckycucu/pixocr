# test/_qt_platform.py
"""测试脚本的 Qt 平台兜底。

外部环境里残留的 QT_QPA_PLATFORM（如 Linux 的 xcb、带空格的 "xcb "）会让
Windows 版 Qt 在创建 QApplication 前直接弹出致命错误框并退出。测试脚本统一
在创建 QApplication 之前调用 ensure_qt_platform() 校验：只接受当前 Windows
Qt 构建实际提供的平台；缺失或非法时回退到脚本期望的平台。
"""
from __future__ import annotations

import os

# PySide6 Windows 构建自带的平台插件
_VALID_PLATFORMS = frozenset({"windows", "direct2d", "minimal", "offscreen"})


def ensure_qt_platform(default: str) -> str:
    """规范化 QT_QPA_PLATFORM；返回最终生效的平台名。"""
    value = os.environ.get("QT_QPA_PLATFORM", "").strip().lower()
    if value not in _VALID_PLATFORMS:
        value = default
    os.environ["QT_QPA_PLATFORM"] = value
    return value
