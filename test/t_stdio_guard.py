# -*- coding: utf-8 -*-
"""
标准流兜底（_ensure_stdio）测试。

背景：打包脚本默认 PyInstaller --windowed（无控制台），进程内
sys.stdout/sys.stderr 为 None。oxocr 下载模型委托 modelscope_hub /
huggingface_hub，二者内部的 tqdm 进度条向 sys.stderr 写进度，
None.write 即抛 AttributeError（'NoneType' object has no attribute
'write'），两个下载源全部失败 → 界面弹「下载失败」。命令行运行有
控制台故不受影响。

修复：pixocr/__init__.py 在导入期调用 _ensure_stdio()，把为 None 的
标准流兜底重定向到 os.devnull。

本测试覆盖：
  1. 流为 None 时被替换为可 write 的流（tqdm 的用法）
  2. 流已是正常流（StringIO/真实控制台流）时为无操作，不替换
  3. 正常导入 pixocr 后标准流可用（控制台运行下兜底是无感的）

运行：python test/t_stdio_guard.py
"""
import io
import os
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


_orig_stdout, _orig_stderr = sys.stdout, sys.stderr

try:
    # ── 1：流缺失（windowed 打包场景）→ 重定向到 devnull 且可写 ──
    sys.stdout = sys.stderr = None
    pixocr._ensure_stdio()
    check("stdout 为 None -> 被替换", sys.stdout is not None)
    check("stderr 为 None -> 被替换", sys.stderr is not None)
    check("替换后的 stdout 可 write", sys.stdout.write("x") is not None)
    check("替换后的 stderr 可 write", sys.stderr.write("x") is not None)

    # ── 2：流已是正常对象 → 无操作（不得替换） ──
    fake_out, fake_err = io.StringIO(), io.StringIO()
    sys.stdout, sys.stderr = fake_out, fake_err
    pixocr._ensure_stdio()
    check("stdout 为 StringIO -> 保持原对象", sys.stdout is fake_out)
    check("stderr 为 StringIO -> 保持原对象", sys.stderr is fake_err)

    # ── 3：正常导入路径下兜底无感 ──
    check("导入 pixocr 后 stdout 可用", sys.stdout is not None)
    check("导入 pixocr 后 stderr 可用", sys.stderr is not None)
finally:
    sys.stdout, sys.stderr = _orig_stdout, _orig_stderr

check("还原后仍可正常 write", sys.stderr.write("") is not None)

print(f"\nOK: {PASS} checks passed")
