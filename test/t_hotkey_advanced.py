# test/t_hotkey_advanced.py
"""回归验证：全局热键「高级模式」（Win32 RegisterHotKey 系统热键）。

真机测试（需要 windows 平台插件：合成按键 + 接收 WM_HOTKEY），验证点：
1. spec_to_hotkey_args：vk 规范 → 系统热键 (mods, vk) 的映射与「不适用」判定
   （空快捷键 / 纯修饰键 / 无修饰键的普通字符键不注册，避免抢占正常输入）；
2. 配置默认开启高级模式（hotkey/advanced=True）；
3. 高级模式：注册后合成按键 → 触发对应信号（系统热键路径生效）；
4. 快捷键被占用（注册失败）→ 该项自动回退到低级键盘监听：
   既发 registration_changed，按键仍能通过回退路径触发（不静默失效）；
5. set_suspended(True) → 注销系统热键（录制快捷键时按键须让给设置面板），
   恢复后重新注册仍生效；
6. 关闭高级模式 → 走低级键盘钩子且释放系统热键（测试线程可重新注册同一组合）。
"""
import ctypes
import os
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 本测试依赖真实 Windows 消息循环（WM_HOTKEY / 键盘钩子），不能用 offscreen
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
user32.MapVirtualKeyW.restype = ctypes.c_uint
user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_uint,
                               ctypes.c_ulong]
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_uint,
                                  ctypes.c_uint]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL

KEY_UP = 0x2
KEY_EXT = 0x1

# 测试用组合键：Ctrl+Alt+Shift+F15（冷门组合，不与真实使用冲突）
VK_F15 = 126
VK_CTRL, VK_ALT, VK_SHIFT = 17, 18, 16
COMBO = {"display": "Ctrl+Alt+Shift+F15", "vk": [VK_CTRL, VK_ALT, VK_SHIFT, VK_F15]}
WIN_MODS = 0x0002 | 0x0001 | 0x0004  # CONTROL|ALT|SHIFT


def send(vk, flags=0):
    user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), flags, 0)


def press_combo(spec):
    """合成一次完整按下/松开（含修饰键）；先等回退钩子线程就绪"""
    QTest.qWait(200)
    vks = spec["vk"]
    for vk in vks[:-1]:
        send(vk, 0)
    send(vks[-1], KEY_EXT)
    QTest.qWait(120)
    send(vks[-1], KEY_EXT | KEY_UP)
    for vk in reversed(vks[:-1]):
        send(vk, KEY_UP)
    QTest.qWait(250)


