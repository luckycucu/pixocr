"""
剪贴板设置页：记录开关、保存路径、保留数量、清除记录
"""
import os

from PySide6.QtCore import Qt, QT_TRANSLATE_NOOP
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton,
)

from pixocr.utils.clipboard_history import ClipboardHistoryStore
from pixocr.ui.styles import style
from pixocr.ui.settings.page_base import BaseSettingsPage, NoWheelSpinBox, make_unit_box


class ClipboardPage(BaseSettingsPage):
    """剪贴板"""

    _title = QT_TRANSLATE_NOOP("ClipboardPage", "剪贴板")

    def _build(self):
        self._add_section_header(self.tr("剪贴板记录"))

        self.check_enabled = QCheckBox(self.tr("启用剪贴板记录"))
        self.check_enabled.setToolTip(
            self.tr("关闭后暂停记录剪贴板，已有记录仍可查看"))
        self._form.addRow(self.check_enabled)

        history_dir_layout = QHBoxLayout()
        history_dir_layout.setSpacing(8)
        self.edit_history_dir = QLineEdit()
        self.btn_history_browse = QPushButton(self.tr("浏览..."))
        history_dir_layout.addWidget(self.edit_history_dir, 1)
        history_dir_layout.addWidget(self.btn_history_browse)
        self._form.addRow(self.tr("保存路径:"), history_dir_layout)

        self.spin_max = NoWheelSpinBox()
        self.spin_max.setRange(10, 10000)
        self.spin_max.setSingleStep(50)
        self.spin_max.setToolTip(self.tr("超出上限的旧记录将自动删除"))
        self._form.addRow(
            self.tr("记录数量上限:"),
            make_unit_box(self.spin_max, self.tr("条")),
        )

        self.btn_clear = QPushButton(self.tr("清除剪贴板记录"))
        self.btn_clear.setObjectName("btnClearHistory")
        self.btn_clear.setStyleSheet(
            "QPushButton { color: #e74c3c; }"
            "QPushButton:hover { background-color: #fdecea; }"
        )
        self.btn_clear.clicked.connect(self._on_clear)
        self._form.addRow(self.btn_clear)

    def _add_section_header(self, text: str):
        """小节标题行（整行跨列）"""
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        lbl.setStyleSheet(style.get_component("hotkey_section"))
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._form.addRow(lbl)

    def _load(self):
        self.check_enabled.blockSignals(True)
        self.check_enabled.setChecked(self.config.clipboard_enabled)
        self.check_enabled.blockSignals(False)

        self.edit_history_dir.blockSignals(True)
        self.edit_history_dir.setText(self.config.clipboard_history_dir)
        self.edit_history_dir.setCursorPosition(0)
        self.edit_history_dir.blockSignals(False)

        self.spin_max.blockSignals(True)
        self.spin_max.setValue(self.config.clipboard_max_count)
        self.spin_max.blockSignals(False)

    def _connect(self):
        self.check_enabled.toggled.connect(
            self._make_check("clipboard/enabled"))
        self.edit_history_dir.editingFinished.connect(
            self._on_history_dir_edited)
        self.btn_history_browse.clicked.connect(self._browse_history_dir)
        self.spin_max.valueChanged.connect(
            self._make_int("clipboard/max_count"))

    def _get_reset_keys(self) -> tuple:
        return ("clipboard/enabled", "clipboard/history_dir",
                "clipboard/max_count")

    def _on_history_dir_edited(self):
        text = self.edit_history_dir.text().strip()
        if text and text != self.config.clipboard_history_dir:
            self.config.clipboard_history_dir = text
            self.changed.emit()

    def _browse_history_dir(self):
        start = self.edit_history_dir.text().strip() or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(
            self, self.tr("选择剪贴板历史记录目录"), start
        )
        if path:
            self.edit_history_dir.setText(path)
            self._on_history_dir_edited()

    def _on_clear(self):
        reply = QMessageBox.question(
            self,
            self.tr("清除剪贴板记录"),
            self.tr("确定要删除所有剪贴板记录吗？此操作不可撤销。"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        if ClipboardHistoryStore(self.config.clipboard_history_dir).clear():
            QMessageBox.information(
                self, self.tr("清除完成"), self.tr("剪贴板记录已清除。")
            )
        else:
            QMessageBox.warning(
                self, self.tr("清除失败"), self.tr("无法删除历史记录文件，请检查目录权限。")
            )
