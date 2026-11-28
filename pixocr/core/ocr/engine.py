# pixocr/core/ocr/engine.py
"""OCR 引擎适配层（oxocr 库）。

- recognize(QImage, params) -> oxocr OcrResult：QImage 转 BGR ndarray 后交给
  oxocr 门面，由它完成 预处理（dark_to_light / pad_border）→ 检测/方向/识别 →
  后处理（ghost_filter / corrections / normalize）与排版（raw/line/para/layout）。
- 推理默认进程内常驻（首次识别加载模型，之后亚秒级出结果）；可配置
  backend="subprocess" 改为一次性子进程（内存零残留，oxocr.runtime.executor）。
- 排版切换无需重推理：result.as_text(mode) 直接按新模式重排文本。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QImage

__all__ = [
    "OcrParams", "recognize", "qimage_to_bgr",
    "LAYOUT_LINE", "LAYOUT_PARA", "LAYOUT_LAYOUT", "LAYOUT_RAW",
    "LAYOUT_OPTIONS",
]

DEFAULT_MODEL = "ppocrv6_small"
DEFAULT_TEXT_SCORE = 0.5

# 排版模式（与 oxocr postprocess 的 mode 一致）
LAYOUT_LINE = "line"
LAYOUT_PARA = "para"
LAYOUT_LAYOUT = "layout"
LAYOUT_RAW = "raw"
LAYOUT_OPTIONS = (LAYOUT_LINE, LAYOUT_LAYOUT, LAYOUT_PARA, LAYOUT_RAW)


@dataclass
class OcrParams:
    """一次识别所需的可调参数，由调用方从用户配置构建（from_config）。"""

    model: str = DEFAULT_MODEL          # oxocr 模型 id
    backend: str = "inprocess"          # inprocess=进程内常驻 / subprocess=子进程一次性
    use_cls: bool = True                # 方向分类模型
    text_score: float = DEFAULT_TEXT_SCORE
    num_threads: int = 0                # 0=自动（默认 CPU 核心数一半）
    dark_convert: bool = True           # 深色截图转浅色

    @classmethod
    def from_config(cls, config) -> "OcrParams":
        """从配置对象（需提供 get(key, default) 接口）构建参数。

        config 为 None 或键缺失时使用默认值；非法值钳位/回退。
        """
        if config is None:
            return cls()
        try:
            text_score = max(0.0, min(1.0, float(
                config.get("ocr/text_score", DEFAULT_TEXT_SCORE))))
        except (TypeError, ValueError):
            text_score = DEFAULT_TEXT_SCORE
        try:
            num_threads = max(0, int(config.get("ocr/num_threads", 0)))
        except (TypeError, ValueError):
            num_threads = 0

        from pixocr.core.ocr.model_registry import normalize_model_id

        try:
            backend = config.ocr_backend
        except AttributeError:
            backend = str(config.get("ocr/backend") or "inprocess")
        return cls(
            model=normalize_model_id(config.get("ocr/model") or DEFAULT_MODEL),
            backend=backend if backend in ("inprocess", "subprocess") else "inprocess",
            use_cls=bool(config.get("ocr/use_cls", True)),
            text_score=text_score,
            num_threads=num_threads,
            dark_convert=bool(config.get("ocr/dark_convert", True)),
        )


def qimage_to_bgr(image: QImage) -> np.ndarray:
    """QImage → HxWx3 BGR ndarray（oxocr load_image 约定）。

    使用 Format_BGR888 直转并按 bytesPerLine 处理行对齐，返回拷贝
    以脱离 Qt 缓冲区生命周期（后台线程使用安全）。
    """
    img = image.convertToFormat(QImage.Format.Format_BGR888)
    h, w = img.height(), img.width()
    if h <= 0 or w <= 0:
        raise ValueError("空图像无法识别")
    bpl = img.bytesPerLine()
    arr = np.frombuffer(img.constBits(), dtype=np.uint8).reshape(h, bpl)
    arr = arr[:, : w * 3].reshape(h, w, 3)
    return arr.copy()


def recognize(image: QImage, params: OcrParams | None = None, *,
              force_pad: bool = False):
    """识别一张 QImage，返回 oxocr OcrResult。

    文本取 result.text（默认排版）或 result.as_text(mode)（任意模式重排，
    无需重推理）；抛出 oxocr 异常（模型缺失/下载失败等）由调用方展示。

    Args:
        params: 识别参数（模型/后端/方向分类/置信度阈值/线程数/深色转换），
            None 时使用默认值
        force_pad: True 时（识别重试）跳过尺寸阈值，强制填充空白边。
    """
    import oxocr

    p = params or OcrParams()
    kwargs: dict = dict(
        model=p.model,
        use_cls=p.use_cls,
        text_score=p.text_score,
        num_threads=p.num_threads,
        dark_convert=p.dark_convert,
        force_pad=bool(force_pad),
    )
    if p.backend == "subprocess":
        kwargs["backend"] = "subprocess"
    # 模型目录不显式传参：由启动时写入的 OXOCR_MODEL_DIR 统一决定
    # （默认 <项目根>/models，打包后 <exe>/models；用户显式设置的
    # 环境变量优先）。不传可避免用户自定义目录被打包分支覆盖。
    from pixocr.core.ocr.model_registry import ensure_default_model_dir

    ensure_default_model_dir()
    return oxocr.ocr(qimage_to_bgr(image), **kwargs)
