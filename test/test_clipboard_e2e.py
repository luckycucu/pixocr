# test/test_clipboard_e2e.py
"""剪贴板记录端到端冒烟测试（offscreen + 真实事件循环）：
- 完整启动 PixOCRApp（配置/剪贴板历史重定向到临时目录，热键清空避免抢占系统热键）
- 托盘菜单含「剪贴板记录」项且位于「截图保存目录」上方
- 复制文本 → 监听延迟读取 → 入库 → 打开窗口显示卡片
- 重复复制去重置顶；检索过滤与无匹配空态
- 卡片收起按钮仅折叠：不触发复制/时间刷新，且列表刷新后折叠状态保留
- 置顶按钮默认置顶（配置默认值）、切换并持久化到配置，标题紧邻左侧图标
- 卡片删除按钮：单条记录删除并即时刷新列表
- 复制反馈定时器在卡片销毁后不再抛「already deleted」
- 设置面板含剪贴板页：开关/上限写回配置；窗口常驻复用
- 保存路径设置：写回配置并实时切换记录文件位置
"""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from PySide6.QtCore import QTimer

import pixocr.main as app_main
import pixocr.utils.clipboard_history as cb_mod

# 配置与剪贴板历史重定向到临时目录，避免污染真实用户数据
_tmp = tempfile.mkdtemp(prefix="pixocr_test_clip_e2e_")
app_main.AppConfig._dir = _tmp
app_main.AppConfig._path = os.path.join(_tmp, "config.json")
_hist_dir = tempfile.mkdtemp(prefix="pixocr_test_clip_hist_")
cb_mod.default_history_dir = lambda: _hist_dir

# 热键清空：测试进程不注册系统热键（避免影响真实运行中的 PixOCR）
# 剪贴板历史目录指向临时目录：配置驱动 store 路径，防止写入真实记录
_empty = {"display": "", "vk": []}
with open(app_main.AppConfig._path, "w", encoding="utf-8") as f:
    json.dump({
        "hotkey/screenshot": _empty,
        "hotkey/fullscreen": _empty,
        "hotkey/ocr": _empty,
        "hotkey/clipboard": _empty,
        "clipboard/history_dir": _hist_dir,
    }, f)


def cards_of(window) -> list:
    """窗口当前卡片控件列表（跳过尾部 stretch）。"""
    lay = window._hist_list
    return [lay.itemAt(i).widget() for i in range(lay.count())]
    # 调用处自行过滤 None


def wait_until(app, pred, timeout: float = 3.0) -> bool:
    """处理事件循环直至 pred 成立或超时。"""
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.02)
    return False


