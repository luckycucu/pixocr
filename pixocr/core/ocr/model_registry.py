# pixocr/core/ocr/model_registry.py
"""oxocr 模型注册表轻量封装（纯 stdlib 路径，供设置页与配置校验使用）。

只导入 oxocr.registry（不触发 numpy / onnxruntime），提供：
- ensure_default_model_dir：启用模型目录（写 OXOCR_MODEL_DIR 环境变量，
  应用内配置 > 外部环境变量 > 默认目录），应用启动时调用；不做旧目录迁移
- default_model_dir：默认模型目录（源码运行 <项目根>/models，打包后 <exe>/models)
- set_model_dir：切换模型目录（设置页修改/重置，立即生效无需重启）
- migrate_legacy_models：旧目录 ~/.oxocr/models 的已下载模型一次性迁移，
  仅在设置页切换模型目录时调用
- copy_model_files：模型文件复制（跳过已有与 .cache 等元数据，原子写入，
  按文件回报进度）
- normalize_model_id：配置值校验/旧值映射（旧版 PP-OCRv6_* → oxocr id）
- list_model_infos：模型清单（含安装状态），供「OCR模型」设置页卡片
- get_model_detail：单模型详情（体积/许可证/星级等，来自 ModelSpec）
- download_model：下载（QThread 中调用，progress 按文件级回报）
- resolve_model_dir：模型存储目录（由 OXOCR_MODEL_DIR 决定，未设置时
  回退 oxocr 默认 ~/.oxocr/models）
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Callable

__all__ = [
    "DEFAULT_MODEL_ID",
    "normalize_model_id",
    "model_ids",
    "list_model_infos",
    "get_model_detail",
    "supported_languages",
    "LANG_PRIORITY",
    "lang_order_key",
    "model_files",
    "model_paths",
    "default_model_dir",
    "ensure_default_model_dir",
    "set_model_dir",
    "migrate_legacy_models",
    "copy_model_files",
    "resolve_model_dir",
    "download_model",
    "delete_model",
    "installed_names",
    "is_installed",
    "is_latex_model",
]

DEFAULT_MODEL_ID = "ppocrv6_small"

# 常用语言置顶顺序（注册表中文语言名）：语言清单 / 筛选排序共用基准。
# 拉丁文置于英文前（拉丁模型实际覆盖英文等大量西方文字）；德/意/西/越
# 为常用语种，紧随俄罗斯文之后。
# 「LaTeX」为公式识别伪语言，是否参与排序由调用方决定（如筛选置顶、
# 翻译目标语言排除）。
LANG_PRIORITY = ("简体中文", "繁体中文", "拉丁文", "英文", "日文", "韩文",
                 "法文", "泰文", "俄罗斯文", "德文", "意大利文", "西班牙文",
                 "越南文", "高棉文")

# 语言清单缓存（注册表为静态数据，进程内不变；失败不缓存以便重试）
_LANG_CACHE: list[dict] | None = None

# 旧版本（XPin 1.x）配置值 → oxocr 模型 id
_LEGACY_ALIASES = {
    "PP-OCRv6_small": "ppocrv6_small",
    "PP-OCRv6_tiny": "ppocrv6_tiny",
    "PP-OCRv6_medium": "ppocrv6_medium",
}


def lang_order_key(disp: str) -> tuple:
    """语言排序键：常用语言按置顶顺序（LANG_PRIORITY），其余按显示名。"""
    try:
        return (0, LANG_PRIORITY.index(disp), "")
    except ValueError:
        return (1, 0, disp)


def supported_languages() -> list[dict]:
    """注册表全部模型支持的语言（代码去重，结果缓存）。

    返回字典列表：{"code": 语言代码, "chinese": 中文名, "english": 英文名}；
    同一代码的中英名以首次出现的模型为准。注册表不可用时返回空列表。
    供翻译目标语言下拉与 OCR 模型页语言筛选共用。
    """
    global _LANG_CACHE
    if _LANG_CACHE is not None:
        return _LANG_CACHE
    langs: dict[str, dict[str, str]] = {}
    try:
        from oxocr.registry.registry import list_models, resolve_spec

        models = list(list_models())
    except Exception:  # noqa: BLE001 注册表缺失/异常时不缓存，下次调用重试
        models = []
    for m in models:
        try:
            spec = resolve_spec(m.name)
        except Exception:  # noqa: BLE001 单个模型详情缺失不阻断清单
            continue
        zh = tuple(spec.languages_chinese)
        en = tuple(spec.languages_english)
        for i, code in enumerate(m.languages):
            code = str(code)
            if code not in langs:
                langs[code] = {
                    "code": code,
                    "chinese": str(zh[i]) if i < len(zh) else code,
                    "english": str(en[i]) if i < len(en) else code,
                }
    if langs:
        _LANG_CACHE = list(langs.values())
        return _LANG_CACHE
    return []


def normalize_model_id(val: Any) -> str:
    """配置中的模型 id 规范化：旧值映射、未知 id 回退默认值。"""
    val = str(val or "").strip()
    val = _LEGACY_ALIASES.get(val, val)
    if val and val in model_ids():
        return val
    return DEFAULT_MODEL_ID


def model_ids() -> set[str]:
    """注册表中的全部模型 id（含注册表扫描，纯 stdlib）。"""
    from oxocr.registry.registry import list_models

    return {m.name for m in list_models()}


def list_model_infos(*, family: str | None = None,
                     installed_only: bool = False) -> list[dict]:
    """模型清单（字典列表，字段见 oxocr ModelInfo），供 UI 卡片构建。"""
    from oxocr.registry.registry import list_models

    infos = list_models(family=family, installed_only=installed_only)
    return [
        {
            "name": m.name,
            "family": m.family,
            "languages": tuple(m.languages),
            "installed": m.installed,
            "downloadable": m.downloadable,
            "paths": dict(m.paths),
        }
        for m in infos
    ]


def get_model_detail(name: str) -> dict:
    """单模型详情（体积/许可证/语言/星级等，来自 ModelSpec）。"""
    from oxocr.registry.registry import resolve_spec

    spec = resolve_spec(name)
    return {
        "name": spec.name,
        "family": spec.family,
        "model_type": spec.model_type,
        "languages": tuple(spec.languages),
        "languages_chinese": tuple(spec.languages_chinese),
        "languages_english": tuple(spec.languages_english),
        "size_bytes": int(spec.size_bytes),
        "star_rating": int(spec.star_rating),
        "license": spec.license,
        "commercial_use": spec.commercial_use,
        "release_date": spec.release_date.isoformat() if spec.release_date else "",
        # 作者/日期的原始值与当前值分列（current_* 为空时库语义回退 raw_*）
        "author": spec.author,
        "author_country": spec.author_country or "",
        "raw_author": spec.raw_author,
        "raw_author_country": spec.raw_author_country or "",
        "raw_release_date": (spec.raw_release_date.isoformat()
                             if spec.raw_release_date else ""),
        "current_author": spec.current_author or "",
        "current_author_country": spec.current_author_country or "",
        "current_release_date": (spec.current_release_date.isoformat()
                                 if spec.current_release_date else ""),
        "model_architecture": dict(spec.model_architecture),
        "modelscope_repo": spec.modelscope_repo or "",
        "huggingface_repo": spec.huggingface_repo or "",
        "requires": tuple(spec.requires),
        "capabilities": {
            "detection": spec.capabilities.detection,
            "recognition": spec.capabilities.recognition,
            "angle_classification": spec.capabilities.angle_classification,
        },
    }


def model_files(name: str) -> tuple[str, ...]:
    """模型包含的全部文件相对路径（用于下载进度展示：第 n/N 个文件）。"""
    from oxocr.registry.registry import resolve_spec

    return tuple(f.filename for f in resolve_spec(name).files)


def resolve_model_dir() -> Path:
    """当前生效的模型存储目录（OXOCR_MODEL_DIR > ~/.oxocr/models）。

    应用启动时由 ensure_default_model_dir 写入环境变量，此处读到的是
    默认模型目录（<项目根>/models 或打包后 <exe>/models）。
    """
    from oxocr.registry.registry import resolve_model_dir as _resolve

    return _resolve()


def download_model(name: str, *,
                   progress: Callable[[str, int, int], None] | None = None,
                   source: str | None = None,
                   force: bool = False) -> dict[str, Path]:
    """下载模型（阻塞，需在工作线程调用），返回 role → 本地路径。

    progress(filename, done_bytes, total_bytes) 每个文件回调两次
    （开始/结束）；已存在的文件跳过，force=True 强制重下。
    """
    from oxocr.registry.download import download_model as _download

    return _download(name, progress=progress, source=source, force=force)


def installed_names() -> set[str]:
    """已安装（所需文件齐备）的模型 id 集合。"""
    return {m["name"] for m in list_model_infos() if m["installed"]}


def is_installed(name: str) -> bool:
    return name in installed_names()


def is_latex_model(name: str) -> bool:
    """是否为公式识别模型（语言清单含 latex 伪语言，如 pix2text-mfr）。

    注册表为静态数据，resolve_spec 失败（未知 id）按非公式模型处理。
    """
    try:
        from oxocr.registry.registry import resolve_spec

        return "latex" in tuple(resolve_spec(name).languages)
    except Exception:  # noqa: BLE001 注册表缺失/未知模型 id
        return False


def model_paths(name: str) -> tuple[Path, ...]:
    """模型的全部文件绝对路径（含未下载的，供删除前统计体积/删除时定位）。"""
    from oxocr.registry.registry import resolve_spec, resolve_model_dir as _dir

    model_dir = _dir()
    return tuple(model_dir / f.filename for f in resolve_spec(name).files)


def delete_model(name: str) -> int:
    """删除已下载模型的独有文件（按注册表文件清单，仅限模型目录内）。

    与其他模型共享的文件不删除（如 18 个 PP-OCR 模型共用的 cls 权重、
    indra 家族共用的 det/meta），否则会连带把其他已安装模型变成缺文件。
    独有文件删除后自底向上清理空目录。
    返回实际删除的文件数；缺失文件跳过。
    """
    from oxocr.registry.registry import (
        list_models, resolve_model_dir as _dir, resolve_spec,
    )

    spec = resolve_spec(name)
    model_dir = _dir()

    # 其他模型引用的全部文件（含其默认参数下的动态 cls/det 变体）→ 共享保留
    shared: set[str] = set()
    for m in list_models():
        if m.name == name:
            continue
        other = resolve_spec(m.name)
        shared.update(f.filename for f in other.files)
        for get_variant in _dynamic_file_getters():
            try:
                shared.add(get_variant(other, other.defaults).filename)
            except Exception:  # noqa: BLE001 无该变体的家族跳过
                pass

    removed = 0
    dirs: set[Path] = set()
    for f in spec.files:
        if f.filename in shared:
            continue
        path = model_dir / f.filename
        if path.is_file():
            path.unlink()
            removed += 1
            dirs.add(path.parent)
    # 自底向上清理因删除而变空的子目录（不外溢到 model_dir 本身）
    for d in sorted((p for p in dirs if p != model_dir),
                    key=lambda p: len(p.parts), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass
    return removed


def _dynamic_file_getters() -> tuple:
    """动态 cls/det 权重选择器（按 params 切换变体的家族才有，缺失则忽略）。"""
    getters = []
    try:
        from oxocr.models.rapid_ocr.specs import cls_file_for
        getters.append(cls_file_for)
    except ImportError:  # noqa: BLE001 精简包可能裁掉该家族
        pass
    try:
        from oxocr.models.duguang_ocr.specs import det_file_for
        getters.append(det_file_for)
    except ImportError:  # noqa: BLE001 精简包可能裁掉该家族
        pass
    return tuple(getters)


def default_model_dir() -> Path:
    """默认模型目录：打包(PyInstaller)后 <exe>/models，源码运行 <项目根>/models。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "models"
    return Path(__file__).resolve().parents[3] / "models"


