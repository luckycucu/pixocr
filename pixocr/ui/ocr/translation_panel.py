# pixocr/ui/ocr/translation_panel.py
"""OCR 工具窗口 — 右侧翻译视图。

对 设置→翻译 中已启用的 OpenAI 兼容服务并行发起翻译
（requests 非流式），每个服务一张结果卡片；「翻译」按钮位于
语言选择行最右侧。是否「打开即翻译」由设置页开关控制（默认关闭）。
"""
from __future__ import annotations

import shiboken6
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
)

from pixocr.core.translate import TranslateError, target_lang_options, translate_text
from pixocr.ui.ocr.base import (
    ServiceCard, _scroll_area,
    S_OPENAI,
)

# 语言选项：(显示文本, 配置值)。目标语言为模型注册表全部支持语言
# （LaTeX 除外，见 core/translate.target_lang_options），构建时动态填充
_SOURCE_LANGS = (
    ("自动检测", "auto"),
    ("简体中文", "zh_CN"),
    ("英语", "en_US"),
)

# 源语言配置值 → 目标语言注册表代码（交换语言时源作目标用）
_SRC_AS_TARGET = {"zh_CN": "zh", "en_US": "en"}

# 关闭窗口后仍在运行的翻译线程挂到这里，结束后自清理（避免阻塞关闭）
_DETACHED_WORKERS: set = set()

# 服务类型 → 结果卡片图标（预留百度 / 有道等扩展）
_TYPE_ICONS = {"openai": S_OPENAI}


class TranslateWorker(QThread):
    """后台执行一次大模型翻译请求。"""

    ok = Signal(str)
    err = Signal(str)

    def __init__(self, text: str, provider: dict,
                 source_lang: str, target_lang: str, parent=None):
        super().__init__(parent)
        self._text = text
        self._provider = provider
        self._source_lang = source_lang
        self._target_lang = target_lang
        self.card = None  # 结果写回的卡片，由面板在启动时绑定

    def run(self):
        try:
            self.ok.emit(translate_text(
                self._text,
                self._provider.get("api_url", ""),
                self._provider.get("api_key", ""),
                self._provider.get("model", ""),
                source_lang=self._source_lang,
                target_lang=self._target_lang,
                thinking=self._provider.get("thinking", True),
                timeout=self._provider.get("timeout") or 120,
            ))
        except TranslateError as e:
            self.err.emit(str(e))
        except Exception as e:  # noqa: BLE001 其余异常同样透传展示
            self.err.emit(str(e) or type(e).__name__)


