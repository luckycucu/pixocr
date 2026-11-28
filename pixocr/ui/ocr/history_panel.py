# pixocr/ui/ocr/history_panel.py
"""OCR 工具窗口 — 右侧识别历史视图。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel,
)

from pixocr.ui.ocr.base import HistoryCard, _title_bar_frame, _scroll_area

BATCH_SIZE = 20  # 每批加载卡片数


class HistoryPanel(QWidget):
    """识别历史视图：标题栏 + 可滚动的历史卡片列表（懒加载）。"""

    card_clicked = Signal(str)      # 卡片被点击时携带文本内容
    #: 请求删除记录，携带其在 refresh(entries) 列表中的索引（0 = 最新）
    card_delete_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._all_entries: list[dict] = []
        self._loaded_count = 0
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(_title_bar_frame(self.tr("识别历史")))

        self._hist_list = QVBoxLayout()
        self._hist_list.setContentsMargins(0, 0, 2, 0)
        self._hist_list.setSpacing(8)
        self._hist_list.addStretch(1)
        self._scroll, _inner = _scroll_area(self._hist_list)
        lay.addWidget(self._scroll, 1)

        # 监听滚动到底部
        self._scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)

    def refresh(self, entries: list[dict]):
        """从 history 数据重建卡片列表，初始只加载第一批。"""
        self._all_entries = entries
        self._loaded_count = 0

        # 清空旧卡片
        while self._hist_list.count() > 1:
            item = self._hist_list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        insert_at = self._hist_list.count() - 1
        if not entries:
            empty = QLabel(self.tr("暂无识别记录"))
            empty.setProperty("class", "infoText")
            empty.setAlignment(Qt.AlignCenter)
            self._hist_list.insertWidget(insert_at, empty)
            return
        self._load_batch()

    def _load_batch(self):
        """加载下一批卡片（从底部向上插入，保持时间倒序）。"""
        if self._loaded_count >= len(self._all_entries):
            return

        insert_at = self._hist_list.count() - 1
        end = min(self._loaded_count + BATCH_SIZE, len(self._all_entries))
        batch = self._all_entries[self._loaded_count:end]

        # reversed(batch) 对应绝对索引 end-1 → loaded（时间倒序列表）
        for offset, e in enumerate(reversed(batch)):
            idx = end - 1 - offset
            card = HistoryCard(e.get("time", ""), e.get("text", ""),
                               delete_btn=True)
            card.head_clicked.connect(self.card_clicked)
            card.delete_requested.connect(
                lambda _=False, i=idx: self.card_delete_requested.emit(i))
            self._hist_list.insertWidget(insert_at, card)

        self._loaded_count = end

    def _on_scroll(self, _value):
        """滚动接近底部时自动加载下一批。"""
        bar = self._scroll.verticalScrollBar()
        if bar.value() + bar.pageStep() >= bar.maximum() - 10:
            self._load_batch()
