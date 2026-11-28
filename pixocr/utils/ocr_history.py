# pixocr/utils/ocr_history.py
"""OCR 识别历史持久化（JSON 文件）。

存储位置：由外部指定目录，history.json 位于该目录下。
格式：按时间倒序的记录数组，每条 {"time": "...", "text": "..."}；
写入采用「临时文件 + os.replace」原子替换，实时落盘。
"""
from __future__ import annotations

import json
import os
from datetime import datetime


def default_history_dir() -> str:
    """默认历史记录目录。"""
    from PySide6.QtCore import QDir
    return os.path.join(QDir.homePath(), "Pictures", "PixOCR", "ocr_history")


class OcrHistoryStore:
    """OCR 历史记录读写器。"""

    def __init__(self, history_dir: str, max_entries: int = 500):
        self._path = os.path.join(history_dir, "history.json")
        self._dir = history_dir
        self._max = max(1, int(max_entries))

    @property
    def path(self) -> str:
        return self._path

    def load(self) -> list[dict]:
        """读取全部历史（时间倒序）；文件缺失/损坏时返回空列表。"""
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [e for e in data
                if isinstance(e, dict) and isinstance(e.get("text"), str)]

    def append(self, text: str, time_str: str | None = None) -> None:
        """新增一条记录并立即写盘；空文本忽略，失败静默（不影响主流程）。"""
        text = (text or "").strip()
        if not text:
            return
        entry = {
            "time": time_str or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "text": text,
        }
        entries = self.load()
        entries.insert(0, entry)
        del entries[self._max:]
        self._write(entries)

    def clear(self) -> bool:
        """删除所有历史记录并删除文件，成功返回 True。"""
        try:
            if os.path.exists(self._path):
                os.remove(self._path)
            return True
        except OSError:
            return False

    def remove_at(self, index: int) -> bool:
        """删除指定位置的记录（0 = 最新；文本可重复，故按索引定位）。

        索引越界返回 False；成功重写文件返回 True。
        """
        entries = self.load()
        if not 0 <= int(index) < len(entries):
            return False
        del entries[int(index)]
        self._write(entries)
        return True

    def set_max_entries(self, max_entries: int) -> None:
        """动态更新最大条数，超出部分截断。"""
        self._max = max(1, int(max_entries))
        entries = self.load()
        if len(entries) > self._max:
            del entries[self._max:]
            self._write(entries)

    def _write(self, entries: list[dict]) -> None:
        """原子写入历史文件。"""
        try:
            os.makedirs(self._dir, exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(entries, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)
        except OSError:
            pass
