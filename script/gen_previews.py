# script/gen_previews.py
"""生成 README「界面预览」两张图（离屏渲染真实 UI，覆盖旧产物）。

渲染方式与 test/ 回归测试一致：windows 平台 + WA_DontShowOnScreen
（窗口不上屏，无闪现），widget.grab() 截取设备像素级 PNG（含圆角、
阴影与透明边缘）。

产物（覆盖写入）：
- docs/images/ocr-history.png         OCR 工具窗口 + 右侧识别历史
- docs/images/settings-ocr-model.png  设置 → OCR模型

说明：
- 配置读写重定向到临时目录，不触碰真实 ~/.pixocr/config.json；
- OCR 识别线程以 FakeWorker 替换（同 test_ocr_window_reuse），不加载
  真实引擎，识别结果经 worker.ok 信号注入（编辑区/耗时/历史写入与
  真实链路一致）；识别历史写入临时目录；
- OCR模型页模拟应用启动流程（ensure_default_model_dir 启用默认模型
  目录 <项目根>/models），但一次性迁移跳过（不搬运真实模型文件、
  不创建目录）；安装状态调整为「仅默认模型已下载」的典型初始态：
  第一张卡片即可同时看到「使用中」徽标与「下载/删除」按钮两种状态；
- 重复运行安全（幂等，直接覆盖产物）。

用法：pixocr 环境的 python 直接运行本脚本即可（不写死解释器路径）。
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# windows 平台才有真实字体（offscreen 无字体，文本渲染为空白）
os.environ.setdefault("QT_QPA_PLATFORM", "windows")

from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv[:1])

from pixocr.utils import i18n
from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style

# 配置重定向到临时目录，避免污染真实 ~/.pixocr/config.json
AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_preview_cfg_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

i18n.install("zh_CN")
style.set_active("light")

OUT_DIR = os.path.join(ROOT, "docs", "images")


def settle(rounds: int = 3):
    """让布局/QSS/绘制完成（离屏窗口不进真实事件循环，手动驱动）。"""
    for _ in range(rounds):
        app.processEvents()


def grab_save(widget, path: str):
    pm = widget.grab()
    pm.save(path)
    print(f"saved: {os.path.relpath(path, ROOT)}  ({pm.width()}x{pm.height()})")


# ═══════════════════════════════════════════════════
# 图 1：OCR 工具窗口 + 右侧识别历史
# ═══════════════════════════════════════════════════
def gen_ocr_history() -> None:
    import pixocr.ui.ocr_dialog as m
    from pixocr.ui.ocr_dialog import OcrToolWindow

    # 识别线程替换为空转线程（不加载真实 OCR 引擎）
    class FakeWorker(QThread):
        ok = Signal(object)
        err = Signal(str)

        def __init__(self, image, params=None, force_pad=False, parent=None):
            super().__init__(parent)

        def run(self):
            pass

    m.OcrWorker = FakeWorker

    from oxocr.config import OcrConfig
    from oxocr.types import Box, Document, Elapse, OcrResult, TextBlock, TextItem

    def make_result(text: str) -> OcrResult:
        """构造最小可用的识别结果（与真实 OcrResult 字段一致）。"""
        block = TextBlock(kind="paragraph", lines=[], text=text)
        item = TextItem(text=text, score=0.9, box=Box.from_rect(0, 0, 1, 1))
        return OcrResult(items=[item],
                         document=Document(size=(1, 1), blocks=[block]),
                         image_size=(1, 1), model="fake",
                         elapse=Elapse(total=0.42), config=OcrConfig())

    cfg = AppConfig()
    cfg.language = "zh_CN"
    cfg.theme = "light"
    cfg.ocr_history_dir = tempfile.mkdtemp(prefix="pixocr_preview_hist_")

    # 被"识别"的原图（预览中不可见，占位即可）
    pm = QPixmap(480, 320)
    pm.fill(QColor("#FFFFFF"))

    win = OcrToolWindow(pm, config=cfg)
    win.setAttribute(Qt.WA_DontShowOnScreen, True)

    # 注入识别结果：编辑区文本、耗时、统计与历史写入走真实链路
    # （必须在任何 processEvents 之前——线程结束时 deleteLater 尚未执行）
    win._worker.ok.emit(make_result("你好，世界！"))

    # 历史记录：最新一条与编辑区一致（本次识别），其余为更早的记录
    now = datetime.now()
    win._history.clear()
    win._history.append("The quick brown fox jumps over the lazy dog.",
                        (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"))
    win._history.append("会议纪要：下周三 10:00 产品评审例会，请提前准备数据。",
                        (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S"))
    win._history.append("你好，世界！", now.strftime("%Y-%m-%d %H:%M:%S"))

    win.show_history()   # 展开右侧「识别历史」面板
    win.show()
    settle()
    grab_save(win, os.path.join(OUT_DIR, "ocr-history.png"))

    win._worker = None
    win.close()
    app.processEvents()


# ═══════════════════════════════════════════════════
# 图 2：设置 → OCR模型（模型管理页）
# ═══════════════════════════════════════════════════
def gen_settings_ocr_model() -> None:
    import pixocr.core.ocr.model_registry as mr
    import pixocr.ui.settings.ocr_model_page as omp
    from pixocr.ui.settings_dialog import SettingsDialog

    # 模拟应用启动的「一次性迁移」跳过：预览不搬运真实模型文件、
    # 不在项目根创建 models 目录（目录启用本身仍照常执行）
    mr._migrate_legacy_models = lambda *a, **k: None

    # 安装状态调整为「仅默认模型已下载」的典型初始态：列表同时呈现
    # 「使用中(删除)」与「未下载(下载)」两种卡片状态（真实读取模型目录，
    # 仅覆写 installed 标志，不触碰磁盘）
    _real_list = omp.list_model_infos

    def _preview_list(*args, **kwargs):
        infos = _real_list(*args, **kwargs)
        for m in infos:
            m["installed"] = (m["name"] == "ppocrv6_small")
        return infos

    omp.list_model_infos = _preview_list

    cfg = AppConfig()
    cfg.language = "zh_CN"
    cfg.theme = "light"
    # 与应用启动一致：启用模型目录（设置页配置为空 → 默认 <项目根>/models，
    # 写 OXOCR_MODEL_DIR 环境变量生效），目录行文本框回显该路径
    mr.ensure_default_model_dir(configured=cfg.get_str("ocr/model_dir"))

    dlg = SettingsDialog(cfg)
    dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
    dlg.show()
    settle()
    dlg.list_nav.setCurrentRow(2)   # 左侧菜单第 3 项「OCR模型」
    settle()
    grab_save(dlg, os.path.join(OUT_DIR, "settings-ocr-model.png"))
    dlg.reject()
    app.processEvents()


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    gen_ocr_history()
    gen_settings_ocr_model()
    return 0


if __name__ == "__main__":
    sys.exit(main())
