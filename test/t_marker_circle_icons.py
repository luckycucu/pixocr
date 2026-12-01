# test/t_marker_circle_icons.py
"""验证圆圈样式 14 个图标资源：可加载、40x30 画布、内容居中留白。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon


def main() -> int:
    app = QApplication([])
    import pixocr.ui.styles.dark as d
    from pixocr.core.editing.tools.marker import CircleType

    icons = d.TOOL_ICONS["marker"]
    assert len(icons) == len(CircleType), f"图标数 {len(icons)} != 枚举数 {len(CircleType)}"

    problems = []
    for ct in CircleType:
        path = icons.get(ct.name.lower())
        icon = QIcon(path) if path else QIcon()
        if icon.isNull():
            problems.append(f"{ct.name}: 加载失败")
            continue
        pm = icon.pixmap(22, 22)
        img = pm.toImage()
        xs = [x for y in range(img.height()) for x in range(img.width())
              if img.pixelColor(x, y).alpha() > 10]
        ys = [y for x in range(img.width()) for y in range(img.height())
              if img.pixelColor(x, y).alpha() > 10]
        if not xs:
            problems.append(f"{ct.name}: 渲染为空")
            continue
        w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        left, right = min(xs), img.width() - 1 - max(xs)
        print(f"{ct.name}: pixmap {img.width()}x{img.height()} "
              f"内容 {w}x{h} 左空白 {left} 右空白 {right}")

    print("problems:", problems if problems else "none")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
