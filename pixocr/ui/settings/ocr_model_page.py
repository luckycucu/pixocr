# pixocr/ui/settings/ocr_model_page.py
"""OCR模型设置页：模型管理卡片 + 下载/删除 + 模型信息弹窗。

数据来自 oxocr 模型注册表（纯 stdlib，页面构建零重依赖）：
- 卡片三行布局：第一行「英文模型名 + 最右侧大小/安装气泡」，第二行「开源日期 +
  模型信息/下载|删除」，第三行「支持语言」；
  超宽文本单行省略，悬浮显示完整内容；
- 「模型信息」打开美化弹窗（家族/类型/体积/评级/许可证/能力等详情）；
- 「下载」在工作线程调用 oxocr.download_model（按文件级回报进度）；
- 「删除」确认后按注册表文件清单移除本地文件；
- 当前使用模型（ocr/model）在 OCR 窗口的「模型选项」菜单中选择，
  卡片以「使用中」徽标展示，识别时由引擎适配层取用。

模型文件统一存放在模型目录（默认 <项目根>/models，打包后 <exe>/models）。
目录行样式同保存页「默认路径」：文本框 + 浏览...，提交（回车/失焦/
浏览确定）后弹窗确认，先把当前模型文件复制到新目录（跳过已有文件与
.cache 等元数据，后台线程 + 进度），再把旧目录 ~/.oxocr/models 的模型
一次性补齐过来，最后切换并持久化到 ocr/model_dir，环境变量
OXOCR_MODEL_DIR 即时同步、无需重启。启动时只启用目录，不做迁移。
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QT_TRANSLATE_NOOP, QThread, Signal
from PySide6.QtGui import QFontMetrics, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QProgressDialog,
    QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from pixocr.core.ocr.model_registry import (
    DEFAULT_MODEL_ID,
    copy_model_files,
    default_model_dir,
    delete_model,
    get_model_detail,
    installed_names,
    lang_order_key,
    list_model_infos,
    migrate_legacy_models,
    model_files,
    resolve_model_dir,
    set_model_dir,
    supported_languages,
)
from pixocr.ui.settings.page_base import BaseSettingsPage, NoWheelComboBox
from pixocr.ui.styles import style
from pixocr.ui.styles.style import get_nav_icons
from pixocr.ui.widgets import message_dialog

# 家族过滤项：(配置值, 显示名)
_FAMILIES = (
    ("", QT_TRANSLATE_NOOP("OcrModelPage", "全部模型")),
    ("ppocr", QT_TRANSLATE_NOOP("OcrModelPage", "PaddleOCR（中/英/多语言）")),
    ("duguang_ocr", QT_TRANSLATE_NOOP("OcrModelPage", "DuGuang（中英文）")),
    ("indra_ocr", QT_TRANSLATE_NOOP("OcrModelPage", "Indra（多语言）")),
    ("pix2text", QT_TRANSLATE_NOOP("OcrModelPage", "Pix2Text（公式）")),
    ("latex_ocr", QT_TRANSLATE_NOOP("OcrModelPage", "LaTeX 公式")),
    ("anaksor_ocr", QT_TRANSLATE_NOOP("OcrModelPage", "Anaksor（高棉语）")),
    ("openthai_ocr", QT_TRANSLATE_NOOP("OcrModelPage", "OpenThai（泰语）")),
)

# 家族 → 展示名（信息弹窗等处的家族字段）
_FAMILY_LABELS = {
    "ppocr": "PaddleOCR",
    "duguang_ocr": "DuGuang",
    "indra_ocr": "Indra",
    "pix2text": "Pix2Text",
    "latex_ocr": "LaTeX",
    "anaksor_ocr": "Anaksor",
    "openthai_ocr": "OpenThai",
}


def _size_text(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    if size_bytes > 0:
        return f"{size_bytes / 1024:.0f} KB"
    return "--"


def _pretty_lang(name: str) -> str:
    """语言展示名规范化（'latex' 是专有名词，统一大小写）。"""
    return "LaTeX" if name.strip().lower() == "latex" else name


def _norm_path(p) -> str:
    """路径比较键：Windows 不区分大小写/分隔符（同目录判定用）。"""
    return os.path.normcase(os.path.normpath(str(p)))


# oxocr 下载异常自带的中文包装：重复标题 + 末尾网络建议。
# UI 侧统一重新排版并本地化，日志只保留模型源的真实错误行。
_OXOCR_DOWNLOAD_HEADER = "模型 "
_OXOCR_DOWNLOAD_ADVICE = "请检查网络后重试，或手动下载文件放置到 "


def _download_error_log(error: str) -> str:
    """剥离 oxocr 下载异常里的重复标题与中文建议行。

    oxocr 的异常形如：
        模型 'xxx' 下载失败（源: modelscope, huggingface）：
          [modelscope] ...
          [huggingface] ...
        请检查网络后重试，或手动下载文件放置到 <dir>

    弹窗标题已展示模型名，建议行也由 UI 本地化，故这里只保留
    “失败日志”本体；格式不匹配时原样返回，避免丢失信息。
    """
    text = (error or "").strip()
    lines = text.splitlines()
    while (lines and lines[0].startswith(_OXOCR_DOWNLOAD_HEADER)
           and "下载失败（源:" in lines[0]):
        lines.pop(0)
    if lines and lines[-1].startswith(_OXOCR_DOWNLOAD_ADVICE):
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).rstrip() or text


def _lang_order(disp: str) -> tuple:
    """语言筛选排序键：LaTeX（公式伪语言）置顶，其余按常用语言优先
    顺序（model_registry.LANG_PRIORITY，与翻译目标语言排序共用基准），
    无匹配按显示名。"""
    if disp == "LaTeX":
        return (0, -1, "")
    return lang_order_key(disp)


def _lang_names(detail: dict, info: dict, lang: str) -> tuple[str, ...]:
    """语言展示名列表：按界面语言取中/英名，缺失回退语言代码。"""
    key = "languages_english" if lang == "en_US" else "languages_chinese"
    names = detail.get(key) or ()
    if not names:
        names = info.get("languages") or ()
    return tuple(_pretty_lang(str(x)) for x in names)


def _lang_joiner(lang: str) -> str:
    return ", " if lang == "en_US" else "、"


def _release_ordinal(detail: dict) -> int:
    """发布日期 → 可比较序数（新日期序数更大）。

    无日期/非法日期返回 0，排序时自然靠后。
    """
    raw = str(detail.get("release_date") or "")
    try:
        return date.fromisoformat(raw).toordinal()
    except ValueError:
        return 0


class ElidedLabel(QLabel):
    """单行省略标签：宽度不足时自动截断加「…」，完整文本悬浮显示。

    hug=False（默认）：水平 Ignored，占满布局给到的整行宽度（如语言行）；
    hug=True：水平 Preferred，短文本按内容取宽，供徽标等元素紧随其后，
    长文本压缩省略。
    """

    def __init__(self, text: str = "", hug: bool = False, parent=None):
        super().__init__(parent)
        self._raw = text
        self.setSizePolicy(QSizePolicy.Preferred if hug else QSizePolicy.Ignored,
                           QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self.setToolTip(text)
        if text:
            self.setText(text)

    def raw_text(self) -> str:
        return self._raw

    def set_raw_text(self, text: str):
        self._raw = text
        self.setToolTip(text)
        self._apply_elide()

    def _apply_elide(self):
        if self.width() <= 0:
            self.setText(self._raw)
            return
        self.setText(QFontMetrics(self.font()).elidedText(
            self._raw, Qt.ElideRight, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_elide()


class ModelDownloadWorker(QThread):
    """单个模型的下载线程（阻塞调用 oxocr.download_model）。

    progress 按文件级回报（oxocr 对每个文件回调开始/结束两次）：
    (当前文件名, 已完成字节数, 总字节数, 已完成文件数, 总文件数)。
    """

    progress = Signal(str, int, int, int, int)
    finished_ok = Signal(str)      # 模型 id
    failed = Signal(str, str)      # 模型 id, 错误信息

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self._name = name

    def run(self):
        from pixocr.core.ocr import model_registry

        try:
            files = model_registry.model_files(self._name)
        except Exception:  # noqa: BLE001 文件清单缺失不阻断下载
            files = ()
        total = len(files)

        state = {"done": 0, "cur": None}

        def _on_progress(filename: str, done: int, size: int):
            # 每个文件回调两次（开始 done=0 / 结束 done=size）；部分家族
            # （如 ppocr）无文件体积元数据，size 恒为 0，故按「顺序下载中
            # 文件名切换」计数已完成文件，而非依赖字节数判断
            if state["cur"] is not None and filename != state["cur"]:
                state["done"] += 1
            state["cur"] = filename
            self.progress.emit(filename, done, size, state["done"], total)

        try:
            model_registry.download_model(self._name, progress=_on_progress)
        except Exception as e:  # noqa: BLE001 网络/依赖缺失等均透传展示
            self.failed.emit(self._name, str(e) or type(e).__name__)
            return
        self.finished_ok.emit(self._name)


class ModelCopyWorker(QThread):
    """模型目录切换的复制线程（阻塞调用 copy_model_files + 旧目录迁移）。

    把当前模型目录的模型文件复制到新目录（跳过目标已有文件与 .cache
    等元数据），再把旧默认目录 ~/.oxocr/models 的模型一次性补齐过去；
    progress 按文件数回报 (已完成, 总数)；复制期间目录本身不切换，
    完成后由页面统一切换并刷新，避免中间态卡片误显示未安装。
    """

    progress = Signal(int, int)
    finished_ok = Signal(int)   # 实际复制的文件数
    failed = Signal(str)

    def __init__(self, src, target, parent=None):
        super().__init__(parent)
        self._src = str(src)
        self._target = str(target)

    def run(self):
        def _report(done: int, total: int):
            self.progress.emit(done, total)

        try:
            n = copy_model_files(self._src, self._target, progress=_report)
        except Exception as e:  # noqa: BLE001 磁盘满/权限等均透传展示
            self.failed.emit(str(e) or type(e).__name__)
            return
        # 旧目录迁移属于「换目录时的额外补全」：失败不阻断目录切换，
        # 已复制的当前模型文件仍然可用，缺失模型可随时重新下载
        try:
            n += migrate_legacy_models(self._target, progress=_report)
        except Exception:  # noqa: BLE001 迁移失败不阻断切换
            pass
        self.finished_ok.emit(n)


class ModelCard(QFrame):
    """单个模型的管理卡片（三行布局）：

    第一行：英文模型名 + 最右侧「模型大小」「安装状态」气泡；
    第二行：开源日期（左） + 模型信息/下载|删除（右）；
    第三行：支持语言。各行文本超宽时单行省略，悬浮显示完整内容。
    """

    download_requested = Signal(str)
    delete_requested = Signal(str)
    info_requested = Signal(str)

    def __init__(self, info: dict, detail: dict, current_model: str,
                 lang: str = "zh_CN", parent=None):
        super().__init__(parent)
        self.name = info["name"]
        self.info = info
        self.detail = detail
        self._installed = bool(info["installed"])
        self._is_current = (current_model == self.name)
        self._downloading = False
        self._lang = lang

        self.setProperty("class", "providerRow")
        grid = QGridLayout(self)
        grid.setContentsMargins(12, 8, 10, 8)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(3)
        grid.setColumnStretch(1, 1)

        # ── 第一行：英文名 + 最右侧「模型大小」「安装状态」气泡 ──
        self.lbl_name = ElidedLabel(self.name, hug=True)
        self.lbl_name.setObjectName("providerName")
        # 大小气泡与安装徽标同款样式，固定于行最右（不紧跟名称）
        self.chip_size = QLabel(_size_text(int(detail.get("size_bytes") or 0)))
        self.chip_size.setObjectName("modelBadge")
        self.badge = QLabel()
        self.badge.setObjectName("modelBadge")
        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(8)
        name_row.addWidget(self.lbl_name)
        name_row.addStretch(1)
        name_row.addWidget(self.chip_size)
        name_row.addWidget(self.badge)
        grid.addLayout(name_row, 0, 0, 1, 5)

        # ── 第二行：开源日期（左） + 操作按钮（右） ──
        # 前缀「开源日期：」与第三行「支持语言：」同宽，数值上下对齐
        self.lbl_date = QLabel(
            self.tr("开源日期：") + str(detail.get("release_date") or "--"))
        self.lbl_date.setObjectName("providerSub")
        grid.addWidget(self.lbl_date, 1, 0)

        self.btn_info = QPushButton(self.tr("模型信息"))
        self.btn_info.setObjectName("modelBtn")
        self.btn_info.setCursor(Qt.PointingHandCursor)
        self.btn_info.setToolTip(self.tr("查看模型详细信息"))
        self.btn_info.clicked.connect(
            lambda: self.info_requested.emit(self.name))
        grid.addWidget(self.btn_info, 1, 2)

        # 下载/删除共用同一按钮位（互斥展示，样式随 kind 切换）
        self.btn_action = QPushButton(self.tr("下载"))
        self.btn_action.setObjectName("modelBtn")
        self.btn_action.setCursor(Qt.PointingHandCursor)
        self.btn_action.clicked.connect(self._on_action_clicked)
        grid.addWidget(self.btn_action, 1, 3)

        # ── 第三行：支持语言（悬浮显示完整列表） ──
        self.lbl_langs = ElidedLabel(self._langs_text())
        self.lbl_langs.setObjectName("providerSub")
        grid.addWidget(self.lbl_langs, 2, 0, 1, 5)

        self._sync_state()

    def _langs_text(self) -> str:
        """第二行文案：支持语言 + 顿号连接的语言列表。"""
        names = _lang_names(self.detail, self.info, self._lang)
        joiner = _lang_joiner(self._lang)
        body = joiner.join(names) if names else "--"
        return self.tr("支持语言：") + body

    # ── 状态只读属性（供页面取用） ──
    @property
    def installed(self) -> bool:
        return self._installed

    @property
    def is_current(self) -> bool:
        return self._is_current

    @property
    def downloading(self) -> bool:
        return self._downloading

    # ── 动作分流：未下载 → 下载，已下载 → 删除 ──
    def _on_action_clicked(self):
        if self._downloading:
            return
        if self._installed:
            self.delete_requested.emit(self.name)
        else:
            self.download_requested.emit(self.name)

    # ── 状态展示 ──
    def _sync_state(self):
        if self._downloading:
            state, text = "downloading", self.tr("下载中…")
            self.btn_action.setText(self.tr("下载中…"))
            self.btn_action.setProperty("kind", "download")
            self.btn_action.setEnabled(False)
            self.btn_action.setVisible(True)
        elif self._installed:
            if self._is_current:
                state, text = "current", self.tr("使用中")
            else:
                state, text = "installed", self.tr("已下载")
            self.btn_action.setText(self.tr("删除"))
            self.btn_action.setProperty("kind", "danger")
            self.btn_action.setEnabled(True)
            self.btn_action.setVisible(True)
        else:
            if self._is_current:
                state, text = "current", self.tr("使用中")
            else:
                state, text = "missing", self.tr("未下载")
            self.btn_action.setText(self.tr("下载"))
            self.btn_action.setProperty("kind", "download")
            self.btn_action.setEnabled(True)
            self.btn_action.setVisible(True)
        self.badge.setText(text)
        self.badge.setProperty("state", state)
        # 动态属性变更后重刷样式（徽标颜色/删除按钮红色随状态变化）
        for w in (self.badge, self.btn_action):
            wstyle = w.style()
            wstyle.unpolish(w)
            wstyle.polish(w)

    # ── 下载过程 ──
    def set_downloading(self, on: bool):
        self._downloading = on
        self._sync_state()

    def set_progress(self, filename: str, done: int, size: int,
                     files_done: int, files_total: int):
        """下载进度（按文件级）：按钮文字显示「下载中 n/N」."""
        if not self._downloading:
            return
        if files_total > 0:
            self.btn_action.setText(
                self.tr("下载中 {0}/{1}").format(min(files_done + 1, files_total),
                                                files_total))
        else:
            self.btn_action.setText(self.tr("下载中…"))

    def refresh_state(self, installed: bool, current: bool):
        self._installed = installed
        self._is_current = current
        self._downloading = False
        self._sync_state()


class ModelInfoDialog(QDialog):
    """模型信息弹窗：标题栏 + 头部卡片 + 分组信息卡（基本信息/支持语言/许可与能力）。

    frameless 圆角外观与设置面板一致；内容过长时中部滚动，整体限高。
    """

    def __init__(self, info: dict, detail: dict, installed: bool,
                 is_current: bool, lang: str = "zh_CN", parent=None):
        super().__init__(parent)
        self._info = info
        self._detail = detail
        self._lang = lang
        self.setObjectName("modelInfoDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        # 窗口级模态：只锁住设置窗口层级，不阻塞独立顶层窗口。
        # 截图遮罩与 OCR 窗口均无父窗口，F4 时仍可正常交互（应用级模态会
        # 禁用整个进程的窗口，导致遮罩可见但无法框选，即「卡死」）。
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(460)
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            self.setMaximumHeight(min(560, int(screen.availableGeometry().height() * 0.8)))
        self.setStyleSheet(style.get_component("model_info_dialog"))
        self._build(installed, is_current)

    # ── 构建 ──
    def _build(self, installed: bool, is_current: bool):
        root = QFrame()
        root.setObjectName("infoRoot")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(8)

        # ── 标题栏 ──
        title_bar = QFrame()
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(0, 0, 0, 0)
        lbl_title = QLabel(self.tr("模型信息"))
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

        # ── 可滚动主体 ──
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 视口下限抬高弹窗默认高度（≤限高），多数模型首屏即可看到「支持语言」分组
        scroll.setMinimumHeight(400)
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(8)
        body_lay.addWidget(self._header_card(installed, is_current))
        body_lay.addWidget(self._basic_card())
        body_lay.addWidget(self._lang_card())
        body_lay.addWidget(self._license_card())
        body_lay.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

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

    def _header_card(self, installed: bool, is_current: bool) -> QFrame:
        """头部卡片：英文名 + 状态徽标。"""
        card = QFrame()
        card.setObjectName("infoHeader")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)

        row = QHBoxLayout()
        row.setSpacing(8)
        name = QLabel(self._info["name"])
        name.setObjectName("infoName")
        row.addWidget(name)
        row.addStretch(1)
        if is_current:
            state, text = "current", self.tr("使用中")
        elif installed:
            state, text = "installed", self.tr("已下载")
        else:
            state, text = "missing", self.tr("未下载")
        chip = QLabel(text)
        chip.setObjectName("infoStatus")
        chip.setProperty("state", state)
        row.addWidget(chip)
        lay.addLayout(row)

        return card

    def _basic_card(self) -> QFrame:
        card, lay = self._section_card(self.tr("基本信息"))
        d = self._detail
        try:
            files_count = len(model_files(self._info["name"]))
        except Exception:  # noqa: BLE001 清单缺失不影响信息展示
            files_count = 0

        lay.addWidget(self._kv(self.tr("家族"),
                               _FAMILY_LABELS.get(self._info["family"],
                                                  self._info["family"])))
        lay.addWidget(self._kv(self.tr("类型"), self._type_text()))
        lay.addWidget(self._kv(self.tr("模型大小"),
                               _size_text(int(d.get("size_bytes") or 0))))
        if files_count > 0:
            lay.addWidget(self._kv(self.tr("模型文件"),
                                   self.tr("{0} 个文件").format(files_count)))
        # 原始（原作者）信息与当前（维护方）信息分列；
        # 当前行为库语义回退值（current_* 为空时取原始值）
        lay.addWidget(self._kv(self.tr("原始作者"),
                               str(d.get("raw_author") or "--")))
        lay.addWidget(self._kv(self.tr("原始作者国家"),
                               str(d.get("raw_author_country") or "--")))
        lay.addWidget(self._kv(self.tr("原始开源日期"),
                               str(d.get("raw_release_date") or "--")))
        lay.addWidget(self._kv(self.tr("当前作者"),
                               str(d.get("author") or "--")))
        lay.addWidget(self._kv(self.tr("当前作者国家"),
                               str(d.get("author_country") or "--")))
        lay.addWidget(self._kv(self.tr("当前开源日期"),
                               str(d.get("release_date") or "--")))
        return card

    def _lang_card(self) -> QFrame:
        card, lay = self._section_card(self.tr("支持语言"))
        names = _lang_names(self._detail, self._info, self._lang)
        text = _lang_joiner(self._lang).join(names) if names else "--"
        lbl = QLabel(text)
        lbl.setObjectName("infoValue")
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(lbl)
        return card

    def _license_card(self) -> QFrame:
        card, lay = self._section_card(self.tr("许可与能力"))
        d = self._detail

        license_text = str(d.get("license") or "--")
        lay.addWidget(self._kv(self.tr("许可证"), license_text,
                               tooltip=license_text))

        comm_text, comm_tip = self._commercial_text()
        lay.addWidget(self._kv(self.tr("商用许可"), comm_text,
                               tooltip=comm_tip))

        lay.addWidget(self._kv(self.tr("能力"), self._capability_chips()))

        repos = [t for t in (
            ("ModelScope", str(d.get("modelscope_repo") or "")),
            ("HuggingFace", str(d.get("huggingface_repo") or "")),
        ) if t[1]]
        if repos:
            lay.addWidget(self._kv(self.tr("来源仓库"),
                                   "\n".join(f"{src}：{repo}" for src, repo in repos)))
        return card

    # ── 取值辅助 ──
    def _type_text(self) -> str:
        if self._detail.get("model_type") == "latex":
            return self.tr("公式识别")
        return self.tr("文本识别")

    def _commercial_text(self) -> tuple[str, str]:
        """商用许可 → (展示文本, 悬浮提示的原始条款)。"""
        raw = str(self._detail.get("commercial_use") or "").strip()
        low = raw.lower()
        if low == "yes":
            return self.tr("允许商用"), ""
        if low == "no":
            return self.tr("不允许商用"), ""
        if low.startswith("restricted"):
            return self.tr("限制商用"), raw
        return self.tr("未知"), raw

    def _capability_chips(self) -> QWidget:
        caps = self._detail.get("capabilities") or {}
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for key, label in (
            ("detection", self.tr("文字检测")),
            ("recognition", self.tr("文字识别")),
            ("angle_classification", self.tr("角度分类")),
        ):
            on = bool(caps.get(key))
            chip = QLabel(label + (" ✓" if on else " —"))
            chip.setObjectName("infoChip")
            chip.setProperty("on", "true" if on else "false")
            row.addWidget(chip)
        row.addStretch(1)
        wrap = QWidget()
        wrap.setLayout(row)
        return wrap

    # ── 通用构件 ──
    def _section_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("infoCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(5)
        lbl = QLabel(title)
        lbl.setObjectName("infoSection")
        lay.addWidget(lbl)
        return card, lay

    def _kv(self, key: str, value, tooltip: str = "") -> QWidget:
        """「键 + 值」信息行：值可为文本或控件。"""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)  # 清零默认边距，避免行距过大
        row.setSpacing(10)
        k = QLabel(key)
        k.setObjectName("infoKey")
        k.setMinimumWidth(100)
        row.addWidget(k, 0, Qt.AlignTop)
        if isinstance(value, str):
            v = QLabel(value)
            v.setObjectName("infoValue")
            v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            if tooltip:
                v.setToolTip(tooltip)
            value = v
        row.addWidget(value, 1)
        wrap = QWidget()
        wrap.setLayout(row)
        return wrap


class OcrModelPage(BaseSettingsPage):
    """OCR模型：模型卡片管理（下载 / 删除 / 查看信息）。

    当前使用模型（ocr/model）由 OCR 窗口「模型选项」菜单选择，
    本页仅以「使用中」徽标展示；删除使用中模型时回退到其他已下载模型。
    """

    _title = QT_TRANSLATE_NOOP("OcrModelPage", "OCR模型")

    def __init__(self, config, parent=None):
        # 下载线程与卡片表须先于基类构造（_build/_load 会用到）
        self._workers: dict[str, ModelDownloadWorker] = {}
        self._cards: dict[str, ModelCard] = {}
        self._empty_hint: QLabel | None = None
        self._copy_worker: ModelCopyWorker | None = None
        self._progress_dlg: QProgressDialog | None = None
        self._pending_dir: Path | None = None
        # 模型信息弹窗（open() 异步显示，须持有引用防止 Python 端回收）
        self._info_dialog: ModelInfoDialog | None = None
        super().__init__(config, parent)

    # ── 构建 ──
    def _build(self):
        self._lang = self.config.effective_language

        # 模型存储目录行（文本框 + 浏览...，同保存页「默认路径」样式）
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.edit_model_dir = QLineEdit()
        self.btn_browse_dir = QPushButton(self.tr("浏览..."))
        self.btn_browse_dir.setCursor(Qt.PointingHandCursor)
        dir_row.addWidget(self.edit_model_dir, 1)
        dir_row.addWidget(self.btn_browse_dir)
        self._form.addRow(self.tr("模型目录:"), dir_row)

        # 筛选行：独立于表单标签列通栏排布（家族 / 语言 / 已下载）
        self.combo_family = NoWheelComboBox()
        for value, label in _FAMILIES:
            self.combo_family.addItem(self.tr(label), value)
        self.combo_family.setCursor(Qt.PointingHandCursor)
        self.combo_family.setToolTip(self.tr("按模型家族过滤卡片列表"))

        self.combo_lang = NoWheelComboBox()
        for label, value in self._build_lang_options():
            self.combo_lang.addItem(label, value)
        self.combo_lang.setCursor(Qt.PointingHandCursor)
        self.combo_lang.setToolTip(self.tr("按支持语言过滤卡片列表"))

        self.check_installed_only = QCheckBox(self.tr("已下载"))
        self.check_installed_only.setCursor(Qt.PointingHandCursor)

        filter_row = QWidget()
        filter_lay = QHBoxLayout(filter_row)
        filter_lay.setContentsMargins(0, 2, 0, 2)
        filter_lay.setSpacing(8)
        filter_lay.addWidget(self.combo_family, 3)
        filter_lay.addWidget(self.combo_lang, 2)
        filter_lay.addWidget(self.check_installed_only)
        self.add_after_form(filter_row)

        # 卡片滚动区（筛选行之下、重置按钮之上）
        holder = QWidget()
        holder_lay = QVBoxLayout(holder)
        holder_lay.setContentsMargins(0, 0, 0, 0)
        holder_lay.setSpacing(6)

        self._list_holder = QVBoxLayout()
        holder_lay.addLayout(self._list_holder)
        holder_lay.addStretch(1)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(style.get_component("scroll_area"))
        self._scroll.setWidget(holder)
        self._scroll.setMinimumHeight(280)
        self.add_after_form(self._scroll)

        self.edit_model_dir.setText(str(resolve_model_dir()))
        self.edit_model_dir.setCursorPosition(0)

    def _build_lang_options(self) -> tuple[tuple[str, str], ...]:
        """语言筛选项：(显示名, 语言代码)，首项为全部语言。

        语言清单来自注册表全部模型（不受家族筛选影响，见
        supported_languages）；常用语言置顶，其余按显示名排序。
        同显示名的多个代码合并为一项（如 la/latin 同名「拉丁文」），
        合并映射存入 _lang_codes_by_disp 供筛选命中全部代码。
        """
        codes: dict[str, str] = {}
        codes_by_disp: dict[str, tuple[str, ...]] = {}
        for lang in supported_languages():
            disp = _pretty_lang(lang["chinese"])
            merged = codes_by_disp.setdefault(disp, ())
            if lang["code"] not in merged:
                codes_by_disp[disp] = merged + (lang["code"],)
            codes.setdefault(disp, lang["code"])
        self._lang_codes_by_disp = codes_by_disp
        return ((self.tr("全部语言"), ""),) + tuple(sorted(
            ((disp, code) for disp, code in codes.items()),
            key=lambda item: _lang_order(item[0])))

    def _load(self):
        # 模型目录与卡片状态可能被外部（如环境变量）改变，进入页面时刷新；
        # 目录的生效点只有三处：启动 ensure、本页提交、重置回默认
        self._update_dir_edit()
        self._refresh_cards()

    def _update_dir_edit(self):
        dir_text = str(resolve_model_dir())
        self.edit_model_dir.setText(dir_text)
        self.edit_model_dir.setCursorPosition(0)
        self.edit_model_dir.setToolTip(dir_text)

    def _connect(self):
        self.combo_family.currentIndexChanged.connect(self._refresh_cards)
        self.combo_lang.currentIndexChanged.connect(self._refresh_cards)
        self.check_installed_only.toggled.connect(self._refresh_cards)
        # 文本提交（回车/失焦）与浏览确定都走同一确认流程
        self.edit_model_dir.editingFinished.connect(self._change_model_dir)
        self.btn_browse_dir.clicked.connect(self._browse_model_dir)

    def _get_reset_keys(self) -> tuple:
        return ("ocr/model", "ocr/model_dir")

    def _on_reset(self):
        """重置本页设置：模型目录先回默认（同步环境变量），其余走基类流程。"""
        set_model_dir(default_model_dir())
        super()._on_reset()

    # ── 卡片列表 ──
    def _refresh_cards(self, *_args):
        """按当前筛选重建卡片列表（下载中卡片保持其状态）。"""
        family = self.combo_family.itemData(self.combo_family.currentIndex()) \
            if hasattr(self, "combo_family") else ""
        lang = self.combo_lang.itemData(self.combo_lang.currentIndex()) \
            if hasattr(self, "combo_lang") else ""
        installed_only = getattr(self, "check_installed_only", None) is not None \
            and self.check_installed_only.isChecked()
        current_model = self.config.ocr_model

        try:
            infos = list_model_infos(family=family or None,
                                     installed_only=installed_only)
        except Exception as e:  # noqa: BLE001 注册表异常时给出可见错误
            infos = []
            self._set_empty_hint(self.tr("模型清单加载失败：{0}").format(e))

        # 语言筛选（代码级匹配，如 zh / en / latex）；同显示名合并的
        # 多个代码一并命中（如 la/latin 同名「拉丁文」）
        if lang:
            disp = self.combo_lang.itemText(self.combo_lang.currentIndex())
            lang_codes = getattr(self, "_lang_codes_by_disp", {}) \
                .get(disp, (lang,))
            infos = [m for m in infos
                     if any(c in m["languages"] for c in lang_codes)]

        # 详情先取齐：发布时间供排序，其余字段供卡片构建（单条缺失不阻断）
        details: dict[str, dict] = {}
        for m in infos:
            try:
                details[m["name"]] = get_model_detail(m["name"])
            except Exception:  # noqa: BLE001 单个详情缺失不阻断列表
                details[m["name"]] = {}

        # 排序：已下载、未下载两部分，各自按当前发布时间倒序（新→旧）；
        # 无日期靠后，同日期按名称
        def _sort_key(m):
            return (not m["installed"], -_release_ordinal(details[m["name"]]),
                    m["name"])

        infos.sort(key=_sort_key)

        # 清空旧卡片
        while self._list_holder.count():
            item = self._list_holder.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._cards.clear()

        if not infos:
            self._set_empty_hint(
                self.tr("没有符合条件的模型") if not installed_only
                else self.tr("还没有已下载的模型，点击卡片上的「下载」获取"))
            return
        self._clear_empty_hint()

        for m in infos:
            card = ModelCard(m, details[m["name"]], current_model,
                             lang=self._lang)
            card.download_requested.connect(self._on_download)
            card.delete_requested.connect(self._on_delete)
            card.info_requested.connect(self._on_show_info)
            self._list_holder.addWidget(card)
            self._cards[m["name"]] = card

        # 恢复下载中状态（重建列表后仍标记为下载中）
        for name, worker in self._workers.items():
            card = self._cards.get(name)
            if card is not None:
                card.set_downloading(True)

    def _set_empty_hint(self, text: str):
        self._clear_empty_hint()
        self._empty_hint = QLabel(text)
        self._empty_hint.setStyleSheet("color:#86909C;font-size:13px;")
        self._empty_hint.setAlignment(Qt.AlignCenter)
        self._list_holder.addWidget(self._empty_hint)

    def _clear_empty_hint(self):
        if getattr(self, "_empty_hint", None) is not None:
            self._empty_hint.deleteLater()
            self._empty_hint = None

    # ── 动作 ──
    def _browse_model_dir(self):
        """浏览选择模型目录：选完写入文本框并走同一确认流程。"""
        start = self.edit_model_dir.text().strip() or str(resolve_model_dir())
        path = QFileDialog.getExistingDirectory(
            self, self.tr("选择模型目录"), start)
        if path:
            self.edit_model_dir.setText(path)
            self._change_model_dir()

    def _change_model_dir(self):
        """提交新模型目录（回车/失焦/浏览确定）：确认复制当前模型文件
        → 后台复制 → 切换生效。

        复制完成后统一切换目录并刷新（复制期间目录保持不变，避免中间态
        卡片误显示未安装）；复制失败不切换，可重试（已有文件自动跳过）。
        取消弹窗则放弃修改，文本框回显当前目录；空文本/同目录视为无修改。
        """
        cur = str(resolve_model_dir())
        new = self.edit_model_dir.text().strip()
        if not new or self._copy_worker is not None or \
                _norm_path(new) == _norm_path(cur):
            self._update_dir_edit()
            return
        answer = message_dialog.confirm(
            self, self.tr("修改模型目录"),
            self.tr("是否将当前模型文件复制到新路径？")
            + "\n" + self.tr("当前目录：{0}\n新目录：{1}").format(cur, new),
        )
        if not answer:
            self._update_dir_edit()
            return

        target = Path(new)
        self.edit_model_dir.setEnabled(False)
        self.btn_browse_dir.setEnabled(False)
        target.mkdir(parents=True, exist_ok=True)
        dlg = QProgressDialog(self)
        dlg.setRange(0, 0)          # 忙碌指示（文件数未知，按文件回报文案）
        dlg.setCancelButton(None)   # 复制不可中断（半途放弃产生半截目录）
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setLabelText(self.tr("正在复制模型文件…"))
        dlg.setValue(0)             # 强制立即显示
        self._progress_dlg = dlg

        worker = ModelCopyWorker(cur, target, parent=self)
        worker.progress.connect(self._on_copy_progress)
        worker.finished_ok.connect(self._on_copy_ok)
        worker.failed.connect(self._on_copy_failed)
        self._pending_dir = target
        self._copy_worker = worker
        worker.start()

    def _on_copy_progress(self, done: int, total: int):
        dlg = self._progress_dlg
        if dlg is not None:
            dlg.setLabelText(
                self.tr("正在复制模型文件…（{0}/{1}）").format(done, total))

    def _on_copy_ok(self, _n: int):
        # 先取待切换目录（_finish_copy 会清空状态），再统一切换：
        # 环境变量立即生效 + 配置持久化 + 界面刷新
        target = self._pending_dir
        self._finish_copy()
        set_model_dir(target)
        self.config.set("ocr/model_dir", str(target))
        self._update_dir_edit()
        self._refresh_cards()

    def _on_copy_failed(self, error: str):
        self._finish_copy()
        self._update_dir_edit()  # 回显当前目录（未切换）
        message_dialog.show_error(
            self, self.tr("复制失败"),
            self.tr("模型文件复制失败：\n{0}").format(error))

    def _finish_copy(self):
        worker = self._copy_worker
        self._copy_worker = None
        self._pending_dir = None
        if worker is not None:
            worker.deleteLater()
        dlg = self._progress_dlg
        self._progress_dlg = None
        if dlg is not None:
            dlg.reset()
        self.edit_model_dir.setEnabled(True)
        self.btn_browse_dir.setEnabled(True)

    def _on_show_info(self, name: str):
        """弹出模型信息弹窗（数据取自当前卡片，与列表展示一致）。

        使用窗口级模态 + 异步 open()：弹窗保持打开的同时，全屏截图遮罩
        （独立顶层窗口，不在设置窗口层级内）仍可正常框选/识别；exec()
        默认是应用级模态，会禁用遮罩输入（表现为卡死）。open() 立即返回，
        故弹窗必须由本页持有引用，并在 finished 后释放。
        """
        card = self._cards.get(name)
        if card is None:
            return
        existing = self._info_dialog
        if existing is not None:
            try:
                if existing.isVisible():
                    existing.raise_()
                    existing.activateWindow()
                    return
            except RuntimeError:      # C++ 对象已析构（防御）
                self._info_dialog = None
        dlg = ModelInfoDialog(card.info, card.detail, card.installed,
                              card.is_current, lang=self._lang, parent=self)
        dlg.finished.connect(
            lambda _result, d=dlg: self._clear_info_dialog(d))
        self._info_dialog = dlg
        dlg.open()

    def _clear_info_dialog(self, dlg: ModelInfoDialog):
        """模型信息弹窗关闭：释放引用并销毁实例。"""
        if self._info_dialog is dlg:
            self._info_dialog = None
        dlg.deleteLater()

    def _on_download(self, name: str):
        if name in self._workers:
            return
        card = self._cards.get(name)
        if card is not None:
            card.set_downloading(True)
        worker = ModelDownloadWorker(name, parent=self)
        # 进度统一发到页面，按 name 查找当前卡片（列表重建后旧卡片已销毁）
        worker.progress.connect(
            lambda fn, d, s, fd, ft, n=name: self._on_download_progress(
                n, fn, d, s, fd, ft))
        worker.finished_ok.connect(self._on_download_ok)
        worker.failed.connect(self._on_download_failed)
        self._workers[name] = worker
        worker.start()

    def _on_download_progress(self, name: str, filename: str, done: int,
                              size: int, files_done: int, files_total: int):
        card = self._cards.get(name)
        if card is not None:
            card.set_progress(filename, done, size, files_done, files_total)

    def _on_download_ok(self, name: str):
        worker = self._workers.pop(name, None)
        if worker is not None:
            worker.deleteLater()
        self._refresh_cards()

    def _on_download_failed(self, name: str, error: str):
        worker = self._workers.pop(name, None)
        if worker is not None:
            worker.deleteLater()
        self._refresh_cards()
        log = _download_error_log(error)
        text = (
            self.tr("模型 {0} 下载失败：").format(name)
            + "\n"
            + self.tr("请检查网络后重试，或手动下载文件放置到 {0}").format(
                str(resolve_model_dir()))
            + "\n\n"
            + self.tr("失败日志:")
            + "\n"
            + log
        )
        message_dialog.show_error(self, self.tr("下载失败"), text)

    def _on_delete(self, name: str):
        """删除已下载模型：确认后移除本地文件；使用中的模型回退默认。"""
        if name in self._workers:
            return
        card = self._cards.get(name)
        if card is None or not card.installed:
            return
        was_current = (self.config.ocr_model == name)
        msg = self.tr("确定删除模型 {0} 吗？删除后需重新下载才能使用。").format(name)
        if was_current:
            msg += "\n" + self.tr("该模型正在使用中，删除后将回退到其他已下载模型。")
        answer = message_dialog.confirm(
            self, self.tr("删除模型"), msg, danger=True)
        if not answer:
            return
        try:
            delete_model(name)
        except Exception as e:  # noqa: BLE001 磁盘异常透传展示
            message_dialog.show_error(
                self, self.tr("删除失败"),
                self.tr("模型 {0} 删除失败：\n{1}").format(name, e))
            return
        if was_current and self.config.ocr_model == name:
            installed = sorted(installed_names())
            new_default = DEFAULT_MODEL_ID if DEFAULT_MODEL_ID in installed \
                else (installed[0] if installed else DEFAULT_MODEL_ID)
            self.config.ocr_model = new_default
            self.changed.emit()
        self._refresh_cards()
