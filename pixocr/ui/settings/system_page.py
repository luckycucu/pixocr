"""
系统设置页：界面语言、界面主题、开机自启、关于
"""
from PySide6.QtCore import QT_TRANSLATE_NOOP, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from pixocr import __build_date__, __version__
from pixocr.utils.config import AUTO, AppConfig
from pixocr.utils.i18n import LANGUAGES
from pixocr.utils.utils import set_autostart
from pixocr.ui.app_icon import logo_pixmap
from pixocr.ui.settings.page_base import BaseSettingsPage, NoWheelComboBox

# 界面主题选项：data = 主题键（auto=跟随系统，其余为 style._STYLE_MODULES 注册名）
_THEMES = (
    (AUTO, QT_TRANSLATE_NOOP("SystemPage", "自动（跟随系统）")),
    ("light", QT_TRANSLATE_NOOP("SystemPage", "浅色")),
    ("dark", QT_TRANSLATE_NOOP("SystemPage", "深色")),
)

# 关于分组固定信息（仓库 / Issue 地址与协议名，不参与翻译）
_APP_NAME = "PixOCR"
_REPO_URL = "https://github.com/luckycucu/pixocr"
_ISSUES_URL = _REPO_URL + "/issues"
_LICENSE_NAME = "Apache-2.0 license"


def _version_text():
    """关于页的版本号文案：1.1.0 (build 2026-10-10)。

    与 _APP_NAME / _LICENSE_NAME 同属数据而非文案，不参与翻译——两种语言下
    写法一致。构建日期缺失时只显示版本号，不留空括号。
    """
    if not __build_date__:
        return __version__
    return f"{__version__} (build {__build_date__})"


