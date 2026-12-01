# test/test_save_rules.py
"""保存页「规则说明」行回归测试：说明本体收纳进弹窗。

- 原多行内联说明标签移除，行改为「规则说明:」标签 + 定宽「查看」按钮，
  按钮与表单其他行左缘对齐、与行标签垂直居中；
- 点击「查看」打开 SaveRulesDialog 弹窗（frameless 圆角外观，同
  模型信息/翻译服务弹窗）：变量-说明两列网格纵向对齐、示例框、
  内容文本均可鼠标选中复制、底部「关闭」按钮可接受关闭；
- 浅/深主题均有 save_rules_dialog QSS（主题跟随配色），失效的
  hint_label 组件已移除（get_component 返回空串）。

store 用临时目录，不触碰真实用户配置。

平台说明：文字宽度/网格几何断言依赖真实字体 metrics，offscreen 平台
无字体可用（QFontDatabase 为空），故用 windows 平台 +
WA_DontShowOnScreen 渲染（不上屏，无窗口闪现）。
"""
import os
import sys
import tempfile

from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import (
    QApplication, QDialog, QFormLayout, QLabel, QPushButton,
)

app = QApplication([])

from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.settings.save_page import (
    SavePage, SaveRulesDialog, _VAR_ROWS, _EXAMPLE_TEXT,
)

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1


def show_hidden(w):
    """WA_DontShowOnScreen + show：完成布局/polish 但窗口不上屏。"""
    w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.show()
    app.processEvents()
    app.processEvents()


def pos_in(host, w):
    return w.mapTo(host, QPoint(0, 0))


cfg = AppConfig()
page = SavePage(cfg)
show_hidden(page)

# ── 1. 行布局：规则说明标签 + 查看按钮，旧标签移除 ──
check("old hint label removed", getattr(page, "lbl_var_hint", None) is None)

row_label = row_field = None
form = page._form
for r in range(form.rowCount()):
    it_l = form.itemAt(r, QFormLayout.LabelRole)
    w_l = it_l.widget() if it_l is not None else None
    if w_l is not None and w_l.text() == "规则说明:":
        row_label = w_l
        it_f = form.itemAt(r, QFormLayout.FieldRole)
        row_field = it_f.widget() if it_f is not None else None
check("rules label present", row_label is not None)
check("rules field is view button", row_field is page.btn_rules)

# 按钮定宽不随字段列拉伸（AllNonFixedFieldsGrow 下 QPushButton 会横向膨胀）
check("button fixed width", page.btn_rules.width() < 100)

# 左缘与字段列对齐（combo_format 随字段列增长，其 x 即字段列左缘）；
# 与行标签垂直居中
check("button left-aligned with field column",
      pos_in(page, page.btn_rules).x() == pos_in(page, page.combo_format).x())
btn_cy = pos_in(page, page.btn_rules).y() + page.btn_rules.height() / 2
lbl_cy = pos_in(page, row_label).y() + row_label.height() / 2
check("button vertical-centered with label", abs(btn_cy - lbl_cy) <= 2)

# ── 2. 点击「查看」打开弹窗（exec 打桩防阻塞） ──
opened = []
_orig_exec = SaveRulesDialog.exec
SaveRulesDialog.exec = lambda self: opened.append(self)
try:
    page.btn_rules.click()
finally:
    SaveRulesDialog.exec = _orig_exec
check("click opens dialog", len(opened) == 1 and opened[0].parent() is page)

# ── 3. 弹窗内容：两列网格纵向对齐 + 示例框 + 关闭按钮 ──
for theme in ("light", "dark"):
    style.set_active(theme)
    dlg = SaveRulesDialog()
    show_hidden(dlg)
    check(f"[{theme}] window modal", dlg.windowModality() == Qt.WindowModal)

    names = [w for w in dlg.findChildren(QLabel) if w.objectName() == "infoVarName"]
    descs = [w for w in dlg.findChildren(QLabel) if w.objectName() == "infoVarDesc"]
    check(f"[{theme}] var rows count", len(names) == len(_VAR_ROWS)
          and len(descs) == len(_VAR_ROWS))

    # 行序与 _VAR_ROWS 一致（按 y 排序后变量名依次对应）
    names.sort(key=lambda w: pos_in(dlg, w).y())
    descs.sort(key=lambda w: pos_in(dlg, w).y())
    check(f"[{theme}] row order matches data",
          [w.text() for w in names] == [n for n, _ in _VAR_ROWS])

    # 两列各自纵向对齐：变量名列同 x、说明列同 x，且说明列在右
    nx = {pos_in(dlg, w).x() for w in names}
    dx = {pos_in(dlg, w).x() for w in descs}
    check(f"[{theme}] name column aligned", len(nx) == 1)
    check(f"[{theme}] desc column aligned", len(dx) == 1)
    check(f"[{theme}] desc column right of name", min(dx) > max(nx) + 20)

    # 示例框：完整字面量（中/英前缀均可）+ 可复制（鼠标选中）
    example = dlg.findChild(QLabel, "infoExampleText")
    check(f"[{theme}] example box text", example is not None and example.text() in (
        "例如：" + _EXAMPLE_TEXT, "Example:" + _EXAMPLE_TEXT))
    check(f"[{theme}] example selectable",
          bool(example.textInteractionFlags() & Qt.TextSelectableByMouse))

    # 全部内容文本均可复制：引导行/变量名/说明列（标题栏标题不参与）
    intro = dlg.findChild(QLabel, "infoIntro")
    check(f"[{theme}] all content selectable", all(
        bool(w.textInteractionFlags() & Qt.TextSelectableByMouse)
        for w in (*names, *descs, example, intro)))

    # 底部「关闭」按钮可接受关闭
    btn_ok = dlg.findChild(QPushButton, "infoBtn")
    check(f"[{theme}] close button present", btn_ok is not None)
    btn_ok.click()
    check(f"[{theme}] close accepts", dlg.result() == QDialog.Accepted)

    # 渲染冒烟：grab 非空
    img = dlg.grab().toImage()
    check(f"[{theme}] renders non-empty", not img.isNull()
          and img.width() > 0)

# ── 4. 主题 QSS：两主题均注册 save_rules_dialog，hint_label 已移除 ──
qss_light = style.get("light", "save_rules_dialog")
qss_dark = style.get("dark", "save_rules_dialog")
check("light qss registered", "saveRulesDialog" in qss_light
      and "infoVarName" in qss_light
      and "background-color: #FFFFFF" in qss_light)
check("dark qss registered", "saveRulesDialog" in qss_dark
      and "infoVarName" in qss_dark
      and "background-color: #1A1A1A" in qss_dark)
check("dead hint_label removed",
      style.get("light", "hint_label") == ""
      and style.get("dark", "hint_label") == "")

print(f"OK: {PASS} checks passed")
