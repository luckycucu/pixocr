# pixocr/core/translate.py
"""大模型翻译引擎（OpenAI 兼容 /chat/completions，requests 非流式）。

供 OCR 窗口翻译面板调用；纯 Python 实现，不依赖 Qt。
"""
from __future__ import annotations

import re

import requests

# 单次请求超时（秒）；本地小模型出词较慢，放宽到 120s
TIMEOUT = 120

# 旧式界面语言代码 → 提示词中的语言名（auto 表示自动检测）。
# 源语言与新版目标语言旧配置值沿用此映射
_LANG_NAMES = {
    "zh_CN": "简体中文",
    "en_US": "英语",
}

# 注册表不可用时的内置目标语言回退项（代码与 config 默认值一致）
_FALLBACK_TARGET_LANGS = (
    {"code": "zh", "chinese": "简体中文", "english": "Chinese (Simplified)"},
    {"code": "en", "chinese": "英语", "english": "English"},
)

# 注册表语言代码 → 中文名缓存（供提示词解析；空表不缓存以便重试）
_TARGET_NAME_CACHE: dict[str, str] = {}

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)

_MAX_DETAIL = 300  # 错误详情截断长度，避免弹窗/卡片被超长堆栈刷屏


class TranslateError(RuntimeError):
    """翻译失败（message 可直接展示给用户）。"""


def _short(msg: str) -> str:
    msg = " ".join(str(msg).split())
    return msg if len(msg) <= _MAX_DETAIL else msg[:_MAX_DETAIL] + "…"


def _endpoint(api_url: str) -> str:
    """由 API 地址推导 chat/completions 端点。

    兼容 http://host:port、http://host:port/v1、http://host:port/v1/
    以及已带 /chat/completions 的写法。
    """
    base = api_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def target_lang_options(ui_lang: str = "zh_CN") -> tuple[tuple[str, str], ...]:
    """翻译目标语言下拉选项：(显示名, 配置值=模型注册表语言代码)。

    清单来自模型注册表全部支持语言（排除 LaTeX 公式伪语言），排序与
    OCR 模型页语言筛选一致（常用语言置顶，其余按注册表中文名排序）；
    同显示名的多个代码去重为一项（如 la/latin 均为拉丁文）。
    显示名按界面语言取注册表中/英名。注册表不可用或为空时回退内置
    中英两项。
    """
    try:
        from pixocr.core.ocr.model_registry import (
            lang_order_key, supported_languages,
        )
        langs = [l for l in supported_languages() if l["code"] != "latex"]
    except Exception:  # noqa: BLE001 注册表缺失时回退内置选项
        langs = []
    if not langs:
        langs = list(_FALLBACK_TARGET_LANGS)
    langs.sort(key=lambda l: lang_order_key(l["chinese"]))
    disp_key = "english" if ui_lang == "en_US" else "chinese"
    # 同显示名去重（如 la/latin 均为拉丁文），保留首个代码
    opts: list[tuple[str, str]] = []
    seen: set[str] = set()
    for l in langs:
        disp = l[disp_key] or l["code"]
        if disp not in seen:
            seen.add(disp)
            opts.append((disp, l["code"]))
    return tuple(opts)


def _target_name(lang: str) -> str:
    """目标语言配置值 → 提示词中的语言名。

    旧配置值（zh_CN/en_US）与源语言共用内置映射；模型注册表语言代码
    （zh/en/ja…）取注册表中文名；注册表不可用或未知值原样透传
    （大模型可理解自然语言名或代码）。
    """
    name = _LANG_NAMES.get(lang)
    if name:
        return name
    if not _TARGET_NAME_CACHE:
        try:
            from pixocr.core.ocr.model_registry import supported_languages
            _TARGET_NAME_CACHE.update(
                {l["code"]: l["chinese"] for l in supported_languages()})
        except Exception:  # noqa: BLE001 注册表缺失时透传原始值
            pass
    return _TARGET_NAME_CACHE.get(lang, lang)


def build_messages(text: str, source_lang: str = "auto",
                   target_lang: str = "en") -> list[dict]:
    """构造翻译请求的 messages（system 规则 + 原文）。"""
    src = _LANG_NAMES.get(source_lang, "")
    tgt = _target_name(target_lang)
    rule = f"将用户文本从{src}翻译成{tgt}" if src \
        else f"自动识别用户文本的语言并翻译成{tgt}"
    system = (
        f"你是专业翻译引擎，{rule}。"
        "只输出译文本身：保留原有换行与段落格式，"
        "不要解释、不要添加引号或任何额外内容。"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": text},
    ]


def _strip_think(content: str) -> str:
    """去掉本地推理模型可能内联输出的 <think>…</think> 思考段。"""
    return _THINK_RE.sub("", content).strip()


def build_payload(model: str, text: str, source_lang: str = "auto",
                  target_lang: str = "en", thinking: bool = True) -> dict:
    """构造 /chat/completions 请求体。

    thinking=False（关闭思考）时同时附带两种禁用字段：不同模型 /
    推理引擎识别的参数不同（thinking.type=disabled 与 enable_thinking），
    服务端会忽略自己不认识的字段，全部带上以兼容各家。
    thinking=True 时不添加任何思考字段，保持请求体干净（部分严格
    校验的接口会拒绝未知参数）。
    """
    payload = {
        "model": model.strip(),
        "messages": build_messages(text, source_lang, target_lang),
        "stream": False
    }
    if not thinking:
        payload["thinking"] = {"type": "disabled"}
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    else:
        payload["thinking"] = {"type": "enabled"}
        payload["reasoning_effort"] = "high"
        payload["chat_template_kwargs"] = {"enable_thinking": True}
    return payload


def translate_text(text: str, api_url: str, api_key: str, model: str,
                   source_lang: str = "auto", target_lang: str = "en",
                   thinking: bool = True, timeout: float = TIMEOUT) -> str:
    """调用 OpenAI 兼容接口非流式翻译一段文本，返回纯译文。

    失败时抛出 TranslateError，message 为可直接展示的中文描述。
    """
    if not (text or "").strip():
        raise TranslateError("没有可翻译的内容")
    if not (api_url or "").strip() or not (model or "").strip():
        raise TranslateError("翻译服务未配置完整，请检查 API 地址与模型名称")

    payload = build_payload(model, text, source_lang, target_lang, thinking)
    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    try:
        resp = requests.post(_endpoint(api_url), headers=headers,
                             json=payload, timeout=timeout)
    except requests.exceptions.Timeout as e:
        raise TranslateError("请求超时，请检查翻译服务是否可用") from e
    except requests.exceptions.ConnectionError as e:
        raise TranslateError(f"无法连接翻译服务：{_short(e)}") from e
    except requests.exceptions.RequestException as e:
        raise TranslateError(_short(e) or type(e).__name__) from e

    if resp.status_code != 200:
        detail = ""
        try:
            detail = str(resp.json().get("error", {}).get("message", ""))
        except ValueError:
            detail = resp.text[:_MAX_DETAIL]
        suffix = f"：{_short(detail)}" if detail else ""
        raise TranslateError(f"HTTP {resp.status_code}{suffix}")

    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise TranslateError(f"响应格式异常：{e}") from e

    result = _strip_think(str(content))
    if not result:
        raise TranslateError("模型未返回译文")
    return result
