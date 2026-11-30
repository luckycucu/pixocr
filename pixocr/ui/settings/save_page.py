"""
保存设置页：默认路径 / 默认格式 / 自动保存(历史记录)
"""
import os

from PySide6.QtCore import Qt, QT_TRANSLATE_NOOP
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QGridLayout,
    QCheckBox, QFileDialog, QFrame, QLabel, QWidget,
    QDialog, QToolButton, QSizePolicy,
)

from pixocr.utils.config import AppConfig
from pixocr.utils.utils import render_filename, format_ext
from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_nav_icons
from pixocr.ui.settings.page_base import (
    BaseSettingsPage, make_unit_box, NoWheelComboBox, NoWheelSpinBox,
)


# 文件名变量规则（「查看」弹窗展示）：
# 变量名语言无关不翻译，说明整条独立翻译（QT_TRANSLATE_NOOP 逐条成键），
# 弹窗内以变量-说明两列网格排版保证纵向对齐（替代原空格手排的多行整块文案）
_VAR_INTRO = QT_TRANSLATE_NOOP("SaveRulesDialog", "$...$ 块内支持以下变量：")
_VAR_EXAMPLE = QT_TRANSLATE_NOOP("SaveRulesDialog", "例如：")
_VAR_ROWS = (
    ("%Y %m %d %H %M %S %f",
     QT_TRANSLATE_NOOP("SaveRulesDialog", "年，月，日，时，分，秒，微秒")),
    ("%width", QT_TRANSLATE_NOOP("SaveRulesDialog", "图片宽度（像素）")),
    ("%height", QT_TRANSLATE_NOOP("SaveRulesDialog", "图片高度（像素）")),
    ("%os", QT_TRANSLATE_NOOP("SaveRulesDialog", "操作系统名称")),
    ("%username", QT_TRANSLATE_NOOP("SaveRulesDialog", "当前用户名")),
    ("%uuid", QT_TRANSLATE_NOOP("SaveRulesDialog", "随机 uuid 字符串")),
    ("%timestampS", QT_TRANSLATE_NOOP("SaveRulesDialog", "时间戳（秒）")),
    ("%timestampMS", QT_TRANSLATE_NOOP("SaveRulesDialog", "时间戳（毫秒）")),
)
# 示例模板与渲染结果为字面量，各语言一致，不翻译
_EXAMPLE_TEXT = "PixOCR_$%os_%Y%m%d_%H%M%S_%f$ → PixOCR_windows_20260815_101647_438"


