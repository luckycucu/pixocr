"""
OCR 设置页：框选样式、推理模式、方向识别模型开关、
文本框阈值、线程数、历史记录管理。

模型的选择与下载在「OCR模型」页（ocr_model_page.py）管理。
"""
import os

from PySide6.QtCore import Qt, QT_TRANSLATE_NOOP
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton,
)

from pixocr.utils.ocr_history import OcrHistoryStore
from pixocr.ui.styles import style
from pixocr.ui.widgets.color_setting_widget import ColorSettingWidget
from pixocr.ui.settings.page_base import (
    BaseSettingsPage, NoWheelComboBox, NoWheelDoubleSpinBox,
    NoWheelSpinBox, make_unit_box,
)

_cpu_count = os.cpu_count() or 4
_thread_options = [0] + list(range(1, _cpu_count + 1))

# 推理模式：(配置值, 显示名)
_BACKENDS = (
    ("inprocess", QT_TRANSLATE_NOOP("OcrPage", "进程内（常驻模型，识别快）")),
    ("subprocess", QT_TRANSLATE_NOOP("OcrPage", "子进程（识别后释放内存）")),
)


class OcrPage(BaseSettingsPage):
    """OCR"""

    _title = QT_TRANSLATE_NOOP("OcrPage", "OCR")

    def _create_form(self, title: str):
        return super()._create_form(title, scroll=True)

    def _build(self):
        self._add_section_header(self.tr("框选样式"))

        self.color_select = ColorSettingWidget(QColor("#4096ff"))
        self.color_select.setToolTip(self.tr("OCR 手动框选的边框颜色"))
        self._form.addRow(self.tr("选框颜色:"), self.color_select)

        self.spin_select_width = NoWheelSpinBox()
        self.spin_select_width.setRange(1, 10)
        self.spin_select_width.setValue(2)
        self.spin_select_width.setToolTip(self.tr("OCR 手动框选的边框宽度"))
        self._form.addRow(self.tr("选框宽度:"), self.spin_select_width)

        self.check_smart_select = QCheckBox(self.tr("启用智能选框"))
        self.check_smart_select.setToolTip(
            self.tr("框选时悬停自动高亮窗口/控件，单击即可选中（默认关闭）"))
        self._form.addRow(self.check_smart_select)

        self.check_magnifier = QCheckBox(self.tr("启用放大镜"))
        self.check_magnifier.setToolTip(
            self.tr("框选时显示放大镜辅助精确选择（默认关闭）"))
        self._form.addRow(self.check_magnifier)

        self._add_section_header(self.tr("引擎"))

        self.combo_backend = NoWheelComboBox()
        for value, label in _BACKENDS:
            self.combo_backend.addItem(self.tr(label), value)
        self.combo_backend.setToolTip(self.tr(
            "进程内：模型常驻内存，首次识别后每次识别都很快；"
            "子进程：每次识别单独起进程，结束后释放全部内存（每次略慢）"))
        self._form.addRow(self.tr("推理模式:"), self.combo_backend)

        self.check_use_cls = QCheckBox(self.tr("使用方向识别模型"))
        self.check_use_cls.setToolTip(self.tr("自动检测文字方向并旋转（0°/180°）"))
        self._form.addRow(self.check_use_cls)

        self.check_dark_convert = QCheckBox(self.tr("深色截图自动转换"))
        self.check_dark_convert.setToolTip(
            self.tr("识别前自动检测深色主题截图并转换为浅色，提高深色界面识别率"))
        self._form.addRow(self.check_dark_convert)

        self.spin_text_score = NoWheelDoubleSpinBox()
        self.spin_text_score.setDecimals(2)
        self.spin_text_score.setRange(0.10, 0.99)
        self.spin_text_score.setSingleStep(0.05)
        self.spin_text_score.setStepType(NoWheelDoubleSpinBox.StepType.AdaptiveDecimalStepType)
        self.spin_text_score.setToolTip(self.tr("低于此分数的文本框将被过滤"))
        self._form.addRow(self.tr("文本框阈值:"), self.spin_text_score)

        self.combo_threads = NoWheelComboBox()
        for n in _thread_options:
            label = self.tr("自动") if n == 0 else str(n)
            self.combo_threads.addItem(label, n)
        self.combo_threads.setToolTip(self.tr("推理并行线程数"))
        self._form.addRow(self.tr("推理线程数:"), self.combo_threads)

        self._add_section_header(self.tr("历史记录"))

        history_dir_layout = QHBoxLayout()
        history_dir_layout.setSpacing(8)
        self.edit_history_dir = QLineEdit()
        self.btn_history_browse = QPushButton(self.tr("浏览..."))
        history_dir_layout.addWidget(self.edit_history_dir, 1)
        history_dir_layout.addWidget(self.btn_history_browse)
        self._form.addRow(self.tr("保存路径:"), history_dir_layout)

        self.spin_history_max = NoWheelSpinBox()
        self.spin_history_max.setRange(1, 1000000)
        self.spin_history_max.setSingleStep(100)
        self.spin_history_max.setToolTip(self.tr("超出上限的旧记录将自动删除"))
        self._form.addRow(
            self.tr("保存数量:"),
            make_unit_box(self.spin_history_max, self.tr("条")),
        )

        self.btn_clear_history = QPushButton(self.tr("清除所有历史记录"))
        self.btn_clear_history.setObjectName("btnClearHistory")
        self.btn_clear_history.setStyleSheet(
            "QPushButton { color: #e74c3c; }"
            "QPushButton:hover { background-color: #fdecea; }"
        )
        self.btn_clear_history.clicked.connect(self._on_clear_history)
        self._form.addRow(self.btn_clear_history)

    def _add_section_header(self, text: str):
        """小节标题行（整行跨列）"""
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        lbl.setStyleSheet(style.get_component("hotkey_section"))
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._form.addRow(lbl)

    def _load(self):
        self.color_select.set_color_display(
            QColor(self.config.get_str("ocr/select_color") or "#4096ff"))

        self.spin_select_width.blockSignals(True)
        self.spin_select_width.setValue(
            self.config.get_int("ocr/select_width") or 2)
        self.spin_select_width.blockSignals(False)

        self.check_smart_select.blockSignals(True)
        self.check_smart_select.setChecked(self.config.ocr_smart_select_enabled)
        self.check_smart_select.blockSignals(False)

        self.check_magnifier.blockSignals(True)
        self.check_magnifier.setChecked(self.config.ocr_magnifier_enabled)
        self.check_magnifier.blockSignals(False)

        self.combo_backend.blockSignals(True)
        idx = self.combo_backend.findData(self.config.ocr_backend)
        self.combo_backend.setCurrentIndex(max(0, idx))
        self.combo_backend.blockSignals(False)

        self.check_use_cls.blockSignals(True)
        self.check_use_cls.setChecked(self.config.ocr_use_cls)
        self.check_use_cls.blockSignals(False)

        self.check_dark_convert.blockSignals(True)
        self.check_dark_convert.setChecked(self.config.ocr_dark_convert)
        self.check_dark_convert.blockSignals(False)

        self.spin_text_score.blockSignals(True)
        self.spin_text_score.setValue(self.config.ocr_text_score)
        self.spin_text_score.blockSignals(False)

        self.combo_threads.blockSignals(True)
        index = self.combo_threads.findData(self.config.ocr_num_threads)
        self.combo_threads.setCurrentIndex(max(0, index))
        self.combo_threads.blockSignals(False)

        self.edit_history_dir.blockSignals(True)
        self.edit_history_dir.setText(self.config.ocr_history_dir)
        self.edit_history_dir.setCursorPosition(0)
        self.edit_history_dir.blockSignals(False)

        self.spin_history_max.blockSignals(True)
        self.spin_history_max.setValue(self.config.ocr_history_max_entries)
        self.spin_history_max.blockSignals(False)

    def _connect(self):
        self.color_select.color_changed.connect(self._on_select_color)
        self.spin_select_width.valueChanged.connect(self._on_select_width)
        self.check_smart_select.toggled.connect(
            self._make_check("ocr/smart_select_enabled"))
        self.check_magnifier.toggled.connect(
            self._make_check("ocr/magnifier_enabled"))
        self.combo_backend.currentIndexChanged.connect(self._on_backend_changed)
        self.check_use_cls.toggled.connect(self._make_check("ocr/use_cls"))
        self.check_dark_convert.toggled.connect(self._make_check("ocr/dark_convert"))
        self.spin_text_score.valueChanged.connect(self._on_text_score_changed)
        self.combo_threads.currentIndexChanged.connect(self._on_threads_changed)
        self.edit_history_dir.editingFinished.connect(self._on_history_dir_edited)
        self.btn_history_browse.clicked.connect(self._browse_history_dir)
        self.spin_history_max.valueChanged.connect(self._on_history_max_changed)

    def _get_reset_keys(self) -> tuple:
        return (
            "ocr/backend", "ocr/use_cls", "ocr/text_score",
            "ocr/num_threads", "ocr/dark_convert", "ocr/history_dir",
            "ocr/history_max_entries", "ocr/select_color", "ocr/select_width",
            "ocr/smart_select_enabled", "ocr/magnifier_enabled", "ocr/layout",
        )

    def _on_select_color(self, color):
        self.config.ocr_select_color = color
        self.changed.emit()

    def _on_select_width(self, value: int):
        if value != self.config.ocr_select_width:
            self.config.ocr_select_width = value
            self.changed.emit()

    def _on_backend_changed(self, index: int):
        backend = self.combo_backend.itemData(index)
        if backend and backend != self.config.ocr_backend:
            self.config.ocr_backend = backend
            self.changed.emit()

    def _on_text_score_changed(self, value: float):
        if abs(value - self.config.ocr_text_score) > 0.001:
            self.config.ocr_text_score = value
            self.changed.emit()

    def _on_threads_changed(self, index: int):
        n = self.combo_threads.itemData(index)
        if n is not None and n != self.config.ocr_num_threads:
            self.config.ocr_num_threads = n
            self.changed.emit()

    def _on_history_dir_edited(self):
        text = self.edit_history_dir.text().strip()
        if text:
            self.config.ocr_history_dir = text
            self.changed.emit()

    def _browse_history_dir(self):
        start = self.edit_history_dir.text().strip() or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(
            self, self.tr("选择OCR历史记录目录"), start
        )
        if path:
            self.edit_history_dir.setText(path)
            self._on_history_dir_edited()

    def _on_history_max_changed(self, value: int):
        if value != self.config.ocr_history_max_entries:
            self.config.ocr_history_max_entries = value
            self.changed.emit()

    def _on_clear_history(self):
        reply = QMessageBox.question(
            self,
            self.tr("清除历史记录"),
            self.tr("确定要删除所有OCR识别历史记录吗？此操作不可撤销。"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        store = OcrHistoryStore(
            self.config.ocr_history_dir,
            self.config.ocr_history_max_entries,
        )
        if store.clear():
            QMessageBox.information(
                self, self.tr("清除完成"), self.tr("OCR历史记录已清除。")
            )
        else:
            QMessageBox.warning(
                self, self.tr("清除失败"), self.tr("无法删除历史记录文件，请检查目录权限。")
            )
