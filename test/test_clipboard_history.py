# test/test_clipboard_history.py
"""剪贴板记录单元测试：
- ClipboardHistoryStore：追加/去重置顶/截断/清除/损坏文件容错/超长跳过/切换目录
- extract_clipboard_text：文本优先、文件 url → 本地路径、远端 url 忽略
- ClipboardMonitor：读取→入库→entry_added 信号；禁用开关跳过
存储重定向到临时目录，不污染真实 ~/.pixocr/clipboard_history.json。
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtCore import QEventLoop, QMimeData, QTimer, QUrl
from PySide6.QtWidgets import QApplication


class _StubConfig:
    """ClipboardMonitor 只读 clipboard_enabled 属性，用桩替代 AppConfig。"""

    def __init__(self, enabled: bool = True):
        self.clipboard_enabled = enabled


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    from pixocr.utils.clipboard_history import (
        HISTORY_FILE_NAME, MAX_TEXT_LEN, ClipboardHistoryStore,
        ClipboardMonitor, extract_clipboard_text,
    )

    problems = []
    tmp = tempfile.mkdtemp(prefix="pixocr_test_clipboard_")

    def make_store(**kw):
        return ClipboardHistoryStore(tempfile.mkdtemp(dir=tmp), **kw)

    # ── 1. 追加与读取（时间倒序） ──
    store = make_store(max_entries=100)
    store.append("first")
    store.append("second")
    got = [e["text"] for e in store.load()]
    if got != ["second", "first"]:
        problems.append(f"追加/倒序不正确: {got}")
    print("[1] 追加与倒序 OK" if not problems else f"[1] {problems[-1]}")

    # ── 2. 空文本/纯空白忽略 ──
    before = len(store.load())
    store.append("")
    store.append("   \n  ")
    if len(store.load()) != before:
        problems.append("空文本被记录")
    print("[2] 空文本忽略 OK" if len(store.load()) == before else "[2] 空文本被记录")

    # ── 3. 去重并置顶（时间更新） ──
    store2 = make_store(max_entries=100)
    store2.append("a", "2026-01-01 00:00:00")
    store2.append("b", "2026-01-02 00:00:00")
    store2.append("a", "2026-01-03 00:00:00")
    entries = store2.load()
    got = [e["text"] for e in entries]
    if got != ["a", "b"]:
        problems.append(f"去重置顶不正确: {got}")
    if entries and entries[0]["time"] != "2026-01-03 00:00:00":
        problems.append(f"重复复制未更新时间: {entries[0]}")
    print("[3] 去重置顶 OK" if not [p for p in problems if "去重" in p
                                    or "时间" in p] else "[3] 去重用例失败")

    # ── 4. 上限截断（append 与 set_max_entries） ──
    store3 = make_store(max_entries=3)
    for i in range(5):
        store3.append(f"t{i}")
    got = [e["text"] for e in store3.load()]
    if got != ["t4", "t3", "t2"]:
        problems.append(f"append 截断不正确: {got}")
    store3.set_max_entries(2)
    got = [e["text"] for e in store3.load()]
    if got != ["t4", "t3"]:
        problems.append(f"set_max_entries 截断不正确: {got}")
    print("[4] 截断 OK" if not [p for p in problems if "截断" in p]
          else "[4] 截断用例失败")

    # ── 5. 清除 ──
    if not store3.clear():
        problems.append("clear 返回 False")
    if store3.load() != [] or os.path.exists(store3.path):
        problems.append("clear 未删除文件")
    print("[5] 清除 OK" if not [p for p in problems if "clear" in p]
          else "[5] 清除用例失败")

    # ── 6. 损坏文件容错 ──
    store4 = make_store()
    with open(store4.path, "w", encoding="utf-8") as f:
        f.write("{not json")
    if store4.load() != []:
        problems.append("损坏文件未返回空列表")
    store4.append("ok")   # 损坏后仍可写入
    if [e["text"] for e in store4.load()] != ["ok"]:
        problems.append("损坏文件后写入失败")
    print("[6] 损坏容错 OK" if not [p for p in problems if "损坏" in p]
          else "[6] 损坏容错用例失败")

    # ── 7. 超长文本跳过 ──
    store5 = make_store()
    store5.append("x" * (MAX_TEXT_LEN + 1))
    if store5.load() != []:
        problems.append("超长文本被记录")
    print("[7] 超长跳过 OK" if not [p for p in problems if "超长" in p]
          else "[7] 超长用例失败")

    # ── 7.5 切换保存目录：指向新位置，旧文件保留 ──
    store5b = make_store()
    store5b.append("keep me")
    old_path = store5b.path
    new_dir = tempfile.mkdtemp(dir=tmp)
    store5b.set_history_dir(new_dir)
    if store5b.path != os.path.join(new_dir, HISTORY_FILE_NAME):
        problems.append("set_history_dir 后 path 未更新")
    if store5b.load() != []:
        problems.append("切换目录后不应读到旧记录")
    if not os.path.exists(old_path):
        problems.append("旧目录记录文件被删除")
    store5b.append("new place")
    if [e["text"] for e in store5b.load()] != ["new place"]:
        problems.append("新目录写入失败")
    print("[7.5] 切换目录 OK" if not [p for p in problems if "目录" in p]
          else "[7.5] 切换目录用例失败")

    # ── 7.6 删除单条记录 ──
    store5c = make_store()
    for t in ("a", "b", "c"):
        store5c.append(t)
    if [e["text"] for e in store5c.load()] != ["c", "b", "a"]:
        problems.append("删除前置数据异常")
    if store5c.remove("b") is not True:
        problems.append("remove 未返回 True")
    if [e["text"] for e in store5c.load()] != ["c", "a"]:
        problems.append("删除后记录不符")
    if store5c.remove("missing") is not False:
        problems.append("删除不存在的记录应返回 False")
    if [e["text"] for e in store5c.load()] != ["c", "a"]:
        problems.append("删除不存在记录后数据被改动")
    print("[7.6] 删除记录 OK" if not [p for p in problems if "删除" in p]
          else "[7.6] 删除记录用例失败")

    # ── 8. extract_clipboard_text：文本优先 ──
    mime = QMimeData()
    mime.setText("hello world")
    mime.setUrls([QUrl.fromLocalFile(r"C:\dir\file.txt")])
    if extract_clipboard_text(mime) != "hello world":
        problems.append(f"文本应优先于 urls: {extract_clipboard_text(mime)!r}")

    # ── 9. 复制文件 → 本地路径文本（远端 url 忽略） ──
    f1 = QUrl.fromLocalFile(r"C:\dir\a.txt")
    f2 = QUrl.fromLocalFile(r"C:\dir\b.txt")
    mime = QMimeData()
    mime.setUrls([f1, f2, QUrl("https://example.com/x")])
    want = "\n".join([f1.toLocalFile(), f2.toLocalFile()])
    if extract_clipboard_text(mime) != want:
        problems.append(f"文件路径提取不正确: {extract_clipboard_text(mime)!r}")
    mime = QMimeData()
    mime.setUrls([QUrl("https://example.com/x")])
    if extract_clipboard_text(mime) != "":
        problems.append("远端 url 不应被记录")
    print("[8/9] mime 提取 OK" if not [p for p in problems if "url" in p
                                       or "路径" in p or "优先" in p]
          else "[8/9] mime 提取用例失败")

    # ── 10. Monitor：读取入库 + entry_added 信号 ──
    store6 = make_store()
    fired = []
    mon = ClipboardMonitor(store6, _StubConfig(True))
    mon.entry_added.connect(lambda: fired.append(1))
    cb = QApplication.clipboard()
    cb.setText("monitor text")
    mon._on_data_changed()          # 触发节流定时器
    wait_and_process(app, 500)      # 等待 READ_DELAY_MS 后的延迟读取
    got = [e["text"] for e in store6.load()]
    if got != ["monitor text"]:
        problems.append(f"monitor 未入库: {got}")
    if not fired:
        problems.append("entry_added 信号未发射")
    print("[10] monitor 入库 OK" if got == ["monitor text"] and fired
          else f"[10] monitor 用例失败: {got} fired={fired}")

    # ── 11. Monitor：禁用开关跳过记录 ──
    store7 = make_store()
    mon2 = ClipboardMonitor(store7, _StubConfig(False))
    cb.setText("should not record")
    mon2._on_data_changed()
    wait_and_process(app, 500)
    if store7.load() != []:
        problems.append("禁用开关未生效，仍记录了剪贴板")
    print("[11] 禁用开关 OK" if store7.load() == [] else "[11] 禁用开关用例失败")

    # ── 12. 设置页「保存路径」行：显示/写回配置/按新路径写盘 ──
    cfg_dir = tempfile.mkdtemp(dir=tmp)
    from pixocr.utils.config import AppConfig
    AppConfig._dir = cfg_dir
    AppConfig._path = os.path.join(cfg_dir, "config.json")
    from pixocr.ui.settings.clipboard_page import ClipboardPage
    cfg = AppConfig()
    page = ClipboardPage(cfg)
    if page.edit_history_dir.text() != cfg.clipboard_history_dir:
        problems.append("设置页未回显保存路径")
    new_dir = tempfile.mkdtemp(dir=tmp)
    page.edit_history_dir.setText(new_dir)
    page.edit_history_dir.editingFinished.emit()
    if cfg.clipboard_history_dir != new_dir:
        problems.append("保存路径未写回配置")
    store8 = ClipboardHistoryStore(cfg.clipboard_history_dir)
    store8.append("page path test")
    if not os.path.exists(store8.path):
        problems.append("按新保存路径写盘失败")
    if [e["text"] for e in store8.load()] != ["page path test"]:
        problems.append("按新保存路径读回失败")
    print("[12] 设置页保存路径 OK" if not [p for p in problems
                                           if "路径" in p or "写盘" in p]
          else "[12] 设置页保存路径用例失败")

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


def wait_and_process(app, ms: int):
    """处理事件并等待指定毫秒（让单次 QTimer 触发）。"""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


if __name__ == "__main__":
    sys.exit(main())
