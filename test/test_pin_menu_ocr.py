# test/test_pin_menu_ocr.py
"""贴图右键菜单「OCR识别」项测试：
- 菜单在「编辑标注」上方新增「OCR识别」项（中间仅允许分隔符）；
- 点击 OCR识别 项发射 ocr_requested 信号，携带贴图原图（与编辑栏「OCR」按钮同一入口）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt, QPoint


def main() -> int:
    app = QApplication([])
    from pixocr.ui.pin_window import PinWindow
    from pixocr.ui.widgets.pin_context_menu import PinContextMenu
    from pixocr.utils.config import AppConfig

    problems = []

    pm = QPixmap(200, 150)
    pm.fill(Qt.red)
    win = PinWindow(pm, pos=QPoint(10, 10), opacity=100, config=AppConfig())

    menu = PinContextMenu(win)._build_menu()
    acts = menu.actions()
    texts = [a.text().split("\t")[0] for a in acts]

    # ── 「OCR识别」项存在且紧邻「编辑标注」上方（允许分隔符） ──
    if "OCR识别" not in texts:
        problems.append(f"菜单缺少「OCR识别」项：{texts}")
    else:
        i_ocr = texts.index("OCR识别")
        # 分隔符在 QMenu 中是空文本 action，比较顺序时忽略
        labels = [t for t in texts if t]
        i_ocr_label = labels.index("OCR识别")
        i_edit_label = labels.index("编辑标注") if "编辑标注" in labels else -1
        if i_edit_label < 0:
            problems.append(f"菜单缺少「编辑标注」项：{texts}")
        elif i_edit_label - i_ocr_label != 1:
            problems.append(f"「OCR识别」未紧邻「编辑标注」上方：顺序={texts}")
        if not acts[i_ocr].isEnabled():
            problems.append("「OCR识别」项应为可用状态")

    # ── 触发 OCR识别 项 → 发射 ocr_requested（携带原图） ──
    emitted = []
    win.ocr_requested.connect(lambda p: emitted.append(p))
    i_ocr = texts.index("OCR识别") if "OCR识别" in texts else -1
    if i_ocr >= 0:
        acts[i_ocr].trigger()
    if not emitted:
        problems.append("点击「OCR识别」项未发射 ocr_requested")
    elif emitted[0].toImage() != win.original_pixmap.toImage():
        # 信号发射会重新包装 QPixmap（与原 Python 对象不同一），按像素内容比对
        problems.append("ocr_requested 携带的不是贴图原图")

    win.close()
    print("问题：" + "；".join(problems) if problems else "OK：贴图右键菜单「OCR识别」项验证通过")
    return len(problems)


if __name__ == "__main__":
    sys.exit(main())