class SaveRulesDialog(QDialog):
    """文件名变量规则说明弹窗。

    外观参考「模型信息」弹窗（ModelInfoDialog）：frameless 圆角 +
    自定义标题栏 + 信息卡片；变量-说明两列网格纵向对齐，内容较短不滚动；
    内容文本（引导行/变量名/说明/示例）均可鼠标选中复制。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        # frameless 后标题由自绘标题栏展示，windowTitle 供辅助功能等场景
        self.setWindowTitle(self.tr("规则说明"))
        self.setObjectName("saveRulesDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(460)
        self.setStyleSheet(style.get_component("save_rules_dialog"))
        self._build()

    # ── 构建 ──
    def _build(self):
        root = QFrame()
        root.setObjectName("infoRoot")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(8)

        # ── 标题栏（frameless 自绘：标题 + 关闭按钮） ──
        title_bar = QFrame()
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(0, 0, 0, 0)
        lbl_title = QLabel(self.tr("规则说明"))
        lbl_title.setObjectName("infoTitle")
        btn_close = QToolButton()
        btn_close.setObjectName("infoClose")
        btn_close.setIcon(QIcon(get_nav_icons()["setting_action_close"]))
        btn_close.setFixedSize(26, 26)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.reject)
        tb.addWidget(lbl_title)
        tb.addStretch(1)
        tb.addWidget(btn_close)
        outer.addWidget(title_bar)

        # ── 信息卡片：引导行 + 变量-说明两列网格（纵向对齐）+ 示例框 ──
        card = QFrame()
        card.setObjectName("infoCard")
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(14, 12, 14, 12)
        card_lay.setSpacing(10)

        lbl_intro = QLabel(self.tr(_VAR_INTRO))
        lbl_intro.setObjectName("infoIntro")
        lbl_intro.setTextInteractionFlags(Qt.TextSelectableByMouse)
        card_lay.addWidget(lbl_intro)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        for row, (name, desc) in enumerate(_VAR_ROWS):
            lbl_name = QLabel(name)
            lbl_name.setObjectName("infoVarName")
            lbl_name.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lbl_desc = QLabel(self.tr(desc))
            lbl_desc.setObjectName("infoVarDesc")
            lbl_desc.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(lbl_name, row, 0, Qt.AlignLeft | Qt.AlignVCenter)
            grid.addWidget(lbl_desc, row, 1, Qt.AlignLeft | Qt.AlignVCenter)
        grid.setColumnStretch(1, 1)
        card_lay.addLayout(grid)

        box = QFrame()
        box.setObjectName("infoExampleBox")
        box_lay = QVBoxLayout(box)
        box_lay.setContentsMargins(10, 8, 10, 8)
        lbl_example = QLabel(self.tr(_VAR_EXAMPLE) + _EXAMPLE_TEXT)
        lbl_example.setObjectName("infoExampleText")
        lbl_example.setWordWrap(True)
        lbl_example.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box_lay.addWidget(lbl_example)
        card_lay.addWidget(box)
        outer.addWidget(card)

        # ── 底部按钮 ──
        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_ok = QPushButton(self.tr("关闭"))
        btn_ok.setObjectName("infoBtn")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_ok)
        outer.addLayout(btns)


class SavePage(BaseSettingsPage):
    """保存"""

    _title = QT_TRANSLATE_NOOP("SavePage", "保存")

    def _create_form(self, title: str):
        """保存设置项较多：在滚动区内构建表单，防止超出固定对话框高度"""
        return super()._create_form(title, scroll=True)

    def _build(self):
        # ── 默认保存 ──
        path_layout = QHBoxLayout()
        path_layout.setSpacing(8)
        self.edit_save_path = QLineEdit()
        self.btn_browse = QPushButton(self.tr("浏览..."))
        path_layout.addWidget(self.edit_save_path, 1)
        path_layout.addWidget(self.btn_browse)
        self._form.addRow(self.tr("默认路径:"), path_layout)

        self.combo_format = NoWheelComboBox()
        self.combo_format.addItems(["PNG", "JPG", "BMP"])
        self._form.addRow(self.tr("默认格式:"), self.combo_format)

        self.edit_filename = QLineEdit()
        self._form.addRow(self.tr("文件名格式:"), self.edit_filename)

        self.edit_preview = QLineEdit()
        self.edit_preview.setReadOnly(True)
        self.edit_preview.setPlaceholderText(self.tr("预览名称将显示在这里"))
        self._form.addRow(self.tr("预览:"), self.edit_preview)

        # 规则说明收纳进弹窗：行内仅保留「查看」入口（按钮定宽，与表单行对齐）
        self.btn_rules = QPushButton(self.tr("查看"))
        self.btn_rules.setCursor(Qt.PointingHandCursor)
        self.btn_rules.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._form.addRow(self.tr("规则说明:"), self.btn_rules)

        # ── 自动保存（分割线） ──
        line = QFrame()
        line.setObjectName("sectionLine")
        line.setFixedHeight(1)
        self._form.addRow(line)

        self.check_history = QCheckBox(self.tr("自动保存"))
        self._form.addRow(self.check_history)

        self.combo_mode = NoWheelComboBox()
        self.combo_mode.addItem(self.tr("按数量"))
        self.combo_mode.addItem(self.tr("按天数"))
        self._form.addRow(self.tr("自动保存方式:"), self.combo_mode)

        self.spin_history_count = NoWheelSpinBox()
        self.spin_history_count.setRange(10, 200)
        self.row_count = self._wrap_row(
            make_unit_box(self.spin_history_count, self.tr("张"))
        )
        self._form.addRow(self.tr("自动保存数量:"), self.row_count)

        self.spin_history_days = NoWheelSpinBox()
        self.spin_history_days.setRange(1, 365)
        self.row_days = self._wrap_row(
            make_unit_box(self.spin_history_days, self.tr("天"))
        )
        self._form.addRow(self.tr("自动保存天数:"), self.row_days)

        auto_path_layout = QHBoxLayout()
        auto_path_layout.setSpacing(8)
        self.edit_auto_path = QLineEdit()
        self.btn_auto_browse = QPushButton(self.tr("浏览..."))
        auto_path_layout.addWidget(self.edit_auto_path, 1)
        auto_path_layout.addWidget(self.btn_auto_browse)
        self._form.addRow(self.tr("自动保存目录:"), auto_path_layout)

    def _load(self):
        self.edit_save_path.setText(self.config.save_path)
        self.edit_save_path.setCursorPosition(0)
        self.combo_format.setCurrentText(self.config.save_format)
        self.edit_filename.setText(self.config.filename_format)
        self._update_preview()
        self.check_history.setChecked(self.config.history_enabled)
        self.combo_mode.setCurrentIndex(
            0 if self.config.history_cleanup_mode == "count" else 1
        )
        self.spin_history_count.setValue(self.config.history_max_count)
        self.spin_history_days.setValue(self.config.history_max_days)
        self.edit_auto_path.setText(self.config.history_dir)
        self.edit_auto_path.setCursorPosition(0)
        self._apply_mode_visibility()
        self._apply_enabled()

    def _connect(self):
        self.edit_save_path.editingFinished.connect(self._on_path_edited)
        self.btn_browse.clicked.connect(self._browse_path)
        self.combo_format.currentTextChanged.connect(self._make_str("save/format"))
        self.combo_format.currentTextChanged.connect(lambda _: self._update_preview())
        self.edit_filename.textChanged.connect(self._on_filename_changed)
        self.edit_filename.textChanged.connect(
            self._make_str("save/filename_format")
        )
        self.btn_rules.clicked.connect(self._show_rules)
        self.check_history.toggled.connect(self._on_history_toggled)
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        self.spin_history_count.valueChanged.connect(self._make_int("history/max_count"))
        self.spin_history_days.valueChanged.connect(self._make_int("history/max_days"))
        self.edit_auto_path.editingFinished.connect(self._on_auto_path_edited)
        self.btn_auto_browse.clicked.connect(self._browse_auto_path)

    # ── 状态联动 ──

    @staticmethod
    def _wrap_row(box: QHBoxLayout) -> QWidget:
        """将子布局包成显式 widget，使其成为表单行的 field，供 setRowVisible 使用"""
        w = QWidget()
        w.setLayout(box)
        return w

    # 预览用示例分辨率，展示 %width/%height 效果
    _PREVIEW_W, _PREVIEW_H = 1920, 1080

    def _on_filename_changed(self, text):
        self._update_preview(text)

    def _update_preview(self, text=None):
        template = self.edit_filename.text() if text is None else text
        name = render_filename(
            template, width=self._PREVIEW_W, height=self._PREVIEW_H
        )
        preview = f"{name}.{format_ext(self.config.save_format)}"
        self.edit_preview.setText(preview)
        self.edit_preview.setCursorPosition(0)

    def _apply_mode_visibility(self):
        by_count = self.combo_mode.currentIndex() == 0
        self._form.setRowVisible(self.row_count, by_count)
        self._form.setRowVisible(self.row_days, not by_count)

    def _apply_enabled(self):
        enabled = self.check_history.isChecked()
        self.combo_mode.setEnabled(enabled)
        self.spin_history_count.setEnabled(enabled)
        self.spin_history_days.setEnabled(enabled)
        self.edit_auto_path.setEnabled(enabled)
        self.btn_auto_browse.setEnabled(enabled)

    def _on_history_toggled(self, checked):
        self._apply("history/enabled", bool(checked))
        self._apply_enabled()

    def _on_mode_changed(self, index):
        self._apply("history/cleanup_mode", "count" if index == 0 else "days")
        self._apply_mode_visibility()

    # ── 规则说明弹窗 ──

    def _show_rules(self):
        SaveRulesDialog(self).exec()

    # ── 默认路径 ──

    def _on_path_edited(self):
        text = self.edit_save_path.text().strip()
        if text:
            self.config.save_path = text
            self.changed.emit()

    def _browse_path(self):
        start = self.edit_save_path.text().strip() or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, self.tr("选择保存目录"), start)
        if path:
            self.edit_save_path.setText(path)
            self._on_path_edited()

    # ── 自动保存目录 ──

    def _on_auto_path_edited(self):
        text = self.edit_auto_path.text().strip()
        if text:
            self.config.set("history/path", text)
            self.changed.emit()

    def _browse_auto_path(self):
        start = self.edit_auto_path.text().strip() or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, self.tr("选择自动保存目录"), start)
        if path:
            self.edit_auto_path.setText(path)
            self._on_auto_path_edited()

    def _get_reset_keys(self) -> tuple:
        return (
            "save/path", "save/format", "save/filename_format",
            "history/enabled", "history/max_count", "history/max_days",
            "history/cleanup_mode", "history/path",
        )