"""截图域：通用抓屏（ScreenCapture）+ overlay 输出生命周期（CaptureService）+ 多屏枚举（monitors）。"""
from pixocr.core.capture.screen import ScreenCapture
from pixocr.core.capture.service import CaptureService
from pixocr.core.capture.monitors import (
    Monitor,
    Rect,
    enum_monitors,
    bounding_box,
    monitor_at,
)

__all__ = [
    "ScreenCapture",
    "CaptureService",
    "Monitor",
    "Rect",
    "enum_monitors",
    "bounding_box",
    "monitor_at",
]
