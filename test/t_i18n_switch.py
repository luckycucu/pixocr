# -*- coding: utf-8 -*-
"""
i18n 集成测试：走真实 PixOCRApp 控制器的语言切换全链路
打开设置 → 切换语言下拉 → changed 信号 → i18n.install + 托盘重建 + 设置窗口重建
运行：python test/t_i18n_switch.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

import pixocr.utils.config as config_mod
from pixocr.utils.config import AppConfig

# 配置重定向到临时目录（避免污染用户配置），初始语言 en_US
AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")
os.makedirs(AppConfig._dir, exist_ok=True)
with open(AppConfig._path, "w", encoding="utf-8") as f:
    import json
    json.dump({"general/language": "en_US"}, f)

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setApplicationName("PixOCR")

import pixocr.main as app_main

result = {"ok": True}


def fail(msg):
    result["ok"] = False
    print("[FAIL]", msg)


def verify():
    try:
        controller.open_settings()
        dlg = controller._settings_dialog
        assert dlg is not None
        # en_US 下窗口标题为英文
        if dlg.windowTitle() != "PixOCR - Settings":
            fail(f"title={dlg.windowTitle()!r}")
            return
        # 切换语言到 zh_CN
        sp = dlg.system_page
        idx = sp.combo_language.findData("zh_CN")
        sp.combo_language.setCurrentIndex(idx)
        assert sp.config.language == "zh_CN"

        def after_restart():
            try:
                dlg2 = controller._settings_dialog
                if dlg2 is None:
                    fail("settings dialog not restarted")
                    return
                if dlg2 is dlg:
                    fail("dialog instance not rebuilt")
                    return
                if dlg2.windowTitle() != "PixOCR - 设置":
                    fail(f"new title={dlg2.windowTitle()!r}")
                    return
                nav = [dlg2.list_nav.item(i).text()
                       for i in range(dlg2.list_nav.count())]
                # 系统菜单置顶（de6db70 起的导航顺序）
                if nav != ["系统", "OCR", "OCR模型", "翻译", "截图", "贴图",
                           "快捷键", "保存", "剪贴板"]:
                    fail(f"nav={nav}")
                    return
                menu_texts = [a.text().split("\t")[0] for a in
                              controller.tray.contextMenu().actions() if a.text()]
                if menu_texts[:2] != ["OCR", "区域截图"]:
                    fail(f"tray={menu_texts}")
                    return
                print("[switch] 语言切换链路正常：设置窗口已按新语言重建")
            finally:
                controller.cleanup()
                app.quit()

        QTimer.singleShot(100, after_restart)
    except Exception as e:
        fail(str(e))
        controller.cleanup()
        app.quit()


def start():
    try:
        controller = app_main.PixOCRApp()
        globals()["controller"] = controller
        # en_US 生效：托盘菜单英文
        texts = [a.text().split("\t")[0]
                 for a in controller.tray.contextMenu().actions() if a.text()]
        if texts[:2] != ["OCR", "Region Capture"]:
            fail(f"initial tray={texts}")
            controller.cleanup()
            app.quit()
            return
        QTimer.singleShot(0, verify)
    except Exception as e:
        fail(str(e))
        app.quit()


QTimer.singleShot(300, start)
app.exec()
assert result["ok"], "语言切换集成测试失败"
print("语言切换集成测试通过")
