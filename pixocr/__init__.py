"""PixOCR - 桌面OCR工具（截图、贴图、翻译）主包。"""
import json
import os
import re
import sys

# 应用版本号：关于页、窗口标题等统一从这里取。
# 单一来源是 pixocr/version.json（随包分发），script/build_exe.ps1 的 -Version 参数写入它，
# 避免「改了功能却忘了改版本号」。这里只做读取，不提供写回接口。
_VERSION_FILE = "version.json"
# 兜底值故意取 0.0.0 这类显眼值：读取失败要能从关于页一眼看出来，
# 而不是静默显示一个看似正常的旧版本号。
_FALLBACK_VERSION = "0.0.0"
# 构建日期格式为 ISO 日期；旧版 version.json 没有该字段时回退空串，
# 调用方据此决定是否展示「(build ...)」后缀。
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _ensure_stdio():
    """打包为 windowed 时 sys.stdout/sys.stderr 为 None：第三方库（tqdm——
    modelscope/huggingface 下载进度、logging.StreamHandler）直接向其 write
    会抛 AttributeError，模型下载即栽在这里（命令行运行有控制台故不受影响）。
    兜底重定向到空设备，仅在流缺失时生效，不影响控制台运行。"""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except Exception:  # noqa: BLE001 兜底失败也不再雪上加霜
                pass


# 导入期执行：任何 pixocr.* 子模块（及其第三方依赖）被导入前，标准流已就绪
_ensure_stdio()


def _warn(message):
    """版本信息异常只提示不中断。GUI 打包为 windowed 时 sys.stderr 可能为 None。"""
    try:
        sys.stderr.write(f"[pixocr] {message}\n")
    except Exception:  # noqa: BLE001 提示本身失败无所谓
        pass


def _version_file_path():
    # 用 os.path.abspath 而非 Path.resolve：frozen 下 __file__ 指向包内路径，
    # 文件本身并不存在于磁盘，resolve() 无谓地做一次 realpath 反而多一份风险。
    # 与 pixocr/utils/i18n.py、pixocr/core/ocr/corrections.py 同一套写法，
    # onedir(_internal/pixocr) 与 onefile(_MEIPASS/pixocr) 都成立。
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), _VERSION_FILE)


def _read_meta():
    """读取 version.json，返回 dict；任何异常都返回空 dict。

    导入期执行，绝不抛异常——版本信息是纯展示字段，不值得为它让整个应用起不来。
    """
    path = _version_file_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
        _warn(f"version.json 顶层不是对象，回退默认值: {path}")
    except Exception:  # noqa: BLE001 文件缺失/损坏/无读权限一律兜底
        _warn(f"读取 version.json 失败，回退默认值: {path}")
    return {}


def _clean(value, pattern=None):
    """取出字符串字段并 strip；为空或（给了 pattern）不匹配时返回空串。"""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value or (pattern and not pattern.match(value)):
        return ""
    return value


_META = _read_meta()

__version__ = _clean(_META.get("version")) or _FALLBACK_VERSION
# 构建日期缺失/格式非法时为空串：关于页据此省略「(build ...)」后缀，而不是显示空括号
__build_date__ = _clean(_META.get("date"), _DATE_RE)
