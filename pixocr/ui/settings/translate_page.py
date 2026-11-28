"""
翻译设置页：管理 OpenAI 兼容大模型服务配置（提供商 / 名称 / API 地址 /
API Key / 模型名称 / 是否思考 / 超时时间）。

顶部为目标语言（模型注册表全部支持语言，LaTeX 除外）与「打开即翻译」
开关；「添加」按钮弹窗新增服务；已添加的服务以卡片列表展示在下方，
每行自带「启用」勾选与「编辑 / 删除」操作（参考主流 API Key 管理列表）。
OCR 翻译面板仅对已启用的服务同时请求并分别展示结果。
"""
from PySide6.QtCore import Qt, QT_TRANSLATE_NOOP, QTimer
from PySide6.QtGui import QFontMetrics, QIcon
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QCheckBox, QFrame, QLabel,
    QLineEdit, QMessageBox, QPushButton, QScrollArea, QToolButton,
    QVBoxLayout, QWidget,
)

from pixocr.core.translate import target_lang_options
from pixocr.ui.settings.page_base import (
    BaseSettingsPage, NoWheelComboBox, NoWheelSpinBox, make_unit_box,
)
from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_nav_icons

# 提供商选项：(显示文本, 配置值)。预留百度 / 有道等扩展，当前仅
# 自定义 OpenAI 兼容接口；配置值保持 "openai" 不变（兼容旧配置）。
# 显示文本用 QT_TRANSLATE_NOOP 标记（tr 的参数为变量，lupdate 无法提取）
_SERVICE_TYPES = (
    (QT_TRANSLATE_NOOP("TranslateProviderDialog", "自定义OpenAI接口"),
     "openai"),
)

# 超时时间默认值（秒），与 core/translate.TIMEOUT 保持一致
_DEFAULT_TIMEOUT = 120