# 一次性迁移标记（写在默认模型目录根）：全部复制完成后才落盘，
# 中断后下次启动续传；其后旧目录里被手动放置/删除的文件不再跟随
_MIGRATE_MARKER = ".models-migrated"

# ensure_default_model_dir 进程内只实际执行一次（并发安全由锁保证）
_ENSURE_LOCK = threading.Lock()
_ensured = False


def ensure_default_model_dir(configured: str | Path | None = None) -> Path:
    """启用模型目录并写回环境变量（幂等，可在任意时机调用）。

    目录优先级：应用内配置（设置页修改，configured 参数）> 外部
    OXOCR_MODEL_DIR 环境变量 > default_model_dir()。oxocr 每次解析
    模型目录都读该环境变量，下载/安装状态/删除/设置页展示全链路生效。

    启动时只启用目录，**不**从旧目录 ~/.oxocr/models 迁移模型——旧目录
    里的模型可能远超发布所需，默认打开就整目录复制会污染安装目录。
    迁移只在设置页切换模型目录时由 migrate_legacy_models 显式触发。
    """
    global _ensured
    with _ENSURE_LOCK:
        if _ensured:
            return Path(os.environ.get("OXOCR_MODEL_DIR")
                        or default_model_dir())
        _ensured = True
        val = str(configured or "").strip()
        if val:
            return set_model_dir(val)
        if os.environ.get("OXOCR_MODEL_DIR"):
            return Path(os.environ["OXOCR_MODEL_DIR"])
        target = default_model_dir()
        os.environ["OXOCR_MODEL_DIR"] = str(target)
        return target


