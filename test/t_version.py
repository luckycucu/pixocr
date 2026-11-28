# -*- coding: utf-8 -*-
"""
版本信息来源一致性测试。

背景：版本号原先硬编码在 pixocr/__init__.py，容易「改了功能忘了升版」。
现改为单一来源 pixocr/version.json，由 script/build_exe.ps1 的 -Version 写入，
pixocr/__init__.py 只负责读取；构建日期 date 由脚本在每次打包时刷新。

本测试覆盖：
  1. version.json 存在、可解析、version 字段为合法字符串
  2. 版本号符合 主.次.修订 三段格式（与 build_exe.ps1 的校验规则一致）
  3. 构建日期符合 ISO 日期格式（与脚本写入的 yyyy-MM-dd 一致）
  4. pixocr.__version__ / __build_date__ 与 version.json 内容一致
  5. 兜底行为：文件缺失 / JSON 损坏 / 缺字段 / 非字符串 时回退且不抛异常
  6. date 缺失或格式非法时 __build_date__ 为空串（关于页据此省略 build 后缀）
  7. 导入 pixocr 不引入 PySide6（OCR 子进程 _worker_main 会在无 GUI 环境下导入包）

运行：python test/t_version.py
"""
import io
import json
import os
import re
import shutil
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

import pixocr

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1
    print(f"  ok  {name}")


VERSION_JSON = os.path.join(_ROOT, "pixocr", "version.json")

# 与 build_exe.ps1 Resolve-VersionText 的正则保持一致
VER_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.\-]+)?(\+[0-9A-Za-z.\-]+)?$")
# 与 __init__.py 的 _DATE_RE / 脚本的 Get-Date -Format yyyy-MM-dd 保持一致
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ── 1~4：正常路径 ──
with open(VERSION_JSON, "r", encoding="utf-8") as f:
    raw = json.load(f)

check("version.json 可解析", isinstance(raw, dict))
check("含 version 字段", "version" in raw)
check("version 为非空字符串", isinstance(raw["version"], str) and raw["version"].strip())
check(f"版本号 {raw['version']!r} 符合三段格式", bool(VER_RE.match(raw["version"])))
check("含 date 字段", "date" in raw)
check("date 为非空字符串", isinstance(raw["date"], str) and raw["date"].strip())
check(f"构建日期 {raw['date']!r} 符合 ISO 日期格式", bool(DATE_RE.match(raw["date"])))
check("__version__ 与 version.json 一致", pixocr.__version__ == raw["version"])
check("__version__ 已 strip", pixocr.__version__ == pixocr.__version__.strip())
check("__build_date__ 与 version.json 一致", pixocr.__build_date__ == raw["date"])

# 必须是 UTF-8 无 BOM：带 BOM 会让 ConvertFrom-Json / json.load 行为不一致
with open(VERSION_JSON, "rb") as f:
    head = f.read(3)
check("version.json 无 BOM", head != b"\xef\xbb\xbf")


# ── 5~6：兜底与日期容错（逐个破坏 version.json，用完还原） ──
_backup = VERSION_JSON + ".bak"
shutil.copy2(VERSION_JSON, _backup)
_orig_stderr = sys.stderr
sys.stderr = io.StringIO()  # 吞掉预期内的 [pixocr] 告警，保持输出干净


def _meta_with(payload):
    """按给定 dict 重写 version.json，返回 pixocr 重新解析出的元信息。"""
    with open(VERSION_JSON, "w", encoding="utf-8") as f:
        if isinstance(payload, str):
            f.write(payload)          # 故意写坏 JSON
        else:
            json.dump(payload, f)
    return pixocr._read_meta()


try:
    os.remove(VERSION_JSON)
    check("文件缺失 -> _read_meta 返回空 dict", pixocr._read_meta() == {})

    check("JSON 损坏 -> _read_meta 返回空 dict", _meta_with("{ not json") == {})

    check("顶层是数组 -> _read_meta 返回空 dict", _meta_with([1, 2]) == {})

    m = _meta_with({"ver": "9.9.9"})
    check("缺 version 字段 -> version 为空串", pixocr._clean(m.get("version")) == "")

    m = _meta_with({"version": 123, "date": "2026-01-01"})
    check("version 非字符串 -> version 为空串", pixocr._clean(m.get("version")) == "")

    m = _meta_with({"version": "1.2.3", "date": "  2026-10-10  "})
    check("date 前后空白被 strip", pixocr._clean(m.get("date"), DATE_RE) == "2026-10-10")

    m = _meta_with({"version": "1.2.3"})
    check("缺 date 字段 -> date 为空串（关于页省略 build 后缀）",
          pixocr._clean(m.get("date"), DATE_RE) == "")

    for bad in ("2026/10/10", "20261010", "26-10-10", "not a date", 20261010):
        m = _meta_with({"version": "1.2.3", "date": bad})
        check(f"非法 date {bad!r} -> 空串", pixocr._clean(m.get("date"), DATE_RE) == "")

    # 目录代替文件：open() 会抛 IsADirectoryError，须被兜底捕获
    os.remove(VERSION_JSON)
    os.mkdir(VERSION_JSON)
    check("同名目录 -> _read_meta 返回空 dict", pixocr._read_meta() == {})
    os.rmdir(VERSION_JSON)
finally:
    sys.stderr = _orig_stderr
    shutil.move(_backup, VERSION_JSON)

check("还原后仍能正常读取", pixocr._read_meta() == raw)

# 回退常量本身也应是合法版本号，避免关于页显示 0.0.0 之外的怪值
check("兜底版本号符合格式", bool(VER_RE.match(pixocr._FALLBACK_VERSION)))


# ── 7：导入包不得拖入 PySide6 ──
# OCR 子进程 _worker_main 在无 GUI 环境里导入 pixocr.core.ocr.*，
# 若 pixocr/__init__.py 引入 Qt 会让子进程白付一次 Qt 初始化成本。
check("导入 pixocr 未引入 PySide6", "PySide6" not in sys.modules)

print(f"\nOK: {PASS} checks passed")