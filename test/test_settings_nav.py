# test/test_settings_nav.py
"""设置窗口左侧导航回归测试：宽高尺寸 + 选中态（白字/加大加粗/白色图标）。

- 对话框固定 680×640，左侧菜单固定 172px：英文最长项「OCR Models」
  选中态加粗 16px 时仍完整显示（不再省略为「OCR Mod…」）；
- 选中项：白色图标（NAV_ICONS_SELECTED）+ 白字（QSS ::item:selected）
  + 字号 14→16 加粗（程序化 item 字体，优先于 QSS ::item 字体）；
- 行高沿用原实现自然行高（探针实测，本机 46px，QSS margin 2px 保留项间
  空隙），统一 sizeHint 后切换选中行高不跳动；不得回退到按字体 metrics
  手算的小行高（曾致行高压小、间距消失）；
- 英文/中文、浅色/深色主题均验证。

平台说明：字体 metrics 与像素采样依赖真实字体，offscreen 平台无字体
可用（QFontDatabase 为空），故用 windows 平台 + WA_DontShowOnScreen
渲染（不上屏，无窗口闪现）。
"""
import os
import sys
import tempfile

from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import Qt, QPoint, QSize
from PySide6.QtGui import QFont, QFontMetrics, QIcon
from PySide6.QtWidgets import QApplication

app = QApplication([])

from pixocr.utils import i18n
from pixocr.utils.config import AppConfig
from pixocr.ui.styles import style

# 配置重定向到临时目录，避免污染用户真实 ~/.pixocr/config.json
AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1


def make_dialog(lang, theme):
    cfg = AppConfig()
    cfg.language = lang
    cfg.theme = theme
    i18n.install(lang)
    style.set_active(theme)
    from pixocr.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog(cfg)
    dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
    dlg.show()
    app.processEvents()
    app.processEvents()
    return dlg


def icon_image(item):
    return item.icon().pixmap(QSize(18, 18)).toImage()


# ── 尺寸 ──
from pixocr.ui.settings_dialog import _NAV_WIDTH

dlg = make_dialog("en_US", "light")
check("dialog size", (dlg.width(), dlg.height()) == (680, 640))
check("nav width", dlg.list_nav.width() == _NAV_WIDTH == 172)

# 行高统一：全部 item sizeHint 相同，沿用原实现自然行高（探针实测，本机 46px）
# ——不得回退到按字体 metrics 手算的小行高（曾致行高压小、项间空隙消失）
f_sel = QFont()
f_sel.setPixelSize(16)
f_sel.setBold(True)
need_h = QFontMetrics(f_sel).height() + 12  # 大字 + QSS padding 4px×2 + margin 2px×2
hints = [dlg.list_nav.item(i).sizeHint() for i in range(dlg.list_nav.count())]
check("uniform sizeHint", len(set(hints)) == 1)
check("sizeHint fits bold16", hints[0].height() >= need_h)
check("row height not shrunk", hints[0].height() >= 40)
check("row heights equal",
      len({dlg.list_nav.visualItemRect(dlg.list_nav.item(i)).height()
           for i in range(dlg.list_nav.count())}) == 1)

# ── 选中态字体与图标（浅色主题：常规黑图标 / 选中白图标） ──
# 初始无选中（currentRow -1，与既有行为一致）：全部项常规字体+常规图标
check("initial no selection", dlg.list_nav.currentRow() == -1)
first = dlg.list_nav.item(0)
check("initial font normal",
      not first.font().bold() and first.font().pixelSize() == 14)
black_ref = QIcon(":/resources/icon/black/nav_system.svg").pixmap(QSize(18, 18)).toImage()
white_ref = QIcon(":/resources/icon/white/nav_system.svg").pixmap(QSize(18, 18)).toImage()
check("initial icon black", icon_image(first) == black_ref)

# 选中第 0 项 → 加粗 16px 白图标
dlg.list_nav.setCurrentRow(0)
app.processEvents()
check("selected font bold16",
      first.font().bold() and first.font().pixelSize() == 16)
check("selected icon white", icon_image(first) == white_ref)
check("other item stays normal",
      not dlg.list_nav.item(1).font().bold()
      and dlg.list_nav.item(1).font().pixelSize() == 14)
check("selected/unselected icons differ",
      icon_image(first) != icon_image(dlg.list_nav.item(1)))

# 行间空隙：选中高亮框按 QSS margin 2px 内缩，相邻项高亮框之间留有空隙
row0 = dlg.list_nav.visualItemRect(dlg.list_nav.item(0))
top_left = dlg.list_nav.viewport().mapTo(dlg, row0.topLeft())
img_gap = dlg.grab().toImage()
dpr = img_gap.width() / dlg.width()
# 扫描第 0 行区域内的蓝色高亮像素行（浅色主题 #5897FB）
ys = []
y0 = int(top_left.y() * dpr)
x0 = int(top_left.x() * dpr)
for y in range(y0, y0 + int(row0.height() * dpr)):
    for x in range(x0, x0 + int(60 * dpr)):
        c = img_gap.pixelColor(x, y)
        if abs(c.red() - 0x58) < 30 and abs(c.green() - 0x97) < 30 and c.blue() > 200:
            ys.append(y)
            break
check("highlight box found", bool(ys))
box_h = (max(ys) - min(ys) + 1) / dpr
check("highlight box inset by margin", box_h <= row0.height() - 3)

# 切换选中 → 字体/图标跟随迁移，原选中项恢复常规态
dlg.list_nav.setCurrentRow(2)
app.processEvents()
sel2 = dlg.list_nav.item(2)
old1 = dlg.list_nav.item(0)
check("new selected bold16",
      sel2.font().bold() and sel2.font().pixelSize() == 16)
check("new selected icon white", icon_image(sel2)
      == QIcon(":/resources/icon/white/nav_ocr_model.svg").pixmap(QSize(18, 18)).toImage())
check("old selected restored",
      not old1.font().bold() and old1.font().pixelSize() == 14)
check("old selected icon black", icon_image(old1)
      == QIcon(":/resources/icon/black/nav_system.svg").pixmap(QSize(18, 18)).toImage())
check("stack follows selection", dlg.stack.currentIndex() == 2)

# ── 英文最长项不被省略：菜单宽 ≥ 图标18 + 选中态文本宽 + padding/margin 余量 ──
adv = QFontMetrics(f_sel).horizontalAdvance("OCR Models")
overhead = 18 + 20 + 16  # 图标 + QSS ::item padding 10px×2 + margin 8px×2
check("en OCR Models fits nav", adv + overhead <= _NAV_WIDTH)

# ── 深色主题：选中态同白图标（常规态已是白色） ──
dlg.deleteLater()
dlg = make_dialog("en_US", "dark")
dlg.list_nav.setCurrentRow(0)
app.processEvents()
sel = dlg.list_nav.item(0)
check("dark selected icon white", icon_image(sel)
      == QIcon(":/resources/icon/white/nav_system.svg").pixmap(QSize(18, 18)).toImage())
check("dark selected font bold16",
      sel.font().bold() and sel.font().pixelSize() == 16)

# ── QSS 选中态白字（两主题） ──
import re
for theme in ("light", "dark"):
    qss = style.get(theme, "settings_dialog")
    m = re.search(
        r"QListWidget#navList::item:selected\s*\{([^}]*)\}", qss)
    check(f"{theme} selected rule", m is not None)
    check(f"{theme} selected white text",
          "color: #FFFFFF" in m.group(1))

dlg.deleteLater()
print(f"OK: {PASS} checks passed")
