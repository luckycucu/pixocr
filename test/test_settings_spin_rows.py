# test/test_settings_spin_rows.py
"""设置页数值框行几何回归测试：行高贴合控件、标签与数值框垂直居中。

- make_unit_box（数值框+单位标签）包装成行 widget 后清零布局边距：
  QWindows11Style 下默认边距 9px×2 曾把行 widget 撑到 spin 高 +18px
  （56 vs 38），表单行标签按整行对齐 → 与数值框中心错位 13px；
- settings_dialog QSS 给 QSpinBox/QDoubleSpinBox 限高：QSS max-height 按
  内容盒语义生效（内容 20 + padding 12 + 边框 2 = 控件 34），与同 QSS 的
  QComboBox 同高（QWindows11Style 的 QAbstractSpinBox sizeHint 原高 4px）；
- 覆盖带单位行的页面（保存 张/天、OCR 条、贴图 %、剪贴板 条），
  布局字段行（直接 addRow 布局，QFormLayout 自行压实）与包装行 widget
  行（保存页）均需满足行高贴合、双标签居中；
- 全局锁：所有可见数值框高度 ≤ 所有可见下拉框高度（限高规则生效）。

需要真实 SettingsDialog 样式（QSS 由对话框统一应用，单页裸控件测不到）；
store 用临时目录，不触碰真实用户配置。

平台说明：几何断言依赖真实字体 metrics，offscreen 平台无字体可用
（QFontDatabase 为空），故用 windows 平台 + WA_DontShowOnScreen 渲染
（不上屏，无窗口闪现）。
"""
import os
import sys
import tempfile

from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QSpinBox,
)

app = QApplication([])

from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style
from pixocr.ui.settings_dialog import SettingsDialog

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1


def show_hidden(dlg):
    dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
    dlg.show()
    app.processEvents()
    app.processEvents()


def center_y(page, w):
    p = w.mapTo(page, QPoint(0, 0))
    return p.y() + w.height() / 2


def goto(dlg, page):
    dlg.list_nav.setCurrentRow(dlg.pages.index(page))
    app.processEvents()
    app.processEvents()


def form_label_for(page, target):
    """target（行 widget 或行内数值框）所在表单行的行标签控件。"""
    form = page._form
    for r in range(form.rowCount()):
        it_f = form.itemAt(r, QFormLayout.FieldRole)
        if it_f is None:
            continue
        hit = it_f.widget() is target
        if not hit and it_f.layout() is not None:
            hit = any(it_f.layout().itemAt(i).widget() is target
                      for i in range(it_f.layout().count()))
        if hit:
            it_l = form.itemAt(r, QFormLayout.LabelRole)
            return it_l.widget() if it_l is not None else None
    return None


def spins_of(page):
    return [w for w in page.findChildren(QSpinBox) + page.findChildren(QDoubleSpinBox)
            if w.isVisible()]


def check_unit_rows(dlg, page, tag):
    """页内全部 unitLabel 行：行高贴合数值框、单位标签/表单行标签垂直居中。"""
    goto(dlg, page)
    for unit in page.findChildren(QLabel, "unitLabel"):
        if not unit.isVisible():
            continue
        row = unit.parentWidget()
        # 包装行 widget：unit 是其布局的直接子项；布局字段行（直接 addRow
        # 布局）的 unit 父控件是页面/滚动内容本身，其所在布局非单行布局
        wrapped = (row is not page and row.layout() is not None
                   and row.layout().indexOf(unit) >= 0)
        spin = min(spins_of(page),
                   key=lambda sp: abs(center_y(page, sp) - center_y(page, unit)))
        check(f"[{tag}] unit row spin found ({unit.text()})",
              abs(center_y(page, spin) - center_y(page, unit)) <= 20)

        # 行高贴合：包装行不再被布局默认边距撑高（原 56 vs spin 38）
        if wrapped:
            check(f"[{tag}] row height fits spin ({unit.text()})",
                  row.height() == spin.height())
        # 单位标签与数值框垂直居中
        check(f"[{tag}] unit label centered ({unit.text()})",
              abs(center_y(page, unit) - center_y(page, spin)) <= 1)
        # 表单行标签与数值框垂直居中（原错位 13px）
        lbl = form_label_for(page, row if wrapped else spin)
        check(f"[{tag}] form label found ({unit.text()})", lbl is not None)
        if lbl is not None:
            check(f"[{tag}] form label centered ({unit.text()})",
                  abs(center_y(page, lbl) - center_y(page, spin)) <= 2)
        yield spin


cfg = AppConfig()
for theme in ("light", "dark"):
    style.set_active(theme)
    dlg = SettingsDialog(cfg)
    show_hidden(dlg)

    # ── 保存页：数量/天数两行（包装行 widget，原缺陷所在） ──
    save = dlg.save_page
    for spin in check_unit_rows(dlg, save, f"{theme}:save"):
        pass
    # 数值框与同页下拉框同高（QSS 限高生效；同受表单行高压实，可比）
    combo = save.combo_mode if save.combo_mode.isVisible() else save.combo_format
    check(f"[{theme}:save] spin height == combo height",
          save.spin_history_count.height() == combo.height())
    # 切到「按天数」后天数行同样满足
    save.combo_mode.setCurrentIndex(1)
    app.processEvents()
    for spin in check_unit_rows(dlg, save, f"{theme}:save-days"):
        pass

    # ── OCR / 贴图 / 剪贴板页（布局字段行） ──
    for spin in check_unit_rows(dlg, dlg.ocr_page, f"{theme}:ocr"):
        pass
    for spin in check_unit_rows(dlg, dlg.pin_page, f"{theme}:pin"):
        pass
    for spin in check_unit_rows(dlg, dlg.clipboard_page, f"{theme}:clipboard"):
        pass

    # ── 全局限高：所有可见数值框不高于任何可见下拉框 ──
    all_spins, all_combos = [], []
    for page in dlg.pages:
        goto(dlg, page)
        all_spins += spins_of(page)
        all_combos += [c for c in page.findChildren(QComboBox) if c.isVisible()]
    check(f"[{theme}] spin not taller than combo",
          max(s.height() for s in all_spins)
          <= max(c.height() for c in all_combos))

    dlg.close()

print(f"OK: {PASS} checks passed")