class TranslateProviderDialog(QDialog):
    """新增 / 编辑翻译服务配置弹窗。

    传入 provider 为编辑模式（字段预填），否则为新增模式。

    外观参考「模型信息」弹窗（ModelInfoDialog）：frameless 圆角 +
    自定义标题栏 + 头部卡片（服务类型 / 名称）+ 分组信息卡
    （连接配置 / 请求参数）；校验失败在弹窗内联提示，不再弹 QMessageBox。
    """

    def __init__(self, parent=None, provider: dict | None = None):
        super().__init__(parent)
        provider = provider or {}
        self._title_text = (self.tr("编辑翻译服务") if provider
                            else self.tr("添加翻译服务"))
        # frameless 后标题由自绘标题栏展示，windowTitle 供辅助功能等场景
        self.setWindowTitle(self._title_text)
        self.setObjectName("translateProviderDialog")
        self._height_synced = False  # 首帧后按内容高度校正弹窗高度
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(460)
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            self.setMaximumHeight(
                min(560, int(screen.availableGeometry().height() * 0.8)))
        self.setStyleSheet(style.get_component("translate_provider_dialog"))
        self._build(provider)

    # ── 构建 ──
    def _build(self, provider: dict):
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
        lbl_title = QLabel(self._title_text)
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

        # ── 可滚动主体（默认高度取内容实际高度；仅小屏超限高时兜底滚动） ──
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._body = QWidget()
        body_lay = QVBoxLayout(self._body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(8)
        body_lay.addWidget(self._header_card(provider))
        body_lay.addWidget(self._connection_card(provider))
        body_lay.addWidget(self._request_card(provider))
        body_lay.addStretch(1)
        self._scroll.setWidget(self._body)
        outer.addWidget(self._scroll, 1)

        # ── 内联错误提示（占位固定高度，避免出现/隐藏时按钮跳动） ──
        self.lbl_error = QLabel()
        self.lbl_error.setObjectName("infoError")
        self.lbl_error.setFixedHeight(16)
        outer.addWidget(self.lbl_error)

        # ── 底部按钮 ──
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addStretch(1)
        btn_cancel = QPushButton(self.tr("取消"))
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)
        btn_ok = QPushButton(self.tr("确定"))
        btn_ok.setObjectName("infoBtn")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._on_accept)
        btns.addWidget(btn_ok)
        outer.addLayout(btns)

    def showEvent(self, event):
        super().showEvent(event)
        # 首帧后按内容实际高度抬高滚动区下限：构造期部分控件 sizeHint 偏小
        # （如头部卡片随首次布局才稳定），直接量高会导致首帧底部被裁切；
        # 小屏超出 maximumHeight 时仍由滚动兜底
        if not self._height_synced:
            self._height_synced = True
            QTimer.singleShot(0, self._fit_content_height)

    def _fit_content_height(self):
        need = self._body.sizeHint().height()
        if need > self._scroll.minimumHeight():
            self._scroll.setMinimumHeight(need)
            self.adjustSize()

    def _header_card(self, provider: dict) -> QFrame:
        """头部卡片：翻译图标 + 提供商 / 名称（服务身份字段）。"""
        card = QFrame()
        card.setObjectName("infoHeader")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(8)

        # 提供商（预留百度 / 有道等扩展）
        self.combo_type = NoWheelComboBox()
        self.combo_type.setCursor(Qt.PointingHandCursor)
        for label, data in _SERVICE_TYPES:
            self.combo_type.addItem(self.tr(label), data)
        idx = self.combo_type.findData(provider.get("type") or "openai")
        self.combo_type.setCurrentIndex(max(0, idx))

        self.edit_name = QLineEdit(provider.get("name") or "OpenAI")

        # 左侧图标徽标 + 右侧字段行（键列与分组卡片对齐）
        icon = QLabel()
        icon.setObjectName("infoHeaderIcon")
        icon.setPixmap(QIcon(get_nav_icons()["nav_translate"]).pixmap(22, 22))
        icon.setFixedSize(34, 34)
        icon.setAlignment(Qt.AlignCenter)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(icon, 0, Qt.AlignTop)
        fields = QVBoxLayout()
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setSpacing(8)
        fields.addWidget(self._field_row(self.tr("提供商"), self.combo_type))
        fields.addWidget(self._field_row(self.tr("名称"), self.edit_name))
        row.addLayout(fields, 1)
        lay.addLayout(row)
        return card

    def _connection_card(self, provider: dict) -> QFrame:
        """连接配置卡片：API 地址 / API Key。"""
        card, lay = self._section_card(self.tr("连接配置"))

        self.edit_url = QLineEdit(provider.get("api_url") or "")
        self.edit_url.setPlaceholderText(
            self.tr("例如：http://127.0.0.1:8001/v1"))
        self.edit_url.textEdited.connect(self._clear_invalid)
        lay.addWidget(self._field_row(self.tr("API 地址"), self.edit_url))

        self.edit_key = QLineEdit(provider.get("api_key") or "")
        self.edit_key.setEchoMode(QLineEdit.Password)
        self.edit_key.setPlaceholderText(self.tr("本地服务可留空或填任意值"))
        lay.addWidget(self._field_row(self.tr("API Key"), self.edit_key))
        return card

    def _request_card(self, provider: dict) -> QFrame:
        """请求参数卡片：模型名称 / 超时时间 / 关闭思考。"""
        card, lay = self._section_card(self.tr("请求参数"))

        self.edit_model = QLineEdit(provider.get("model") or "")
        self.edit_model.setPlaceholderText(self.tr("例如：qwen3.5-4b"))
        self.edit_model.textEdited.connect(self._clear_invalid)
        lay.addWidget(self._field_row(self.tr("模型名称"), self.edit_model))

        # 超时时间（秒）
        self.spin_timeout = NoWheelSpinBox()
        self.spin_timeout.setRange(1, 600)
        self.spin_timeout.setValue(int(provider.get("timeout")
                                      or _DEFAULT_TIMEOUT))
        self.spin_timeout.setToolTip(self.tr("单次翻译请求的最长等待时间"))
        timeout_row = QWidget()
        timeout_row.setLayout(make_unit_box(self.spin_timeout, self.tr("秒")))
        lay.addWidget(self._field_row(self.tr("超时时间"), timeout_row))

        # 是否思考：勾选「关闭思考」后请求同时附带两种禁用字段以兼容不同模型
        self.check_thinking = QCheckBox(self.tr("关闭思考"))
        self.check_thinking.setChecked(not provider.get("thinking", True))
        self.check_thinking.setCursor(Qt.PointingHandCursor)
        self.check_thinking.setToolTip(self.tr(
            "不同模型关闭思考的参数不同：勾选后请求会同时附带"
            "thinking=disabled 与 enable_thinking=false 两种字段"))
        # 键列留空占位，勾选框与上方输入框左缘对齐
        lay.addWidget(self._field_row("", self.check_thinking))
        return card

    # ── 通用构件（与 ModelInfoDialog 同名样式） ──
    def _section_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("infoCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(6)
        lbl = QLabel(title)
        lbl.setObjectName("infoSection")
        lay.addWidget(lbl)
        return card, lay

    @staticmethod
    def _field_row(key: str, editor: QWidget) -> QWidget:
        """「键 + 编辑器」信息行：键列固定宽，与模型信息弹窗的键值行对齐。"""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        k = QLabel(key)
        k.setObjectName("infoKey")
        k.setMinimumWidth(72)
        row.addWidget(k, 0, Qt.AlignVCenter)
        row.addWidget(editor, 1)
        wrap = QWidget()
        wrap.setLayout(row)
        return wrap

    # ── 校验（内联提示，替代 QMessageBox） ──
    def _mark_invalid(self, editor: QWidget, message: str):
        editor.setProperty("invalid", "true")
        wstyle = editor.style()
        wstyle.unpolish(editor)
        wstyle.polish(editor)
        self.lbl_error.setText(message)
        editor.setFocus()

    def _clear_invalid(self):
        """输入内容变化后解除红色边框与错误提示。"""
        for editor in (self.edit_url, self.edit_model):
            if editor.property("invalid") == "true":
                editor.setProperty("invalid", "false")
                wstyle = editor.style()
                wstyle.unpolish(editor)
                wstyle.polish(editor)
        self.lbl_error.clear()

    def _on_accept(self):
        url = self.edit_url.text().strip()
        if not url.startswith(("http://", "https://")):
            self._mark_invalid(
                self.edit_url,
                self.tr("请输入有效的 API 地址，例如 http://127.0.0.1:8001/v1"))
            return
        if not self.edit_model.text().strip():
            self._mark_invalid(
                self.edit_model, self.tr("模型名称不能为空"))
            return
        self.accept()

    def get_provider(self) -> dict:
        """返回弹窗中填写的服务配置。"""
        return {
            "type": self.combo_type.currentData() or "openai",
            "name": self.edit_name.text().strip() or "OpenAI",
            "api_url": self.edit_url.text().strip(),
            "api_key": self.edit_key.text(),
            "model": self.edit_model.text().strip(),
            "thinking": not self.check_thinking.isChecked(),
            "timeout": self.spin_timeout.value(),
        }


class TranslatePage(BaseSettingsPage):
    """翻译"""

    _title = QT_TRANSLATE_NOOP("TranslatePage", "翻译")
    _SUB_ELIDE_W = 280  # 服务行副标题（模型 · 地址）省略宽度

    def _create_form(self, title: str):
        # 服务列表可增长，包进滚动区防止超出固定对话框高度
        return super()._create_form(title, scroll=True)

    def _add_section_header(self, text: str):
        """小节标题行（整行跨列）"""
        lbl = QLabel(text)
        lbl.setObjectName("sectionTitle")
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._form.addRow(lbl)

    def _build(self):
        # 打开即翻译：勾选后 OCR 界面点击「翻译」打开面板时自动发起请求
        self.check_auto = QCheckBox(self.tr("打开即翻译"))
        self.check_auto.setCursor(Qt.PointingHandCursor)
        self.check_auto.setToolTip(self.tr(
            "打开翻译面板时自动开始翻译；未勾选时需手动点击「翻译」"))
        self._form.addRow(self.check_auto)

        # 目标语言：与 OCR 翻译面板共享 translate/target_lang，记录上次选择；
        # 选项为模型注册表全部支持语言（见 core/translate.target_lang_options）
        self.combo_target = NoWheelComboBox()
        for label, data in target_lang_options(self.config.effective_language):
            self.combo_target.addItem(label, data)
        self._form.addRow(self.tr("目标语言:"), self.combo_target)

        self._add_section_header(self.tr("模型配置"))

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        tip = QLabel(self.tr(
            "翻译时将仅请求已启用的服务；点击「添加」新增服务配置。"))
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#86909C;font-size:12px;")
        add_row.addWidget(tip, 1)
        self.btn_add = QPushButton(self.tr("添加"))
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.clicked.connect(self._on_add)
        add_row.addWidget(self.btn_add)
        self._form.addRow(add_row)

        # 服务卡片列表（_rebuild_list 填充）
        self.list_box = QWidget()
        self.list_lay = QVBoxLayout(self.list_box)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(8)
        self._form.addRow(self.list_box)

    def _load(self):
        self.check_auto.setChecked(self.config.translate_auto_translate)
        idx = self.combo_target.findData(self.config.translate_target_lang)
        self.combo_target.blockSignals(True)
        self.combo_target.setCurrentIndex(max(0, idx))
        self.combo_target.blockSignals(False)
        self._rebuild_list()

    def _connect(self):
        self.check_auto.toggled.connect(
            self._make_check("translate/auto_translate"))
        self.combo_target.currentIndexChanged.connect(self._on_target_changed)

    def _on_target_changed(self):
        val = self.combo_target.currentData()
        if val and val != self.config.translate_target_lang:
            self.config.translate_target_lang = val
            self.changed.emit()

    def _get_reset_keys(self) -> tuple:
        return ("translate/providers",
                "translate/auto_translate", "translate/target_lang")

    # ---- 服务列表 ----
    def _rebuild_list(self):
        """按当前配置重建服务卡片列表。"""
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                # 脱离父级并隐藏：deleteLater 延迟生效前不会残留可见控件
                w.hide()
                w.setParent(None)
                w.deleteLater()

        providers = self.config.translate_providers
        if not providers:
            empty = QLabel(self.tr("尚未添加翻译服务，点击「添加」新增"))
            empty.setStyleSheet("color:#86909C;font-size:13px;")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        for i, p in enumerate(providers):
            self.list_lay.addWidget(self._make_row(i, p))
        self.list_lay.addStretch(1)

    def _make_row(self, index: int, provider: dict) -> QWidget:
        """单个服务卡片行：名称 + 模型 / 地址（各占一行）+ 启用 + 编辑 / 删除。"""
        frame = QFrame()
        frame.setProperty("class", "providerRow")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(12, 8, 10, 8)
        lay.setSpacing(8)

        info = QVBoxLayout()
        info.setSpacing(2)
        name = QLabel(provider["name"])
        name.setObjectName("providerName")
        info.addWidget(name)
        # 模型与地址分行展示，避免模型名过长挤掉地址的可见部分
        fm = QFontMetrics(name.font())
        for key in ("model", "api_url"):
            lbl = QLabel(fm.elidedText(
                provider[key], Qt.ElideRight, self._SUB_ELIDE_W))
            lbl.setObjectName("providerSub")
            lbl.setToolTip(provider[key])
            info.addWidget(lbl)
        lay.addLayout(info, 1)

        # 行内「启用」勾选：未启用的服务不参与翻译（先设状态再连接，避免重建时误写）
        check = QCheckBox(self.tr("启用"))
        check.setChecked(provider.get("enabled", True))
        check.setCursor(Qt.PointingHandCursor)
        check.toggled.connect(lambda on, idx=index: self._on_toggle(idx, on))
        lay.addWidget(check)

        btn_edit = QPushButton(self.tr("编辑"))
        btn_edit.setCursor(Qt.PointingHandCursor)
        btn_edit.clicked.connect(lambda _=False, idx=index: self._on_edit(idx))
        lay.addWidget(btn_edit)
        btn_del = QPushButton(self.tr("删除"))
        btn_del.setCursor(Qt.PointingHandCursor)
        btn_del.clicked.connect(lambda _=False, idx=index: self._on_delete(idx))
        lay.addWidget(btn_del)
        return frame

    # ---- 操作 ----
    def _on_toggle(self, index: int, enabled: bool):
        """行内「启用」勾选：仅写回该服务的启用状态（不重建列表，避免跳动）。"""
        providers = self.config.translate_providers
        if not 0 <= index < len(providers):
            return
        providers[index]["enabled"] = bool(enabled)
        self.config.translate_providers = providers
        self.changed.emit()

    def _on_add(self):
        dlg = TranslateProviderDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        providers = self.config.translate_providers
        providers.append({**dlg.get_provider(), "enabled": True})
        self.config.translate_providers = providers
        self._rebuild_list()
        self.changed.emit()

    def _on_edit(self, index: int):
        providers = self.config.translate_providers
        if not 0 <= index < len(providers):
            return
        dlg = TranslateProviderDialog(self, provider=providers[index])
        if dlg.exec() != QDialog.Accepted:
            return
        # 弹窗不含「启用」项，编辑时保留原勾选状态
        providers[index] = {**dlg.get_provider(),
                            "enabled": providers[index].get("enabled", True)}
        self.config.translate_providers = providers
        self._rebuild_list()
        self.changed.emit()

    def _on_delete(self, index: int):
        providers = self.config.translate_providers
        if not 0 <= index < len(providers):
            return
        reply = QMessageBox.question(
            self,
            self.tr("删除翻译服务"),
            self.tr("确定删除「{0}」吗？").format(providers[index]["name"]),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        del providers[index]
        self.config.translate_providers = providers
        self._rebuild_list()
        self.changed.emit()
