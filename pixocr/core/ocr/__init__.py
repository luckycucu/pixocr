# pixocr/core/ocr/__init__.py
"""OCR 识别模块（oxocr 引擎适配层）。"""
from .engine import (
    OcrParams,
    recognize,
    qimage_to_bgr,
    LAYOUT_LINE,
    LAYOUT_PARA,
    LAYOUT_LAYOUT,
    LAYOUT_RAW,
    LAYOUT_OPTIONS,
)

__all__ = [
    "OcrParams",
    "recognize",
    "qimage_to_bgr",
    "LAYOUT_LINE",
    "LAYOUT_PARA",
    "LAYOUT_LAYOUT",
    "LAYOUT_RAW",
    "LAYOUT_OPTIONS",
]