class TranslationPanel(QWidget):
    """翻译视图：源/目标语言 + 翻译按钮 + 每个服务一张译文卡片。"""

    def __init__(self, config=None, parent=None):
        super().__init__(parent)
        self._config = config
        self._source_text = ""   # 待翻译文本（主窗口注入）
        self._cards = []         # [{provider, card}]
        self._jobs = []          # 进行中的请求 [{worker, card}]
        self._last_key = None    # 已完成一轮翻译的 (文本, 语言, 服务集)
        self._build_ui()
        self._load_langs()
        self._reload_cards()

    # ── 界面构建 ──────────────────────────────
    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # 标题行：源语言 » 目标语言 …… 翻译按钮（最右）
        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        self.combo_source = QComboBox()
        self.combo_target = QComboBox()
        for label, data in _SOURCE_LANGS:
            self.combo_source.addItem(self.tr(label), data)
        ui_lang = getattr(self._config, "effective_language", "zh_CN") \
            if self._config else "zh_CN"
        for label, data in target_lang_options(ui_lang):
            self.combo_target.addItem(label, data)
        for combo in (self.combo_source, self.combo_target):
            combo.setFixedHeight(20)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.combo_source.currentIndexChanged.connect(self._on_lang_changed)
        self.combo_target.currentIndexChanged.connect(self._on_lang_changed)
        ctrl.addWidget(self.combo_source)
        swap_btn = QPushButton()
        swap_btn.setObjectName("ocrTransToBtn")
        swap_btn.setFixedSize(24, 22)
        swap_btn.setToolTip(self.tr("交换语言"))
        swap_btn.setCursor(Qt.PointingHandCursor)
        swap_btn.clicked.connect(self._swap_langs)
        ctrl.addWidget(swap_btn)
        ctrl.addWidget(self.combo_target)
        ctrl.addStretch(1)
        self.trans_btn = QPushButton(self.tr("翻译"))
        self.trans_btn.setProperty("class", "transBtn")
        self.trans_btn.setCursor(Qt.PointingHandCursor)
        self.trans_btn.setFixedHeight(22)
        self.trans_btn.clicked.connect(lambda: self.translate_now(force=True))
        ctrl.addWidget(self.trans_btn)
        lay.addLayout(ctrl)

        # 服务卡片列表（_reload_cards 填充，每个服务一张卡片）
        vl = QVBoxLayout()
        vl.setContentsMargins(0, 0, 2, 0)
        vl.setSpacing(8)
        self.cards_lay = vl
        vl.addStretch(1)
        lay.addWidget(_scroll_area(vl)[0], 1)

    # ── 语言选择 ──────────────────────────────
    def _load_langs(self):
        src = self._config.translate_source_lang if self._config else "auto"
        tgt = self._config.translate_target_lang if self._config else "en"
        for combo, value in ((self.combo_source, src),
                             (self.combo_target, tgt)):
            idx = combo.findData(value)
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, idx))
            combo.blockSignals(False)

    def _on_lang_changed(self):
        if self._config is None:
            return
        self._config.translate_source_lang = \
            self.combo_source.currentData() or "auto"
        self._config.translate_target_lang = \
            self.combo_target.currentData() or "en"

    def _swap_langs(self):
        src = self.combo_source.currentData() or "auto"
        tgt = self.combo_target.currentData() or "en"
        # 源语言为自动检测时不可作目标，回退为与当前目标相对的内置语言；
        # 源语言值（旧式代码）作目标时映射为注册表代码
        if src != "auto":
            new_tgt = _SRC_AS_TARGET.get(src, "en")
        else:
            new_tgt = "zh" if tgt == "en" else "en"
        for combo, value in ((self.combo_source, tgt),
                             (self.combo_target, new_tgt)):
            idx = combo.findData(value)
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, idx))
            combo.blockSignals(False)
        self._on_lang_changed()

    # ── 服务卡片 ──────────────────────────────
    def _reload_cards(self):
        """按当前配置重建服务卡片（设置页修改后再次打开面板时同步）。

        仅未停用的服务生成卡片；全部停用时给出提示。
        """
        # 在途请求引用的旧卡片即将销毁：先脱管，迟到结果由 sender 校验丢弃
        self.release_worker()
        while self.cards_lay.count() > 1:  # 末尾为 stretch
            item = self.cards_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                # 脱离父级并隐藏：deleteLater 延迟生效前不会残留可见控件
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._cards = []

        providers = self._config.translate_providers if self._config else []
        enabled = [p for p in providers if p.get("enabled", True)]
        if not enabled:
            empty = QLabel(self.tr(
                "所有翻译服务已停用，请在「设置 → 翻译」中启用")
                if providers else
                self.tr("尚未配置翻译服务，请在「设置 → 翻译」中添加"))
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet("color:#888;font-size:12px;")
            self.cards_lay.insertWidget(0, empty)
            return
        for p in enabled:
            card = ServiceCard(_TYPE_ICONS.get(p.get("type"), S_OPENAI),
                               p["name"], "")
            card.edit.setPlaceholderText(self.tr("译文"))
            self.cards_lay.insertWidget(self.cards_lay.count() - 1, card)
            self._cards.append({"provider": p, "card": card})

    # ── 翻译流程 ──────────────────────────────
    def set_source_text(self, text: str):
        """主窗口在展示本面板时注入当前识别文本。"""
        self._source_text = text or ""
        # 重读配置中的语言：单窗口复用或设置页改语言后重开面板保持同步
        self._load_langs()
        self._reload_cards()

    def translate_now(self, force: bool = False):
        """对所有已启用服务并行发起翻译。

        force=True（按钮点击）时相同参数也重新请求；force=False（打开
        面板的自动路径）仅在设置勾选「打开即翻译」时生效。
        """
        if self._jobs:  # 已有一轮请求进行中
            return
        if not force and self._config is not None \
                and not self._config.translate_auto_translate:
            return  # 未开启「打开即翻译」：需手动点击「翻译」按钮
        src = self.combo_source.currentData() or "auto"
        tgt = self.combo_target.currentData() or "en_US"
        providers = [c["provider"] for c in self._cards]
        key = (self._source_text, src, tgt, self._providers_key(providers))
        if not self._cards:
            return  # 未配置服务：卡片区的提示已说明
        if not self._source_text.strip():
            for c in self._cards:
                c["card"].edit.setPlainText("")
                c["card"].edit.setPlaceholderText(self.tr("没有可翻译的内容"))
            return
        if not force and key == self._last_key:
            return  # 同参数已翻译过，展开面板时不重复请求
        self._last_key = None
        self.trans_btn.setEnabled(False)
        for c in self._cards:
            card = c["card"]
            card.edit.setPlainText("")
            card.edit.setPlaceholderText(self.tr("正在翻译，请稍候…"))
            worker = TranslateWorker(self._source_text, c["provider"], src, tgt)
            worker.card = card
            worker.ok.connect(self._on_result)
            worker.err.connect(self._on_error)
            worker.finished.connect(self._on_finished)
            self._jobs.append({"worker": worker, "card": card})
            worker.start()

    def _on_result(self, text: str):
        job = self._job_of_sender()
        if job is not None and shiboken6.isValid(job["card"]):
            job["card"].edit.setPlainText(text)

    def _on_error(self, msg: str):
        job = self._job_of_sender()
        if job is not None and shiboken6.isValid(job["card"]):
            job["card"].edit.setPlainText(self.tr("翻译失败：{0}").format(msg))

    def _on_finished(self):
        job = self._job_of_sender()
        if job is None:
            return
        self._jobs.remove(job)
        job["worker"].deleteLater()
        if not self._jobs:  # 本轮全部结束
            self.trans_btn.setEnabled(True)
            for c in self._cards:
                if shiboken6.isValid(c["card"]):
                    c["card"].edit.setPlaceholderText(self.tr("译文"))
            providers = [c["provider"] for c in self._cards]
            self._last_key = (
                self._source_text,
                self.combo_source.currentData() or "auto",
                self.combo_target.currentData() or "zh_CN",
                self._providers_key(providers),
            )

    @staticmethod
    def _providers_key(providers) -> tuple:
        """服务参数摘要：名称/地址/模型/思考/超时任一变化即视为新一轮请求。"""
        return tuple(
            (p["name"], p["api_url"], p["model"],
             p.get("thinking", True), p.get("timeout"))
            for p in providers)

    def _job_of_sender(self) -> dict | None:
        """按 sender 匹配进行中的任务；迟到的脱管线程结果直接丢弃。"""
        sender = self.sender()
        for job in self._jobs:
            if job["worker"] is sender:
                return job
        return None

    # ── 关闭清理 ──────────────────────────────
    def release_worker(self):
        """窗口关闭/面板重建时脱离仍在运行的请求线程（线程结束后自清理）。"""
        for job in self._jobs:
            w = job["worker"]
            if w.isRunning():
                try:
                    w.ok.disconnect(self)
                    w.err.disconnect(self)
                    w.finished.disconnect(self)
                except (TypeError, RuntimeError):
                    pass
                w.finished.connect(
                    lambda wk=w: (_DETACHED_WORKERS.discard(wk),
                                  wk.deleteLater()))
                _DETACHED_WORKERS.add(w)
        if self._jobs:
            self._jobs = []
            self.trans_btn.setEnabled(True)
