# pixocr/ui/ocr/latex_panel.py
"""OCR 工具窗口 — 右侧 LaTeX 公式预览视图。

把左侧编辑区的 LaTeX 文本经 ziamath 渲染为公式图（棋盘格背景上
缩放/平移查看，交互同原图查看器）；标题栏右侧「保存」按钮弹出
格式菜单：SVG（ziamath 原生导出）/ PNG（pillow_lunasvg 栅格化，
参考 examples/latex2img/t2.py）。

仅当当前识别模型为公式识别模型（语言清单含 latex）时启用，
入口按钮的显隐由 LeftPanel.update_preview_visibility 控制。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QStackedLayout, QLabel, QPushButton,
    QFileDialog,
)

from pixocr.core import latex
from pixocr.ui.ocr.base import _title_bar_frame, _save_format_menu
from pixocr.ui.ocr.screenshot_panel import ImageViewer
from pixocr.ui.widgets import message_dialog


class LatexPanel(QWidget):
    """公式预览视图：标题栏（标题+保存菜单）+ 可缩放公式查看器。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._svg = ""  # 当前渲染的 SVG 源码（保存用），空表示无可保存内容
        self._build_ui()

    # ── 界面构建 ──────────────────────────────
    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._build_title_bar())

        # 查看器与提示文字叠加（StackAll）：无内容/解析失败时提示居中显示
        body = QWidget()
        self._stack = QStackedLayout(body)
        self._stack.setStackingMode(QStackedLayout.StackAll)
        self.viewer = ImageViewer(QPixmap())
        self._stack.addWidget(self.viewer)
        self.hint = QLabel(self.tr("暂无可预览的公式"))
        self.hint.setProperty("class", "latexHint")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hint.setStyleSheet("background:transparent")
        self._stack.addWidget(self.hint)
        lay.addWidget(body, 1)

    def _build_title_bar(self) -> QFrame:
        """标题栏：居中标题（同原图查看器）+ 右侧保存按钮。"""
        self.save_btn = QPushButton()
        self.save_btn.setObjectName("panelSaveBtn")
        self.save_btn.setFixedSize(24, 22)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setToolTip(self.tr("保存公式"))
        self.save_btn.clicked.connect(self._show_save_menu)
        return _title_bar_frame(self.tr("公式预览"), self.save_btn)

    # ── 内容更新 ──────────────────────────────
    def set_latex(self, text: str):
        """渲染并显示公式文本；空文本/解析失败时显示提示、清空查看器。"""
        try:
            svg = latex.latex_to_svg(text)
            img = latex.svg_to_qimage(svg)
        except latex.LatexRenderError:
            self._show_hint(self.tr("公式解析失败，请检查 LaTeX 语法"))
            return
        self._svg = svg
        self.hint.hide()
        # StackAll 模式下置顶当前项：提示显示时盖在查看器上方
        self._stack.setCurrentWidget(self.viewer)
        self.viewer.set_pixmap(QPixmap.fromImage(img))

    def _show_hint(self, text: str):
        self._svg = ""
        self.viewer.set_pixmap(QPixmap())
        self.hint.setText(text)
        self.hint.show()
        self._stack.setCurrentWidget(self.hint)

    # ── 保存（SVG / PNG） ─────────────────────
    def _show_save_menu(self):
        _save_format_menu(self.save_btn, (
            (self.tr("保存为 SVG"), self._save_svg),
            (self.tr("保存为 PNG"), self._save_png),
        ))

    def _save_svg(self):
        """保存 SVG（ziamath 原生导出的矢量源码）。"""
        if not self._svg:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("保存为 SVG"), "formula.svg", "SVG (*.svg)")
        if not path:
            return
        try:
            Path(path).write_text(self._svg, encoding="utf-8")
        except OSError as e:
            message_dialog.show_error(
                self, "PixOCR", self.tr("保存失败：{0}").format(e))

    def _save_png(self):
        """保存 PNG（pillow_lunasvg 高倍率栅格化，参考 examples/latex2img/t2.py）。"""
        if not self._svg:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("保存为 PNG"), "formula.png", "PNG (*.png)")
        if not path:
            return
        try:
            Path(path).write_bytes(latex.svg_to_png_bytes(self._svg))
        except OSError as e:
            message_dialog.show_error(
                self, "PixOCR", self.tr("保存失败：{0}").format(e))
