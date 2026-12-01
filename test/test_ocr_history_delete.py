# test/test_ocr_history_delete.py
"""OCR 识别历史卡片删除功能测试：
- OcrHistoryStore.remove_at：按索引删除（文本可重复，索引定位）/越界容错
- HistoryPanel：卡片带删除按钮，点击发 card_delete_requested(绝对索引)
- 模拟窗口删除流程：store.remove_at → refresh → 列表与存储一致
存储重定向到临时目录，不污染真实历史文件。
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication


def cards_of(panel) -> list:
    lay = panel._hist_list
    return [lay.itemAt(i).widget() for i in range(lay.count())
            if lay.itemAt(i).widget() is not None
            and hasattr(lay.itemAt(i).widget(), "delete_btn")]


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    from pixocr.utils.ocr_history import OcrHistoryStore
    from pixocr.ui.ocr.history_panel import HistoryPanel

    problems = []
    tmp = tempfile.mkdtemp(prefix="pixocr_test_ocr_hist_")

    # ── 1. remove_at：按索引删除/越界容错 ──
    store = OcrHistoryStore(tmp, max_entries=100)
    for t in ("a", "b", "c"):        # 时间倒序 → ["c", "b", "a"]
        store.append(t)
    if [e["text"] for e in store.load()] != ["c", "b", "a"]:
        problems.append(f"前置数据异常: {[e['text'] for e in store.load()]}")
    if store.remove_at(1) is not True:
        problems.append("remove_at(1) 未返回 True")
    if [e["text"] for e in store.load()] != ["c", "a"]:
        problems.append("删除后记录不符")
    if store.remove_at(99) is not False:
        problems.append("越界索引应返回 False")
    if store.remove_at(-1) is not False:
        problems.append("负索引应返回 False")
    if [e["text"] for e in store.load()] != ["c", "a"]:
        problems.append("越界调用误改数据")
    print("[1] remove_at OK" if not problems else f"[1] {problems[-1]}")

    # ── 2. 面板信号：重复文本按索引区分 ──
    store2 = OcrHistoryStore(os.path.join(tmp, "2"), max_entries=100)
    store2.append("dup", "2026-01-01 00:00:01")
    store2.append("dup", "2026-01-01 00:00:02")   # OCR 历史不去重 → 两条 dup
    entries = store2.load()                        # [dup@02, dup@01]
    panel = HistoryPanel()
    panel.refresh(entries)
    fired = []
    panel.card_delete_requested.connect(lambda i: fired.append(i))
    cards = cards_of(panel)
    if len(cards) != 2:
        problems.append(f"卡片数异常: {len(cards)}")
    if cards and cards[0].delete_btn is None:
        problems.append("卡片缺少删除按钮")
    if cards:
        cards[0].delete_btn.click()
        cards[1].delete_btn.click()
    if fired != [0, 1]:
        problems.append(f"删除信号索引不符: {fired}")
    print("[2] 面板信号 OK" if not [p for p in problems if "信号" in p
                                    or "卡片" in p or "按钮" in p]
          else "[2] 面板信号用例失败")

    # ── 3. 模拟窗口删除流程：remove_at → refresh ──
    if store2.remove_at(fired[-1]) is not True:
        problems.append("模拟删除失败")
    panel.refresh(store2.load())
    remaining = [e["text"] for e in store2.load()]
    if remaining != ["dup"] or len(cards_of(panel)) != 1:
        problems.append(f"删除后状态不符: store={remaining}")
    print("[3] 删除流程 OK" if not [p for p in problems if "删除后" in p
                                    or "模拟" in p] else "[3] 删除流程用例失败")

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
