# pixocr/core/latex.py
"""LaTeX 公式渲染（ziamath 适配层）。

- latex_to_svg：LaTeX 文本 → SVG 字符串（ziamath 原生导出，矢量无损）；
- svg_to_png_bytes：SVG 字符串 → PNG 字节（pillow_lunasvg 注册的 Pillow
  SVG 解码器栅格化，scale 控制输出分辨率倍数，参考 examples/latex2img/t2.py）。

公式预览（pixocr/ui/ocr/latex_panel.py）与导出共用本模块。
"""
from __future__ import annotations

import io

__all__ = ["LatexRenderError", "latex_to_svg", "svg_to_png_bytes", "svg_to_qimage"]

#: PNG 导出/预览渲染的栅格化倍率（相对 SVG 原始尺寸）
PNG_SCALE = 4


class LatexRenderError(Exception):
    """LaTeX 解析/渲染失败（语法错误等）。"""


def latex_to_svg(latex_text: str) -> str:
    """LaTeX 文本 → SVG 字符串。

    ziamath 解析失败的 LaTeX（语法错误/空公式）抛 LatexRenderError。
    """
    if not latex_text.strip():
        raise LatexRenderError("empty formula")
    try:
        import ziamath as zm

        svg = zm.Latex(latex_text).svg()
    except LatexRenderError:
        raise
    except Exception as e:  # noqa: BLE001 ziamath 各类解析错误统一透传
        raise LatexRenderError(str(e) or type(e).__name__) from e
    if not svg:
        raise LatexRenderError("empty svg")
    return svg


def svg_to_png_bytes(svg: str, scale: int = PNG_SCALE) -> bytes:
    """SVG 字符串 → PNG 字节（pillow_lunasvg 栅格化，RGBA 透明背景）。"""
    import pillow_lunasvg  # noqa: F401 导入即向 Pillow 注册 SVG 解码器
    from PIL import Image

    im = Image.open(io.BytesIO(svg.encode("utf-8")))
    im.load(scale=max(1, int(scale)))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def svg_to_qimage(svg: str, scale: int = PNG_SCALE):
    """SVG 字符串 → QImage（devicePixelRatio=scale，逻辑尺寸=SVG 原始尺寸）。

    预览查看器按逻辑尺寸适配缩放，放大至 scale 倍前均由高分辨率位图
    保证清晰度。
    """
    from PySide6.QtGui import QImage

    png = svg_to_png_bytes(svg, scale=scale)
    img = QImage.fromData(png)
    if img.isNull():
        raise LatexRenderError("svg rasterize failed")
    img.setDevicePixelRatio(float(scale))
    return img
