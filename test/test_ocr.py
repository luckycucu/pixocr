# test/test_ocr.py
"""OCR 功能冒烟测试：引擎识别 + 工具窗口（新 UI）+ 历史持久化 + 截图识别按钮。"""
import sys
import os
import json
import time
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QFont, QPen
from PySide6.QtCore import Qt, QTimer

from pixocr.core.ocr import (
    recognize, LAYOUT_LINE, LAYOUT_PARA,
)
from pixocr.ui.tray import TrayIcon
from pixocr.ui.ocr_dialog import OcrToolWindow, HistoryCard

EXPECTED = "Hello PixOCR 12345"


def make_text_image() -> QImage:
    """白底黑字合成测试图（大号清晰字体，保证可识别）。"""
    img = QImage(760, 220, QImage.Format.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#111111")))
    p.setFont(QFont("Arial", 42, QFont.Bold))
    p.drawText(img.rect(), Qt.AlignCenter, EXPECTED)
    p.end()
    return img


class FakeConfig:
    """仅提供 save_path 与 get/set 的配置桩（避免污染真实用户目录）。"""

    def __init__(self, base_dir: str):
        self._base = base_dir

    @property
    def save_path(self) -> str:
        os.makedirs(self._base, exist_ok=True)
        return self._base

    @property
    def ocr_history_dir(self) -> str:
        return os.path.join(self._base, "ocr_history")

    @property
    def ocr_history_max_entries(self) -> int:
        return 500

    # 翻译面板所需的配置属性（面板读取，本测试不触发翻译）
    translate_source_lang = "auto"
    translate_target_lang = "zh"
    translate_providers = []

    def set(self, key, value):
        pass

    def get(self, key, default=None):
        return default


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    state = {"engine": False, "window": False}

    # ── 1) 引擎：合成文字图 → 识别 → 组装 ──
    img = make_text_image()
    result = recognize(img)
    print(f"[engine] 耗时 {result.elapse.total:.2f}s，{len(result.items)} 条")
    for it in result.items:
        print(f"[engine]   {it.score:.2f} {it.text!r}")
    joined = result.as_text(LAYOUT_PARA).replace(" ", "")
    assert result.items, "未识别到任何文本"
    assert "PixOCR" in joined or "12345" in joined or "hello" in joined.lower(), \
        f"识别内容不符: {joined!r}"
    assert result.as_text(LAYOUT_LINE), "行排版为空"
    print("[engine] 引擎识别与排版组装正常")
    state["engine"] = True

    # ── 2) 工具窗口：打开 → 等待识别完成 → 校验文本/状态/历史 ──
    base_dir = os.path.join(tempfile.mkdtemp(prefix="pixocr_ocr_test_"), "Pictures",
                            "PixOCR")
    win = OcrToolWindow(QPixmap.fromImage(img), config=FakeConfig(base_dir))
    win.show()

    def wait_done(step):
        if win.is_busy():
            if step > 200:
                raise AssertionError("识别超时未完成")
            QTimer.singleShot(300, lambda: wait_done(step + 1))
            return
        try:
            check_window()
        except Exception as e:
            print(f"[window] 异常: {e}")
            QTimer.singleShot(100, app.quit)
            return
        state["window"] = True
        QTimer.singleShot(100, app.quit)

    def check_window():
        text = win.ocr_text.toPlainText().replace(" ", "")
        elapsed = win.time_label.text()
        stats = win.stats_label.text()
        print(f"[window] 文本={text!r} 状态={elapsed!r} 统计={stats!r}")
        assert win.retry_btn.isEnabled(), "完成后重试按钮应恢复可用"
        assert "耗时" in elapsed and "--" not in elapsed, f"耗时未回填: {elapsed!r}"
        assert "PixOCR" in text, f"文本区内容不符: {text!r}"
        assert "字符" in stats and not stats.startswith("0行"), f"统计异常: {stats!r}"

        # 右侧面板四个视图（翻译占位 / 原图 / 历史 / 公式预览）
        assert win.stack.count() == 4, "右侧应有 4 个视图"

        # 复制按钮
        win._copy_text()
        assert QApplication.clipboard().text().replace(" ", "") == text, \
            "复制内容与文本区不一致"
        print("[window] 复制正常")

        # 历史持久化：history.json 已实时写入
        hist_path = os.path.join(base_dir, "ocr_history", "history.json")
        assert os.path.isfile(hist_path), f"历史文件未生成: {hist_path}"
        with open(hist_path, "r", encoding="utf-8") as f:
            records = json.load(f)
        assert records and EXPECTED.replace(" ", "") in \
            records[0]["text"].replace(" ", ""), f"历史记录内容不符: {records!r}"
        print(f"[history] 已写入 {len(records)} 条: {records[0]['time']}")

        # 历史面板展开 → 卡片渲染 → 点击头部回填
        win.show_history()
        app.processEvents()
        assert win.right_panel.isVisible(), "历史面板未展开"
        cards = [win._hist_list.itemAt(i).widget()
                 for i in range(win._hist_list.count())
                 if isinstance(win._hist_list.itemAt(i).widget(), HistoryCard)]
        assert cards, "历史卡片未渲染"
        restored = cards[0].edit.toPlainText()
        assert restored.strip(), "历史卡片正文为空"
        cards[0]._on_head_click()
        app.processEvents()
        assert win.ocr_text.toPlainText() == restored, "点击头部未回填文本"
        print("[window] 历史面板与回填正常")

        # 置顶切换冒烟（切两次恢复原状）。
        # 正常桌面会话走 Win32 SetWindowPos（不改 windowFlags）；只有原生调用
        # 失败才回退到 QWidget 层（windowFlags 加 hint）。两种路径都不应崩溃。
        win._toggle_pin()
        assert win._pinned is False, "第一次切换应变为非置顶"
        assert win.isVisible(), "切换置顶后窗口应保持可见"
        win._toggle_pin()
        assert win._pinned is True, "第二次切换应恢复置顶"

    QTimer.singleShot(300, lambda: wait_done(0))
    app.exec()

    assert state["window"], "工具窗口校验失败"

    # ── 3) 标题栏「截图识别」：关闭窗口并发出截图信号 ──
    win2 = OcrToolWindow(QPixmap.fromImage(img), config=FakeConfig(base_dir))
    got = {"signal": False, "closed": False}
    win2.screenshot_requested.connect(lambda: got.__setitem__("signal", True))
    win2.destroyed.connect(lambda: got.__setitem__("closed", True))
    win2.show()
    app.processEvents()
    win2._on_scissors()
    assert got["signal"], "截图识别信号未发出"
    assert not win2.isVisible(), "窗口未自动关闭"
    for _ in range(20):
        app.processEvents()
        if got["closed"]:
            break
        time.sleep(0.05)
    assert got["closed"], "窗口销毁回调未触发"
    print("[scissors] 关闭窗口并触发新一轮截图识别 OK")

    # ── 4) 托盘：菜单含「OCR」且位于「全屏截图」之前（OCR 为核心） ──
    tray = TrayIcon()
    acts = [a.text().split("\t", 1)[0] for a in tray.contextMenu().actions()]
    print(f"[tray] 菜单: {acts}")
    i_full = acts.index("全屏截图") if "全屏截图" in acts else -1
    i_ocr = acts.index("OCR") if "OCR" in acts else -1
    assert i_ocr != -1, "托盘缺少「OCR」入口"
    assert 0 <= i_ocr < i_full, "「OCR」应位于「全屏截图」之上（OCR 为核心）"

    print("OCR 冒烟测试通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