def main() -> int:
    app = QApplication(sys.argv)
    from pixocr.core.hotkey import HotkeyManager, spec_to_hotkey_args, win32_supported
    from pixocr.utils.config import AppConfig

    problems = []

    # ── 1. 规范 → 系统热键参数映射 ──
    cases = (
        ({"display": "F1", "vk": [112]}, (0, 112)),                    # 功能键可裸注册
        ({"display": "Ctrl+Alt+A", "vk": [17, 18, 65]}, (3, 65)),      # Ctrl|Alt
        ({"display": "Ctrl+Shift+S", "vk": [17, 16, 83]}, (6, 83)),    # Ctrl|Shift
        ({"display": "Win+Shift+S", "vk": [91, 16, 83]}, (12, 83)),    # Win|Shift
        ({"display": "PrtSc", "vk": [44]}, (0, 44)),                   # 系统键可裸注册
        ({"display": "", "vk": []}, None),                             # 空快捷键
        ({"display": "Alt", "vk": [18]}, None),                        # 纯修饰键
        ({"display": "A", "vk": [65]}, None),                          # 裸字符键：不抢占
        ({"display": "1", "vk": [49]}, None),                          # 裸数字键：不抢占
    )
    for spec, expected in cases:
        got = spec_to_hotkey_args(spec)
        if got != expected:
            problems.append(
                f"spec_to_hotkey_args({spec}) = {got}，期望 {expected}")

    # ── 2. 配置默认值 ──
    cfg = AppConfig()
    cfg.reset(["hotkey/advanced"])
    if not cfg.hotkey_advanced:
        problems.append("hotkey/advanced 默认值应为 True（默认高级模式）")
    if not win32_supported():
        print("跳过：本机不支持 Win32 系统热键")
        return 0

    events = []

    def make_manager(**kw):
        hm = HotkeyManager(advanced=kw.get("advanced", True))
        hm.screenshot_triggered.connect(lambda: events.append("shot"))
        hm.fullscreen_triggered.connect(lambda: events.append("full"))
        hm.ocr_triggered.connect(lambda: events.append("ocr"))
        hm.registration_changed.connect(
            lambda slots: events.append(("reg", tuple(slots))))
        return hm

    # ── 3. 高级模式：系统热键生效 ──
    hm = make_manager()
    hm.update_hotkeys(dict(COMBO), {"display": "", "vk": []},
                      {"display": "", "vk": []})
    if hm.fallback_slots:
        problems.append(f"F15 组合注册失败（可能被占用）：{hm.fallback_slots}")
    events.clear()
    press_combo(COMBO)
    if events != ["shot"]:
        problems.append(f"高级模式未通过系统热键触发，收到 {events}")

    # ── 4. 被占用 → 回退键盘监听且不静默失效 ──
    # 两个槽位用同一组合：后者注册失败（系统热键被本程序自己占用，
    # 与其它程序占用的失败路径一致），应回退到 pynput 钩子监听。
    hm.update_hotkeys(dict(COMBO), dict(COMBO), {"display": "", "vk": []})
    if hm.fallback_slots != ["fullscreen"]:
        problems.append(
            f"重复快捷键应把后注册项回退，实际 fallback={hm.fallback_slots}")
    if ("reg", ("fullscreen",)) not in events:
        problems.append(f"未收到 registration_changed 信号：{events}")
    events.clear()
    press_combo(COMBO)
    if "shot" not in events:
        problems.append(f"回退后系统热键槽位失效：{events}")
    if "full" not in events:
        problems.append(f"被占用项未通过回退监听触发（静默失效）：{events}")

    # ── 5. 挂起即注销（把按键让给其它窗口） ──
    hm.set_suspended(True)
    events.clear()
    press_combo(COMBO)
    hooked = [e for e in events if e == "shot"]
    if hooked:
        problems.append("挂起期间系统热键仍触发（应注销，便于录制快捷键）")
    # 挂起时回退监听同步停用
    if events:
        problems.append(f"挂起期间仍有触发事件：{events}")
    # 注销后测试线程可直接接管该组合键
    if not user32.RegisterHotKey(None, 900, WIN_MODS, VK_F15):
        problems.append("挂起后未释放系统热键（测试线程注册失败）")
    else:
        user32.UnregisterHotKey(None, 900)
    hm.set_suspended(False)
    events.clear()
    press_combo(COMBO)
    if "shot" not in events:
        problems.append(f"恢复挂起后系统热键未重新注册：{events}")

    # ── 6. 关闭高级模式 → 低级钩子 + 释放系统热键 ──
    hm.set_advanced(False)
    if hm.advanced:
        problems.append("set_advanced(False) 后 advanced 仍为 True")
    if not user32.RegisterHotKey(None, 901, WIN_MODS, VK_F15):
        problems.append("切到基础模式后未释放系统热键")
    else:
        user32.UnregisterHotKey(None, 901)
    events.clear()
    press_combo(COMBO)
    if "shot" not in events:
        problems.append(f"基础模式低级钩子未触发：{events}")
    # 回到低级钩子后，registration_changed 应清空
    if hm.fallback_slots:
        problems.append(f"基础模式不应有回退项：{hm.fallback_slots}")

    hm.stop()
    if problems:
        print("❌ 失败：")
        for p in problems:
            print("  -", p)
        return 1
    print("✅ 高级模式（系统热键）/ 回退监听 / 挂起注销 全部验证通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