class SystemPage(BaseSettingsPage):
    """系统"""

    _title = QT_TRANSLATE_NOOP("SystemPage", "系统")

    def _build(self):
        # ── 界面语言（auto=跟随系统；具体语言名保持各语言原生写法，不参与翻译） ──
        self.combo_language = NoWheelComboBox()
        self.combo_language.addItem(self.tr("自动（跟随系统）"), AUTO)
        for code, label in LANGUAGES:
            self.combo_language.addItem(label, code)
        self.combo_language.setToolTip(self.tr("切换后立即生效"))
        self._form.addRow(self.tr("界面语言:"), self.combo_language)

        self.combo_theme = NoWheelComboBox()
        for key, label in _THEMES:
            self.combo_theme.addItem(self.tr(label), key)
        self.combo_theme.setToolTip(self.tr("切换后立即生效"))
        self._form.addRow(self.tr("界面主题:"), self.combo_theme)

        self.check_autostart = QCheckBox(self.tr("开机自动启动"))
        self._form.addRow(self.check_autostart)

        self._build_about()

    # ==================== 关于分组 ====================

    def _build_about(self):
        """表单下方「关于」分组：分隔线 + 小标题 + 信息卡片

        卡片上半：左侧 Logo，右侧依次应用名 / 简介 / 版本号 / 开源地址 / 开源协议；
        卡片下半：两行反馈引导（提 issue / 给 Star），整句可点击，跳转对应 GitHub 页面。
        """
        box = QVBoxLayout()
        box.setContentsMargins(0, 6, 0, 0)
        box.setSpacing(8)

        line = QFrame()
        line.setObjectName("sectionLine")
        line.setFixedHeight(1)
        box.addWidget(line)

        title = QLabel(self.tr("关于"))
        title.setObjectName("aboutSectionTitle")
        box.addWidget(title)

        card = QFrame()
        card.setObjectName("aboutCard")
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(14, 12, 14, 12)
        card_lay.setSpacing(8)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(14)

        logo = QLabel()
        logo.setObjectName("aboutLogo")
        logo.setPixmap(logo_pixmap(44))
        logo.setFixedSize(44, 44)
        logo.setScaledContents(True)
        head.addWidget(logo, 0, Qt.AlignTop)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(1, 1)

        name = QLabel(_APP_NAME)
        name.setObjectName("aboutName")
        grid.addWidget(name, 0, 0, 1, 2, Qt.AlignLeft)

        summary = QLabel(self.tr("桌面OCR工具，支持截图、贴图与翻译"))
        summary.setObjectName("aboutSummary")
        grid.addWidget(summary, 1, 0, 1, 2, Qt.AlignLeft)

        license_badge = QLabel(_LICENSE_NAME)
        license_badge.setObjectName("aboutLicense")

        repo_link = self._make_link(
            _REPO_URL, _REPO_URL, self.tr("在浏览器中打开项目主页")
        )
        rows = (
            (self.tr("版本号:"), QLabel(_version_text())),
            (self.tr("开源地址:"), repo_link),
            (self.tr("开源协议:"), license_badge),
        )
        grid.setRowMinimumHeight(2, 6)

        for row, (key, value) in enumerate(rows, start=3):
            lbl_key = QLabel(key)
            lbl_key.setObjectName("aboutKey")
            grid.addWidget(lbl_key, row, 0, Qt.AlignLeft | Qt.AlignVCenter)
            if not value.objectName():
                value.setObjectName("aboutValue")
            grid.addWidget(value, row, 1, Qt.AlignLeft | Qt.AlignVCenter)

        head.addLayout(grid, 1)
        card_lay.addLayout(head)

        # 反馈引导：整句可点击（弱调文字 → 悬停变强调色）
        card_lay.addWidget(self._make_link(
            _ISSUES_URL,
            self.tr("如果遇到问题，请到 GitHub 提交 issue 反馈。"),
            self.tr("在浏览器中打开 Issue 页面"),
            "aboutTip",
        ))
        card_lay.addWidget(self._make_link(
            _REPO_URL,
            self.tr("如果有帮助，欢迎到 GitHub 仓库给个 Star！"),
            self.tr("在浏览器中打开项目主页"),
            "aboutTip",
        ))

        box.addWidget(card)

        holder = QWidget()
        holder.setObjectName("aboutBlock")
        holder.setLayout(box)
        self.add_after_form(holder)

    def _make_link(self, url: str, text: str, tip: str,
                   object_name: str = "aboutLink") -> QPushButton:
        """链接样式按钮：无底无边框，点击后交给系统默认浏览器打开 url"""
        btn = QPushButton(text)
        btn.setObjectName(object_name)
        btn.setFlat(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setToolTip(tip)
        btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        btn.clicked.connect(lambda checked=False, target=url: self._open_url(target))
        return btn

    @staticmethod
    def _open_url(url: str):
        """用系统默认浏览器打开指定地址"""
        QDesktopServices.openUrl(QUrl(url))

    def _load(self):
        self.combo_language.blockSignals(True)
        index = self.combo_language.findData(self.config.language)
        self.combo_language.setCurrentIndex(max(0, index))
        self.combo_language.blockSignals(False)

        self.combo_theme.blockSignals(True)
        index = self.combo_theme.findData(self.config.theme)
        self.combo_theme.setCurrentIndex(max(0, index))
        self.combo_theme.blockSignals(False)
        self.check_autostart.blockSignals(True)
        self.check_autostart.setChecked(self.config.autostart)
        self.check_autostart.blockSignals(False)

    def _connect(self):
        self.combo_language.currentIndexChanged.connect(self._on_language_changed)
        self.combo_theme.currentIndexChanged.connect(self._on_theme_changed)
        self.check_autostart.toggled.connect(self._on_autostart)

    def _get_reset_keys(self) -> tuple:
        return ("general/language", "appearance/theme", "autostart")

    def _on_language_changed(self, index: int):
        lang = self.combo_language.itemData(index)
        if lang and lang != self.config.language:
            self.config.language = lang
            self.changed.emit()

    def _on_theme_changed(self, index: int):
        theme = self.combo_theme.itemData(index)
        if theme and theme != self.config.theme:
            self.config.theme = theme
            self.changed.emit()

    def _on_autostart(self, checked: bool):
        if self._loading:
            return
        self.config.autostart = checked
        set_autostart(checked)
        self.changed.emit()
