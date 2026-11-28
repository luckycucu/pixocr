"""
设置页面公共基类与辅助函数
- 每个设置页继承 BaseSettingsPage，自身构建 UI、加载、连接信号
- 配置变更只发 changed 信号，由 SettingsDialog 统一桥接到 settings_changed
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QVBoxLayout, QFormLayout, QHBoxLayout,
    QLabel, QSpinBox, QDoubleSpinBox, QComboBox, QFrame, QWidget, QScrollArea, QSizePolicy,
    QPushButton, QSpacerItem,
)

from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style


class NoWheelComboBox(QComboBox):
    """设置页下拉框：悬停滚轮不再切换选项（防误触），仅支持点击选择"""

    def wheelEvent(self, event):
        event.ignore()


class NoWheelSpinBox(QSpinBox):
    """设置页数值输入框：禁用滚轮调节数值，仅支持点击/键入"""

    def wheelEvent(self, event):
        event.ignore()


class NoWheelDoubleSpinBox(QDoubleSpinBox):
    """设置页小数输入框：禁用滚轮调节数值，仅支持点击/键入"""

    def wheelEvent(self, event):
        event.ignore()


def make_unit_box(spin: NoWheelSpinBox, unit: str) -> QHBoxLayout:
    """SpinBox + 右侧单位标签"""
    box = QHBoxLayout()
    # 清零样式默认布局边距：包装成行 widget 后不再被撑高（QWindows11Style
    # 下默认边距 9px×2 使行高超出控件 18px，表单行标签与数值框错位）
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(6)
    lbl_unit = QLabel(unit)
    lbl_unit.setObjectName("unitLabel")
    # 垂直居中：行若被拉伸，数值框保持居中而非跟随填满
    box.addWidget(spin, 1, Qt.AlignVCenter)
    box.addWidget(lbl_unit, 0, Qt.AlignLeft | Qt.AlignVCenter)
    return box


class BaseSettingsPage(QWidget):
    """设置页基类：build → load → connect 的固定构造流程"""

    changed = Signal()
    _title = ""

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.config = config
        # 加载抑制标志：load_from_config() 期间控件信号触发的处理器
        # 只写回配置、不广播 changed（避免刷新时误触发主题/语言级联与注册表副作用）
        self._loading = False
        # 页面标题由各子类以 QT_TRANSLATE_NOOP 定义，按子类上下文翻译
        self._root_layout: QVBoxLayout | None = None
        self._tail_spacer: QSpacerItem | None = None
        self._form = self._create_form(self.tr(self._title))
        self._build()
        self._load()
        self._connect()

    def load_from_config(self):
        """从配置刷新全部控件显示（抑制变更广播）。

        供对话框每次打开前调用：实例常驻后，外部（截图/贴图会话写穿的
        编辑默认值等）对配置的修改需要重新同步到 UI。
        """
        self._loading = True
        try:
            self._load()
        finally:
            self._loading = False

    def _create_form(
        self, title: str,
        scroll: bool = False,
        content_spacing: int = 12,
        right_margin: int = 0,
    ) -> QFormLayout:
        """创建内容页（标题 + 分隔线 + 表单），返回表单布局。

        scroll=True 时表单包进滚动区，防止行数过多超出固定对话框高度。
        """
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 5)
        v.setSpacing(5)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("sectionTitle")
        v.addWidget(lbl_title, 0, Qt.AlignLeft)

        line = QFrame()
        line.setObjectName("sectionLine")
        line.setFixedHeight(1)
        v.addWidget(line)

        form = QFormLayout()
        form.setSpacing(content_spacing)
        form.setContentsMargins(0, 10, right_margin, 0)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self._root_layout = v
        if scroll:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setStyleSheet(style.get_component("scroll_area"))
            content = QWidget()
            content.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            content.setLayout(form)
            area.setWidget(content)
            v.addWidget(area, 1)
            self._tail_spacer = None
        else:
            v.addLayout(form)
            self._tail_spacer = QSpacerItem(
                0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding
            )
            v.addItem(self._tail_spacer)

        self._add_reset_button(v)

        return form

    def add_after_form(self, widget: QWidget):
        """在表单之后、底部弹性空白与「恢复默认值」按钮之前插入整宽控件

        供「关于」等附加分组使用：紧跟表单内容排布，不会被弹性空白推到窗口底部。
        滚动页无尾部留白，则插在重置按钮之前（仍在滚动区外，不随内容滚动）。
        """
        if self._root_layout is None:
            raise RuntimeError("add_after_form 必须在 _create_form 之后调用")
        if self._tail_spacer is not None:
            index = self._root_layout.indexOf(self._tail_spacer)
        else:
            index = self._root_layout.count() - 1
        self._root_layout.insertWidget(index, widget)

    def _add_reset_button(self, layout: QVBoxLayout):
        """页面底部靠右「恢复默认值」按钮（始终可见，不随滚动区滚动）"""
        btn = QPushButton(self.tr("恢复默认值"))
        btn.setObjectName("btnResetPage")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(self.tr("将本页所有设置恢复为默认值"))
        btn.clicked.connect(self._on_reset)
        layout.addWidget(btn, 0, Qt.AlignRight)
        return btn

    # ---- 子类实现 ----
    def _build(self):
        raise NotImplementedError

    def _load(self):
        raise NotImplementedError

    def _connect(self):
        raise NotImplementedError

    # ---- 即时应用 ----
    def _apply(self, key: str, value):
        self.config.set(key, value)
        if not self._loading:
            self.changed.emit()

    def _make_check(self, key: str):
        return lambda checked: self._apply(key, bool(checked))

    def _make_int(self, key: str):
        return lambda value: self._apply(key, int(value))

    def _make_str(self, key: str):
        return lambda text: self._apply(key, text)

    # ---- 重置本页设置 ----
    def _get_reset_keys(self) -> tuple:
        """子类返回本页管理的全部配置键，供「重置设置」回退默认值"""
        raise NotImplementedError

    def _on_reset(self):
        """重置本页全部配置（回退默认值）→ 刷新 UI → 通知外部"""
        self.config.reset(self._get_reset_keys())
        self._load()
        self.changed.emit()