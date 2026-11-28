# test/compare_svg_png.py
"""对比 SVG 渲染结果与原 PNG 的 alpha 形状，用于校验矢量复刻是否一致。

用法：
    python test/compare_svg_png.py
"""
import os
import sys

from PySide6.QtGui import QImage, QPainter
from PySide6.QtCore import QCoreApplication, Qt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (png, svg, 渲染尺寸)
PAIRS = [
    ("white/arrow_down.png", "white/arrow_down.svg", (12, 8)),
    ("white/arrow_up.png", "white/arrow_up.svg", (12, 8)),
    ("white/check.png", "white/check.svg", (18, 18)),
    ("black/arrow_down.png", "black/arrow_down.svg", (12, 8)),
    ("black/arrow_up.png", "black/arrow_up.svg", (12, 8)),
]


def chars(img):
    """把图像转成 alpha 分级的字符网格"""
    img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    rows = []
    for y in range(h):
        row = ""
        for x in range(w):
            a = (img.pixelColor(x, y).alpha() * 255) // 256
            row += "#" if a > 200 else ("+" if a > 90 else ("." if a > 10 else " "))
        rows.append("|" + row + "|")
    return rows


def render_svg(path, size):
    img = QImage(size[0], size[1], QImage.Format_RGBA8888)
    img.fill(Qt.transparent)
    p = QPainter(img)
    from PySide6.QtSvg import QSvgRenderer

    r = QSvgRenderer(path)
    if not r.isValid():
        raise RuntimeError(f"SVG 无效: {path}")
    r.render(p)
    p.end()
    return img


def main():
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)  # noqa: F841
    base = os.path.join(ROOT, "pixocr", "resources", "icon")
    worst = 0.0
    for png_rel, svg_rel, size in PAIRS:
        png = QImage(os.path.join(base, png_rel)).convertToFormat(QImage.Format_RGBA8888)
        svg = render_svg(os.path.join(base, svg_rel), size)
        a_rows, b_rows = chars(png), chars(svg)
        print(f"=== {png_rel}  vs  {svg_rel}")
        print("   PNG                          SVG")
        for ra, rb in zip(a_rows, b_rows):
            print(f"|{ra:^30}| |{rb:^30}|")
        # 差异统计（alpha 平均绝对差，0-255）
        diff, total = 0, 0
        for y in range(size[1]):
            for x in range(size[0]):
                da = abs(png.pixelColor(x, y).alpha() - svg.pixelColor(x, y).alpha())
                diff += da
                total += 255
        err = diff / total
        worst = max(worst, err)
        print(f"→ alpha 平均绝对误差: {err*100:.2f}%\n")
    print(f"最大误差: {worst*100:.2f}%")


if __name__ == "__main__":
    main()
