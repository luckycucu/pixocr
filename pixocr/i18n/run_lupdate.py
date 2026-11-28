# 运行 pyside6-lupdate 扫描全部源码并更新 i18n/*.ts
import subprocess
import shutil
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def resolve_pyside6_tool(name: str) -> str:
    """定位「当前解释器所在环境」里的 pyside6 工具（lupdate/lrelease/rcc...）。

    以运行本脚本的 sys.executable 反推工具目录，而不是写死某台机器的 conda
    绝对路径，换机 / 换虚拟环境后无需改代码。两种布局都要覆盖：

    - conda：python.exe 在 <env>\\，工具在 <env>\\Scripts\\
    - venv ：python.exe 与工具同在 <env>\\Scripts\\

    两个目录都找不到时退回 PATH 查找（覆盖 pip --user 安装、Scripts 未进
    PATH 等情况）；仍然找不到则报错并打印已搜索路径，避免静默失败。
    """
    exe = f"{name}.exe" if sys.platform == "win32" else name

    searched = []
    if sys.executable:
        py_root = pathlib.Path(sys.executable).resolve().parent
        searched = [py_root / "Scripts", py_root]
        for d in searched:
            p = d / exe
            if p.is_file():
                return str(p)

    found = shutil.which(exe) or shutil.which(name)
    if found:
        return found

    where = "、".join(str(d) for d in searched) or "（sys.executable 为空）"
    raise SystemExit(
        f"未找到 {exe}\n"
        f"  当前解释器：{sys.executable or '（未知）'}\n"
        f"  已搜索目录：{where}\n"
        f"请改用装有 PySide6 的解释器运行本脚本（先 conda activate / 激活 venv），"
        f"或确认 pyside6-lupdate 已随 PySide6 安装。"
    )


LUPDATE = resolve_pyside6_tool("pyside6-lupdate")

files = [str(ROOT / "main.py")]
for d in ("ui", "core", "utils"):
    files += [str(p) for p in sorted((ROOT / d).rglob("*.py"))]

print(f"[INFO] lupdate: {LUPDATE}")
r = subprocess.run(
    [LUPDATE, *files,
     "-ts", str(ROOT / "i18n" / "zh_CN.ts"), str(ROOT / "i18n" / "en_US.ts"),
     "-no-obsolete"],
    capture_output=True, text=True, encoding="utf-8", errors="replace",
)
print(r.stdout)
print(r.stderr)
sys.exit(r.returncode)