def set_model_dir(path: str | Path) -> Path:
    """切换模型目录（设置页修改/重置时调用）：写入环境变量立即生效。

    oxocr 每次解析都读环境变量，进程内无需重启；空值回退默认目录。
    """
    val = str(path or "").strip()
    target = Path(val) if val else default_model_dir()
    os.environ["OXOCR_MODEL_DIR"] = str(target)
    return target


# 不进新目录的元数据：HF 缓存（.cache/huggingface/... 的 .metadata）、
# .gitignore、下载中断残留的 .part 等。模型目录本身是"纯权重"语义，
# 复制/迁移时一律跳过以「.」开头的路径段与 .part 文件。
def _is_metadata_rel(rel: Path) -> bool:
    if rel.suffix == ".part":
        return True
    return any(part.startswith(".") for part in rel.parts)


def copy_model_files(src: str | Path, target: str | Path,
                     *, progress: Callable[[int, int], None] | None = None
                     ) -> int:
    """把 src 模型目录的模型文件复制到 target（目标已有文件跳过）。

    跳过 .cache 等元数据（见 _is_metadata_rel）；保持相对子目录结构；
    先写临时文件再原子改名，避免半截文件被安装状态检查误判为已安装。
    progress(done, total) 按文件数回报。
    返回实际复制的文件数；src 不存在时返回 0。
    """
    src, target = Path(src), Path(target)
    if not src.is_dir() or src.resolve() == target.resolve():
        return 0
    files = [f for f in src.rglob("*")
             if f.is_file() and not _is_metadata_rel(f.relative_to(src))]
    total = len(files)
    copied = 0
    for i, f in enumerate(files):
        if progress is not None:
            progress(i, total)
        dst = target / f.relative_to(src)
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".part")
        shutil.copy2(f, tmp)
        os.replace(tmp, dst)
        copied += 1
    if progress is not None:
        progress(total, total)
    return copied


def migrate_legacy_models(target: str | Path, *,
                          progress: Callable[[int, int], None] | None = None
                          ) -> int:
    """把旧默认模型目录（~/.oxocr/models）的已下载模型一次性复制到 target。

    只在设置页「切换模型目录」时调用（启动不再自动迁移）：旧目录是
    XPin 1.x 的模型位置，用户主动换目录时顺带把那里的模型补齐到新目录，
    避免换目录后还要重新下载。缺啥补啥、可中断续传；全部成功才写
    .models-migrated 标记，此后再切换不再重复复制。
    返回实际复制的文件数；旧目录不存在/与目标同目录/已迁移过时返回 0。
    """
    legacy_root = os.environ.get("OXOCR_CACHE_DIR") or str(Path.home() / ".oxocr")
    src = Path(legacy_root) / "models"
    target = Path(target)
    if not src.is_dir() or src.resolve() == target.resolve():
        return 0
    if (target / _MIGRATE_MARKER).exists():
        return 0
    copied = copy_model_files(src, target, progress=progress)
    target.mkdir(parents=True, exist_ok=True)
    (target / _MIGRATE_MARKER).write_text("", encoding="utf-8")
    return copied
