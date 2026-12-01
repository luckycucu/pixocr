# test/t_startup_imports.py
"""启动导入开销与主进程 ML 依赖回归测试。

实测（本机，Win + PySide6）本测试守护的两件事：

1. 【确定性主判据】导入 pixocr.ui.settings_dialog 后，sys.modules 里**不得**出现
   onnxruntime / shapely / pyclipper / upolygon —— GUI 主进程从不需要它们，
   OCR 推理延迟到识别时才发生。一旦有人把重依赖拉进设置页/引擎适配层的
   顶层导入（如 import oxocr 门面/onnxruntime），此项立即失败。

2. 【粗略哨兵】GUI 启动路径的导入耗时预算。度量在**独立子进程**里做单遍冷启动
   导入（与真实启动一致），父进程最多重跑一次以吸收刚迁移/clone 后的磁盘冷缓存
   （首跑可达 600ms+，属磁盘而非导入结构问题）。

3. 模型注册表封装（model_registry）可用：清单含默认模型、旧值映射正确。

运行：python test/t_startup_imports.py
       python test/t_startup_imports.py --child   （内部用，打印 JSON）
"""
import sys
import os
import json
import time
import subprocess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

# GUI 进程绝不该有的重依赖（numpy/PIL 由其它链路引入，不在此列）
FORBIDDEN = ("onnxruntime", "shapely", "pyclipper", "upolygon")

# 热缓存下单遍导入预算（ms）。引入 ML 依赖前实测 ~150ms，拉入 onnxruntime
# 单独就要 +74~275ms。真正的确定性守卫是上面的 sys.modules 检查。
BUDGET_IMPORT_MS = 400.0

_MARK = "<<<JSON>>>"


def _import_gui_stack():
    """复现 main.py 顶层的全部导入。"""
    import shiboken6  # noqa: F401
    from PySide6.QtCore import (QSharedMemory, QPoint, QThread, QTimer,  # noqa: F401
                                Signal, QEvent, QUrl)
    from PySide6.QtGui import QPixmap, QImage, QDesktopServices  # noqa: F401

    from pixocr.core.hotkey import (HotkeyManager, HostShortcutDispatcher,  # noqa: F401
                                  ShortcutRegistry)
    from pixocr.ui.overlay import ScreenshotOverlay  # noqa: F401
    from pixocr.core.capture import ScreenCapture  # noqa: F401
    from pixocr.core.capture.monitors import enum_monitors, bounding_box  # noqa: F401
    from pixocr.ui.styles import style  # noqa: F401
    from pixocr.ui.app_icon import app_icon  # noqa: F401
    from pixocr.ui.tray import TrayIcon  # noqa: F401
    from pixocr.ui.pin_window import PinWindow  # noqa: F401
    from pixocr.ui.settings_dialog import SettingsDialog  # noqa: F401
    from pixocr.utils.config import AppConfig  # noqa: F401
    from pixocr.utils import i18n  # noqa: F401
    from pixocr.utils.utils import save_history, trim_working_set  # noqa: F401


def run_child() -> dict:
    """单遍冷启动导入，返回度量。"""
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    t0 = time.perf_counter()
    _import_gui_stack()
    elapsed_ms = (time.perf_counter() - t0) * 1000

    out = {
        "elapsed_ms": elapsed_ms,
        "leaked": [m for m in FORBIDDEN if m in sys.modules],
        "soft": [m for m in ("numpy", "PIL") if m in sys.modules],
    }

    # 模型注册表封装可用性（纯 stdlib，不依赖任何 ML 导入）
    from pixocr.core.ocr import model_registry
    problems = []
    ids = model_registry.model_ids()
    if model_registry.DEFAULT_MODEL_ID not in ids:
        problems.append("默认模型 %s 不在注册表: %s..."
                        % (model_registry.DEFAULT_MODEL_ID, sorted(ids)[:5]))
    if model_registry.normalize_model_id("PP-OCRv6_small") != "ppocrv6_small":
        problems.append("旧配置值 PP-OCRv6_small 未映射到 ppocrv6_small")
    if model_registry.normalize_model_id("__nope__") != model_registry.DEFAULT_MODEL_ID:
        problems.append("未知模型 id 应回退默认值")
    if model_registry.normalize_model_id("") != model_registry.DEFAULT_MODEL_ID:
        problems.append("空模型 id 应回退默认值")
    out["problems"] = problems
    out["models_dir"] = str(model_registry.resolve_model_dir())
    return out


def main() -> int:
    if "--child" in sys.argv:
        print(_MARK + json.dumps(run_child()))
        return 0

    here = os.path.abspath(__file__)
    attempts = []
    result = None
    for _ in range(2):
        p = subprocess.run([sys.executable, "-X", "utf8", here, "--child"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=180)
        if p.returncode != 0:
            print(p.stdout or "")
            print(p.stderr or "")
            print("[FAIL] 子进程异常退出 code=%s" % p.returncode)
            return 1
        line = next((l for l in p.stdout.splitlines()
                     if l.startswith(_MARK)), None)
        if line is None:
            print(p.stdout or "")
            print(p.stderr or "")
            print("[FAIL] 子进程未返回度量")
            return 1
        result = json.loads(line[len(_MARK):])
        attempts.append(result["elapsed_ms"])
        if (result["elapsed_ms"] <= BUDGET_IMPORT_MS
                and not result["leaked"] and not result["problems"]):
            break

    print("[startup] 导入耗时（单遍冷启动）: %s"
          % ", ".join("%.1f ms" % a for a in attempts))
    print("[startup] 模型目录: %s" % result["models_dir"])

    failures = []

    # ---- 1. 确定性主判据：主进程不得残留 ML 重依赖 ----
    if result["leaked"]:
        failures.append("主进程被污染：%s 出现在 sys.modules"
                        "（重依赖应延迟到识别时才导入）" % ", ".join(result["leaked"]))
    else:
        print("[startup] OK: 主进程无 ML 重依赖 %s" % (FORBIDDEN,))

    if result["soft"]:
        print("[startup] 提示: 仍有 %s 在主进程（numpy 用于解析识别结果，"
              "属有意取舍）" % ", ".join(result["soft"]))

    # ---- 2. 导入耗时哨兵 ----
    best = min(attempts)
    if best > BUDGET_IMPORT_MS:
        failures.append("GUI 导入耗时 %.1f ms 超过预算 %.0f ms"
                        % (best, BUDGET_IMPORT_MS))
    else:
        print("[startup] OK: 导入耗时 %.1f ms <= %.0f ms"
              % (best, BUDGET_IMPORT_MS))

    # ---- 3. 模型清单结构 / 转出一致性 ----
    if result["problems"]:
        for pr in result["problems"]:
            failures.append(pr)
    else:
        print("[startup] OK: 模型注册表封装（model_registry）可用")

    print()
    if failures:
        for f in failures:
            print("[FAIL] %s" % f)
        return 1
    print("启动导入回归测试通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())