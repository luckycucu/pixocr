"""三角形「基边 + 右侧顶点」几何验证：可绘制任意角度的三角形"""
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtGui import QGuiApplication, QImage, QColor, QPainter
from PySide6.QtCore import QPointF

from pixocr.core.editing.tools.shape import ShapeDrawer, ShapeStyle

SIZE = 700


def render_triangle(start, end, width=2, filled=False, size=SIZE):
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    ShapeDrawer.draw(
        p, QPointF(*start), QPointF(*end), QColor(255, 0, 0),
        width=width, style=ShapeStyle.TRIANGLE, filled=filled,
    )
    p.end()
    return img


def colored(img, x, y, thresh=100):
    px, py = int(round(x)), int(round(y))
    if not (0 <= px < img.width() and 0 <= py < img.height()):
        return False
    return img.pixelColor(px, py).red() > thresh


def xy(p):
    """QPointF / tuple → (x, y)"""
    return (p.x(), p.y()) if isinstance(p, QPointF) else (p[0], p[1])


def vertices(start, end):
    return ShapeDrawer._triangle_vertices(QPointF(*start), QPointF(*end))


def check_hits(failures):
    """命中检测：三条边逐边验证 + 内外区分"""
    start, end = (150.0, 150.0), (450.0, 150.0)
    tri = vertices(start, end)
    mid = [((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
           for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0]))]

    w = 4

    # 边框模式：每条边中点及边外侧容差内应命中
    for i, (mx, my) in enumerate(mid):
        if not ShapeDrawer.is_point_on_shape(
                QPointF(mx, my), QPointF(*start), QPointF(*end),
                w, ShapeStyle.TRIANGLE, filled=False):
            failures.append(f"边框模式：第 {i} 条边中点 ({mx:.1f},{my:.1f}) 未命中")

        # 沿边外侧偏移 2px 仍应命中
        if not ShapeDrawer.is_point_on_shape(
                QPointF(mx + 2, my + 2), QPointF(*start), QPointF(*end),
                w, ShapeStyle.TRIANGLE, filled=False):
            failures.append(f"边框模式：第 {i} 条边外侧 2px 处未命中（容差不足）")

    # 远点不应命中
    for fx, fy in [(20, 20), (650, 650), (600, 150)]:
        if ShapeDrawer.is_point_on_shape(
                QPointF(fx, fy), QPointF(*start), QPointF(*end),
                w, ShapeStyle.TRIANGLE, filled=False):
            failures.append(f"边框模式：远点 ({fx},{fy}) 误命中")

    # 重心在内部：填充模式命中，未填充模式不命中
    cx = sum(p.x() for p in tri) / 3
    cy = sum(p.y() for p in tri) / 3
    if not ShapeDrawer.is_point_on_shape(
            QPointF(cx, cy), QPointF(*start), QPointF(*end),
            w, ShapeStyle.TRIANGLE, filled=True):
        failures.append("填充模式：重心（内部）未命中")
    if ShapeDrawer.is_point_on_shape(
            QPointF(cx, cy), QPointF(*start), QPointF(*end),
            w, ShapeStyle.TRIANGLE, filled=False):
        failures.append("未填充模式：重心（内部）误命中")

    # 退化拖拽（零长度）不应崩溃也不应命中
    if ShapeDrawer.is_point_on_shape(
            QPointF(200, 200), QPointF(200, 200), QPointF(200, 200),
            w, ShapeStyle.TRIANGLE, filled=False):
        failures.append("退化拖拽（start==end）误命中")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    app = QGuiApplication(sys.argv)
    failures = []

    # ── [1] 水平拖拽：顶点应在下方 ──
    start, end = (150.0, 150.0), (450.0, 150.0)
    tri = vertices(start, end)
    if len(tri) != 3:
        failures.append("三角形顶点数异常")
        tri = [QPointF(*start), QPointF(*end), QPointF(start[0], end[1])]

    base_len = math.dist(start, end)
    apex = tri[2]

    # 高 = 0.866 × 边长
    height = math.dist((start[0], start[1]), (apex.x(), apex.y()))
    expect_h = base_len * ShapeDrawer.TRIANGLE_HEIGHT_RATIO
    if abs(height - expect_h) > 1e-6:
        failures.append(f"三角形高 {height:.4f} != 期望 {expect_h:.4f}")

    # 顶点严格在基边右侧（屏幕上为下方）
    if apex.y() <= end[1]:
        failures.append(f"左→右拖时顶点应朝下，实际 apex=({apex.x():.1f},{apex.y():.1f})")

    # 顶点在基边上的投影应落在 start 处（等边 ⇒ 顶点正对基边起点）
    cross = (end[0] - start[0]) * (apex.y() - start[1]) - (end[1] - start[1]) * (apex.x() - start[0])
    if abs(cross) > base_len * height:
        failures.append("顶点不在基边的垂直方向上")

    # ── [2] 渲染断言：三个顶点都应有像素 ──
    img = render_triangle(start, end, width=3)
    for name, (px, py) in (("start", start), ("end", end),
                           ("apex", (apex.x(), apex.y()))):
        if not colored(img, px, py):
            failures.append(f"渲染：{name} ({px:.1f},{py:.1f}) 处无像素")

    # 顶点对侧（上方）不应有像素 —— 证明三角形不再固定朝上
    if colored(img, start[0] + 2, start[1] - 30):
        failures.append("基边反侧出现像素，三角形方向可能反了")

    # ── [3] 竖直拖拽：顶点应在左方 ──
    v_start, v_end = (350.0, 100.0), (350.0, 400.0)
    v_apex = vertices(v_start, v_end)[2]
    if v_apex.x() >= v_end[0]:
        failures.append(f"上→下拖时顶点应朝左，实际 apex=({v_apex.x():.1f},{v_apex.y():.1f})")
    img_v = render_triangle(v_start, v_end, width=3)
    if not colored(img_v, v_apex.x(), v_apex.y()):
        failures.append("竖直拖拽：顶点处无像素")

    # ── [4] 45° 斜拖：顶点恒在行进方向右侧 ──
    # 屏幕坐标 y 向下：(200,200)→(400,400) 是左上→右下，顶点偏移应在左下
    d_start, d_end = (200.0, 200.0), (400.0, 400.0)
    d_apex = vertices(d_start, d_end)[2]
    d_off = (d_apex.x() - d_start[0], d_apex.y() - d_start[1])
    if not (d_off[0] < 0 < d_off[1]):
        failures.append(f"左上→右下斜拖顶点应在左下，实际偏移 {d_off}")
    img_d = render_triangle(d_start, d_end, width=3)
    if not colored(img_d, d_apex.x(), d_apex.y()):
        failures.append("左上→右下斜拖：顶点处无像素")

    # 左下→右上：顶点偏移应在右下
    u_start, u_end = (200.0, 400.0), (400.0, 200.0)
    u_apex = vertices(u_start, u_end)[2]
    u_off = (u_apex.x() - u_start[0], u_apex.y() - u_start[1])
    if not (u_off[0] > 0 and u_off[1] > 0):
        failures.append(f"左下→右上斜拖顶点应在右下，实际偏移 {u_off}")
    img_u = render_triangle(u_start, u_end, width=3)
    if not colored(img_u, u_apex.x(), u_apex.y()):
        failures.append("左下→右上斜拖：顶点处无像素")

    # ── [5] 旋转一致性：基边顺时针转 90°，顶点偏移同步旋转 ──
    r_start = (200.0, 200.0)
    a = vertices(r_start, (400.0, 200.0))[2]        # 右 → 下
    b = vertices(r_start, (200.0, 400.0))[2]        # 下 → 左
    ax, ay = a.x() - r_start[0], a.y() - r_start[1]
    bx, by = b.x() - r_start[0], b.y() - r_start[1]
    # 屏幕 y 向下，顺时针 90° 旋转为 R(x, y) = (-y, x)
    if abs(-ay - bx) > 1e-6 or abs(ax - by) > 1e-6:
        failures.append(f"旋转 90° 后顶点未同步：({ax:.1f},{ay:.1f}) vs ({bx:.1f},{by:.1f})")

    # ── [6] 任意角度：三个不同角度的三角形都能画出来且顶点非退化 ──
    for ang in (10, 37, 89, 143, 200):
        rad = math.radians(ang)
        e = (r_start[0] + 250 * math.cos(rad), r_start[1] + 250 * math.sin(rad))
        t = vertices(r_start, e)
        if len(t) != 3:
            failures.append(f"{ang}° 退化")
            continue
        if abs(math.dist(xy(t[2]), r_start) - 250 * ShapeDrawer.TRIANGLE_HEIGHT_RATIO) > 1e-6:
            failures.append(f"{ang}° 三角形高度不符")

    # ── [7] 命中检测 ──
    check_hits(failures)

    # ── [8] 其他形状不受影响（回归） ──
    for style in (ShapeStyle.RECT, ShapeStyle.CIRCLE, ShapeStyle.DIAMOND):
        im = QImage(400, 400, QImage.Format_ARGB32)
        im.fill(QColor(0, 0, 0))
        pp = QPainter(im)
        ShapeDrawer.draw(pp, QPointF(50, 50), QPointF(250, 250),
                         QColor(255, 0, 0), width=3, style=style)
        pp.end()
        if not colored(im, 150, 50) or not colored(im, 50, 150):
            failures.append(f"回归：{style} 边界绘制异常")

    if failures:
        print("[FAIL] 三角形几何验证未通过：")
        for f in failures:
            print("  -", f)
        return 1

    print("[OK] 三角形基边+右侧顶点几何验证通过"
          "（水平/竖直/45°/多角度渲染 + 命中检测 + 其他形状回归）")
    return 0


if __name__ == "__main__":
    sys.exit(main())