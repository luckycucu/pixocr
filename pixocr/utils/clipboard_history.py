# pixocr/utils/clipboard_history.py
"""剪贴板历史持久化与监听。

存储：<保存目录>/clipboard_history.json（目录由设置页配置，
默认 ~/.pixocr，与配置文件同目录），按时间倒序的记录数组，
每条 {"time": "...", "text": "..."}；「临时文件 + os.replace」原子写，
失败静默（不影响主流程）。

监听：QClipboard.dataChanged → 延迟节流读取，仅记录文本内容
（复制文件时记录其本地路径文本，图片等其他内容忽略）。
"""
from __future__ import annotations

import json
import os
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtWidgets import QApplication

# 单条文本上限：超长文本跳过记录，防止 JSON 写盘卡顿
MAX_TEXT_LEN = 1_000_000

HISTORY_FILE_NAME = "clipboard_history.json"


def default_history_dir() -> str:
    """默认剪贴板历史保存目录（与配置同目录 ~/.pixocr）。"""
    from PySide6.QtCore import QDir
    return os.path.join(QDir.homePath(), ".pixocr")


class ClipboardHistoryStore:
    """剪贴板历史读写器。"""

    def __init__(self, history_dir: str | None = None, max_entries: int = 100):
        self._dir = history_dir or default_history_dir()
        self._path = os.path.join(self._dir, HISTORY_FILE_NAME)
        self._max = max(1, int(max_entries))

    @property
    def path(self) -> str:
        return self._path

    def set_history_dir(self, history_dir: str) -> None:
        """切换保存目录（设置页修改保存路径后调用）。

        仅指向新位置的记录文件，旧位置文件保留不动。
        """
        self._dir = history_dir
        self._path = os.path.join(history_dir, HISTORY_FILE_NAME)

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

    def append(self, text: str, time_str: str | None = None) -> bool:
        """新增一条记录并立即写盘；空文本/超长文本忽略。

        相同文本去重：删除旧条目后插入顶部并更新时间。
        """
        text = (text or "").strip()
        if not text or len(text) > MAX_TEXT_LEN:
            return False
        entry = {
            "time": time_str or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "text": text,
        }
        entries = self.load()
        entries = [e for e in entries if e.get("text") != text]
        entries.insert(0, entry)
        del entries[self._max:]
        self._write(entries)
        return True

    def clear(self) -> bool:
        """删除所有历史记录并删除文件，成功返回 True。"""
        try:
            if os.path.exists(self._path):
                os.remove(self._path)
            return True
        except OSError:
            return False

    def remove(self, text: str) -> bool:
        """删除指定文本的记录（记录按全文去重，文本即主键）。

        无匹配记录返回 False；成功重写文件返回 True。
        """
        entries = self.load()
        remaining = [e for e in entries if e.get("text") != text]
        if len(remaining) == len(entries):
            return False
        self._write(remaining)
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


def extract_clipboard_text(mime) -> str:
    """从剪贴板 mime 数据提取要记录的文本。

    优先文本；复制文件（CF_HDROP → urls）时取本地路径按行连接。
    非文本/非本地文件返回空串（不记录）。

    注意不能用 hasText() 判定文本：Qt 会从 text/uri-list 合成 text()
    （复制文件时返回 file:/// 原始 url 串），须检查 text/plain 是否
    真实存在。
    """
    try:
        if "text/plain" in mime.formats():
            return (mime.text() or "").strip()
        if mime.hasUrls():
            paths = [url.toLocalFile() for url in mime.urls()
                     if isinstance(url, QUrl) and url.isLocalFile()]
            return "\n".join(p for p in paths if p).strip()
    except RuntimeError:
        pass
    return ""


class ClipboardMonitor(QObject):
    """剪贴板监听器：记录系统剪贴板文字内容到 ClipboardHistoryStore。"""

    #: 有新记录写入时发射（供已打开的窗口刷新列表）
    entry_added = Signal()

    #: dataChanged 后的延迟读取（ms）：规避部分程序的延迟渲染，
    #: 顺带把密集触发改成只读最后一次
    READ_DELAY_MS = 200

    def __init__(self, store: ClipboardHistoryStore, config, parent=None):
        super().__init__(parent)
        self._store = store
        self._config = config
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.READ_DELAY_MS)
        self._timer.timeout.connect(self._read_clipboard)

        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.dataChanged.connect(self._on_data_changed)

    def _on_data_changed(self):
        """剪贴板变化 → 重启延迟定时器（节流）。"""
        self._timer.start()

    def _read_clipboard(self):
        """延迟读取剪贴板并写入历史（禁用时跳过）。"""
        if not self._config.clipboard_enabled:
            return
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return
        try:
            mime = clipboard.mimeData()
        except RuntimeError:
            return
        if mime is None:
            return
        text = extract_clipboard_text(mime)
        if text and self._store.append(text):
            self.entry_added.emit()