def main() -> int:
    if not app_main.check_single_instance():
        print("[skip] 已有实例运行")
        return 0
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    controller = app_main.PixOCRApp()
    result = {"ok": True}

    def verify():
        try:
            from pixocr.ui.clipboard_window import ClipboardWindow

            # ── 1. 托盘菜单项与位置（截图保存目录上方） ──
            texts = [a.text().split("\t")[0]
                     for a in controller.tray.contextMenu().actions() if a.text()]
            assert any("剪贴板记录" in t for t in texts), \
                f"托盘缺少剪贴板记录项: {texts}"
            idx_clip = next(i for i, t in enumerate(texts) if "剪贴板记录" in t)
            idx_save = next(i for i, t in enumerate(texts) if "截图保存目录" in t)
            assert idx_save - idx_clip == 1, \
                f"剪贴板记录应紧邻截图保存目录上方: {texts}"
            print("[e2e] 托盘菜单项与位置 OK")

            # ── 1.5 flash 反馈定时器：按钮销毁后不抛 already deleted ──
            import io
            from pixocr.ui.ocr.base import flash
            from pixocr.ui.styles import style as _style
            btn = QPushButton()
            btn.setObjectName("cardCopyBtn")
            flash(btn, _style.get_ocr_icons("light"))
            btn.deleteLater()
            err = io.StringIO()
            old_err = sys.stderr
            sys.stderr = err
            try:
                wait_until(app, lambda: False, timeout=1.0)  # 跑事件循环 >700ms
            finally:
                sys.stderr = old_err
            assert "already deleted" not in err.getvalue(), \
                f"flash 定时器崩溃: {err.getvalue()[-300:]}"
            print("[e2e] flash 销毁守卫 OK")

            # ── 2. 复制文本 → 延迟读取入库 ──
            cb = QApplication.clipboard()
            cb.setText("hello clipboard e2e")
            controller._clipboard_monitor._on_data_changed()
            assert wait_until(app, lambda: controller.clipboard_store.load()), \
                "监听未入库"
            assert controller.clipboard_store.load()[0]["text"] == \
                "hello clipboard e2e"
            print("[e2e] 监听入库 OK")

            # ── 3. 第二条 + 重复复制去重置顶 ──
            cb.setText("second entry")
            controller._clipboard_monitor._on_data_changed()
            assert wait_until(app, lambda:
                len(controller.clipboard_store.load()) == 2), "第二条未入库"
            cb.setText("hello clipboard e2e")
            controller._clipboard_monitor._on_data_changed()
            assert wait_until(app, lambda: [e["text"] for e in
                controller.clipboard_store.load()] ==
                ["hello clipboard e2e", "second entry"]), "去重置顶异常"
            print("[e2e] 去重置顶 OK")

            # ── 4. 打开窗口 → 两张卡片 ──
            controller.open_clipboard_history()
            win = controller._clipboard_window
            assert isinstance(win, ClipboardWindow), "窗口未创建"
            assert win.isVisible(), "窗口不可见"
            assert wait_until(app, lambda:
                len([w for w in cards_of(win) if w is not None]) == 2), \
                f"卡片数量异常: {len([w for w in cards_of(win) if w is not None])}"
            print("[e2e] 窗口显示 OK")

            # ── 5. 检索过滤与空态 ──
            win.search_edit.setText("second")
            assert wait_until(app, lambda:
                len([w for w in cards_of(win) if w is not None]) == 1), "检索过滤异常"
            win.search_edit.setText("nomatchxyz")
            assert wait_until(app, lambda: any(
                isinstance(w, QLabel) and "没有匹配" in w.text()
                for w in cards_of(win) if w is not None)), "无匹配空态缺失"
            win.search_edit.setText("")
            assert wait_until(app, lambda:
                len([w for w in cards_of(win) if w is not None]) == 2), "清空检索未还原"
            print("[e2e] 检索 OK")

            # ── 5.5 收起按钮：仅折叠不复制；列表刷新后折叠状态保留 ──
            def card_by_text(t):
                for w in cards_of(win):
                    if (w is not None and hasattr(w, "edit")
                            and w.edit.toPlainText() == t):
                        return w
                return None

            first = card_by_text("second entry")
            assert first is not None, "找不到 second entry 卡片"
            first.ch.click()
            assert first.is_collapsed, "收起按钮未折叠卡片"
            texts_now = [e["text"] for e in controller.clipboard_store.load()]
            assert texts_now == ["hello clipboard e2e", "second entry"], \
                f"折叠不应触发复制入库: {texts_now}"
            # 新剪贴板内容 → 列表重建 → 折叠状态保留
            cb.setText("third entry")
            controller._clipboard_monitor._on_data_changed()
            assert wait_until(app, lambda: [e["text"] for e in
                controller.clipboard_store.load()] ==
                ["third entry", "hello clipboard e2e", "second entry"]), \
                "第三条未入库"
            again = card_by_text("second entry")
            assert again is not None and again.is_collapsed, "重建后折叠状态丢失"
            again.ch.click()
            assert not again.is_collapsed, "再次点击未展开"
            print("[e2e] 收起按钮 OK")

            # ── 5.6 置顶按钮：默认置顶（配置默认值）；切换更新并持久化 ──
            assert win._pinned is True, "默认应置顶"
            assert win._pin_btn.property("pinned") is True, "按钮态应为置顶"
            assert win._pin_btn.toolTip() == "", "不应显示悬浮说明"
            win._pin_btn.click()
            assert win._pinned is False, "点击后应取消置顶"
            assert controller.config.clipboard_pinned is False, \
                "取消置顶未持久化到配置"
            assert win._pin_btn.property("pinned") is False, "按钮态未更新"
            win._pin_btn.click()
            assert win._pinned is True and \
                win._pin_btn.property("pinned") is True, "二次点击未恢复置顶"
            assert controller.config.clipboard_pinned is True, \
                "恢复置顶未持久化到配置"
            # 标题紧邻左侧图标（不再居中）：标题落在窗口左侧区域
            tl = next(l for l in win.findChildren(QLabel)
                      if l.property("class") == "panelTitle")
            g = tl.geometry()
            cx = tl.parentWidget().mapTo(win, g.topLeft()).x() + g.width() / 2
            assert cx < win.width() * 0.4, \
                f"标题应紧邻左侧图标: 中心 {cx} vs 窗宽 {win.width()}"
            print("[e2e] 置顶按钮 OK")

            # ── 5.7 删除按钮：删除单条记录并刷新列表 ──
            victim = card_by_text("third entry")
            assert victim is not None and victim.delete_btn is not None, \
                "找不到 third entry 卡片或删除按钮"
            victim.delete_btn.click()
            assert wait_until(app, lambda: "third entry" not in
                [e["text"] for e in controller.clipboard_store.load()]), \
                "记录未从存储删除"
            assert wait_until(app, lambda:
                card_by_text("third entry") is None), "列表未刷新"
            texts_now = [e["text"] for e in controller.clipboard_store.load()]
            assert texts_now == ["hello clipboard e2e", "second entry"], \
                f"删除后剩余记录不符: {texts_now}"
            print("[e2e] 删除按钮 OK")

            # ── 6. 设置页 ──
            from pixocr.ui.settings_dialog import SettingsDialog
            dlg = SettingsDialog(controller.config)
            names = [dlg.list_nav.item(i).text()
                     for i in range(dlg.list_nav.count())]
            assert "剪贴板" in names, f"导航缺少剪贴板: {names}"
            page = dlg.clipboard_page
            assert page.check_enabled.isChecked() is True, "开关默认应勾选"
            page.check_enabled.setChecked(False)
            assert controller.config.clipboard_enabled is False, "开关未写回配置"
            page.spin_max.setValue(200)
            assert controller.config.clipboard_max_count == 200, "上限未写回配置"
            print("[e2e] 设置页 OK")

            # ── 7. 常驻复用 ──
            controller.open_clipboard_history()
            assert controller._clipboard_window is win, "窗口未复用单实例"
            print("[e2e] 常驻复用 OK")

            # ── 8. 保存路径设置：写回配置 → 主控应用 → store 切换目录 ──
            new_dir = tempfile.mkdtemp(prefix="pixocr_test_clip_dir_")
            page.edit_history_dir.setText(new_dir)
            page.edit_history_dir.editingFinished.emit()
            assert controller.config.clipboard_history_dir == new_dir, \
                "保存路径未写回配置"
            controller._on_settings_changed()
            assert controller.clipboard_store.path == os.path.join(
                new_dir, "clipboard_history.json"), "store 未切换目录"
            # 步骤6已关闭记录开关，恢复后监听才继续入库
            page.check_enabled.setChecked(True)
            assert controller.config.clipboard_enabled is True, "开关未恢复"
            cb.setText("path test entry")
            controller._clipboard_monitor._on_data_changed()
            assert wait_until(app, lambda: os.path.exists(
                controller.clipboard_store.path)), "切换目录后未写盘"
            assert controller.clipboard_store.load()[0]["text"] == \
                "path test entry", "切换目录后记录内容不符"
            print("[e2e] 保存路径设置 OK")

        except Exception as e:
            result["ok"] = False
            import traceback
            traceback.print_exc()
            print(f"[e2e] 异常: {e}")
        finally:
            controller.cleanup()
        app.quit()

    QTimer.singleShot(1500, verify)
    app.exec()
    assert result["ok"], "端到端校验失败"
    return 0


if __name__ == "__main__":
    sys.exit(main())
