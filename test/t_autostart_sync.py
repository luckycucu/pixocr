# test/t_autostart_sync.py
"""开机自启接管回归测试：AppConfig.sync_autostart()。

背景：注册表里的开机自启命令是「用户勾选那一刻」的 sys.executable +
脚本路径拼成的。便携版更新（换目录/换文件名）或仓库、venv 搬迁后，该项
仍指向旧路径——开机要么拉起旧版本，要么因文件已不存在而静默失效。

策略为**以最新为准，只接管不误删**：已开启时若注册表指向的路径与当前
程序不一致，就接管到当前路径；已关闭时保持原样，绝不删除注册表条目
（打包版与源码版共用同一份 config.json，删除会误伤另一份安装）。

本测试覆盖：
  1. 纯函数：normalize_command 的大小写/斜杠/引号/空白归一化
  2. 纯函数：build_autostart_command 的 frozen / 非 frozen 两个分支
  3. 集成：注册表项缺失 → 补写为当前路径
  4. 集成：指向旧路径 → 接管为当前路径（便携版更新场景）
  5. 集成：已指向当前路径 → 幂等，不重复写入
  6. 集成：autostart=False → 保持原样，不删除注册表条目
  7. 集成：写入失败（抛异常 / 被拒两种）→ 返回 False 不抛异常
  8. 集成：OCR 子进程跳过校验，绝不写注册表

集成用例会**真实读写** HKCU\\...\\Run\\PixOCR，测试前后完整备份/还原现场。

运行：python test/t_autostart_sync.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

import winreg

from pixocr.utils.config import AppConfig
from pixocr.utils.utils import (
    _AUTOSTART_APP_NAME,
    _AUTOSTART_KEY_PATH,
    build_autostart_command,
    get_autostart_command,
    normalize_command,
    set_autostart,
)

# 模拟便携版旧版本所在位置（目录已不存在）
_OLD_CMD = r'"E:\pixocr_old\dist\pixocr-win-x64\PixOCR.exe"'


class _Registry:
    """直接写注册表的测试替身，绕过 build_autostart_command 直接指定命令串"""

    @staticmethod
    def write(cmd: str):
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _AUTOSTART_KEY_PATH, 0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(
                key, _AUTOSTART_APP_NAME, 0, winreg.REG_SZ, cmd)

    @staticmethod
    def remove():
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _AUTOSTART_KEY_PATH, 0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.DeleteValue(key, _AUTOSTART_APP_NAME)
        except FileNotFoundError:
            pass


def check_normalize():
    assert normalize_command(None) == ""
    assert normalize_command("") == ""
    # 大小写 / 正反斜杠差异视为同一条命令，不应触发无意义重写
    a = r'"C:\Program Files\PixOCR\PixOCR.exe"'
    assert normalize_command(a) == normalize_command(
        r'"c:\program files\pixocr\pixocr.exe"')
    assert normalize_command(a) == normalize_command(
        r'"C:/Program Files/PixOCR/PixOCR.exe"')
    # 带引号与不带引号的同一路径等价
    assert normalize_command(a) == normalize_command(
        r"C:\Program Files\PixOCR\PixOCR.exe")
    # 多余空白被吸收
    assert normalize_command(a) == normalize_command(
        '  "C:\\Program Files\\PixOCR\\PixOCR.exe"   ')
    # 末尾反斜杠被 normpath 吸收
    assert normalize_command(r'"C:\dir\"') == normalize_command(r'"C:\dir"')
    # 真正不同的路径必须判为不等（便携版换目录 → 必须触发接管）
    assert normalize_command(a) != normalize_command(_OLD_CMD)
    assert normalize_command(r'"C:\a\python.exe" "C:\a\main.py"') != \
        normalize_command(r'"C:\a\python.exe" "C:\b\main.py"')
    print("[ok] normalize_command 归一化")


def check_build_command():
    expected = f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'
    frozen = getattr(sys, "frozen", False)
    try:
        sys.frozen = False
        assert build_autostart_command() == expected, build_autostart_command()
        sys.frozen = True
        assert build_autostart_command() == f'"{sys.executable}"'
    finally:
        if frozen:
            sys.frozen = True
        else:
            del sys.frozen
    print("[ok] build_autostart_command 两个分支")


def main() -> int:
    if sys.platform != "win32":
        print("[skip] 非 Windows 平台，跳过")
        return 0

    check_normalize()
    check_build_command()

    # 备份现场
    cfg = AppConfig()
    original_cmd = get_autostart_command()
    had_autostart_key = "autostart" in cfg._data
    original_cfg = cfg.get("autostart")

    try:
        # --- 3. 注册表项缺失 → 补写 ---
        cfg.autostart = True
        _Registry.remove()
        assert cfg.sync_autostart() is True, "缺失的注册表项应被补写"
        assert get_autostart_command() == build_autostart_command()

        # --- 5. 已指向当前路径 → 幂等，不重复写入 ---
        assert cfg.sync_autostart() is False, "已一致时不应重复写入"
        assert get_autostart_command() == build_autostart_command()
        print("[ok] 补写与幂等")

        # --- 4. 指向旧路径 → 接管为当前路径（便携版更新场景） ---
        _Registry.write(_OLD_CMD)
        assert cfg.sync_autostart() is True, "旧路径应被接管为当前版本"
        assert get_autostart_command() == build_autostart_command()

        # 仅大小写/斜杠不同不应触发接管
        _Registry.write(build_autostart_command().replace("\\", "/").lower())
        assert cfg.sync_autostart() is False, "仅大小写/斜杠差异不应触发接管"
        assert get_autostart_command() != build_autostart_command(), \
            "未被接管时不应改写条目"
        print("[ok] 便携版更新接管 + 等价路径不误改写")

        # --- 6. autostart=False → 保持原样，不删除 ---
        cfg.autostart = False
        _Registry.write(_OLD_CMD)
        assert cfg.sync_autostart() is False
        assert get_autostart_command() == _OLD_CMD, "关闭态不应删除/改写条目"
        print("[ok] 关闭态保持原样（不误删其它安装的条目）")

        # --- 7. 写入失败不得抛出异常（容错核心用例） ---
        import pixocr.utils.config as cfg_mod
        import pixocr.utils.utils as utils_mod

        real_set_autostart = utils_mod.set_autostart

        def boom(enable):
            raise OSError("模拟注册表被占用/无权限")

        cfg.autostart = True
        _Registry.remove()
        cfg_mod.set_autostart = boom
        try:
            assert cfg.sync_autostart() is False, "写入失败应返回 False"
        finally:
            cfg_mod.set_autostart = real_set_autostart

        # 7b. 更贴近真实：set_autostart 内部吞掉异常并返回 False
        real_setvalue = winreg.SetValueEx

        def deny_setvalue(*a, **kw):
            raise PermissionError("模拟无权限写入 Run 键")

        utils_mod.winreg.SetValueEx = deny_setvalue
        try:
            assert cfg.sync_autostart() is False, "写入失败应返回 False"
        finally:
            utils_mod.winreg.SetValueEx = real_setvalue
        assert get_autostart_command() is None, "写入失败不应留下半成品条目"
        print("[ok] 写入失败容错（不抛异常，不阻断启动）")

        # --- 8. OCR 子进程必须跳过，绝不写注册表 ---
        sys.argv.append("--ocr-worker")
        try:
            assert cfg.sync_autostart() is False, "OCR 子进程应跳过校验"
            assert get_autostart_command() is None, "OCR 子进程不应写注册表"
        finally:
            sys.argv.remove("--ocr-worker")
        print("[ok] OCR 子进程跳过校验")
    finally:
        # 还原现场：注册表与 config.json 都恢复原状
        _Registry.remove()
        if original_cmd is not None:
            _Registry.write(original_cmd)
        if had_autostart_key:
            cfg.set("autostart", original_cfg)
        else:
            cfg.reset(["autostart"])

    print("[pass] 开机自启接管全部用例通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())