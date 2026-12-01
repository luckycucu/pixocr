"""菱形箭头前顶点应精确落在鼠标终点（end）的几何验证"""
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtGui import QGuiApplication, QImage, QColor, QPainter
from PySide6.QtCore import QPointF

from pixocr.core.editing.tools.arrow import ArrowDrawer


def render_diamond(start, end, width=2, head_size=20):
    img = QImage(400, 400, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    ArrowDrawer.draw(
        p, QPointF(*start), QPointF(*end), QColor(255, 0, 0),
        width=width,
        style=ArrowDrawer.Style.DIAMOND_ARROW,
        head_size=head_size,
    )
    p.end()
    return img


def pixel_colored(img, x, y):
    return img.pixelColor(int(round(x)), int(round(y))).red() > 100


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    app = QGuiApplication(sys.argv)
    failures = []

    # 水平方向：start=(50,200) end=(300,200)
    start, end, hs = (50, 200), (300, 200), 24
    img = render_diamond(start, end, head_size=hs)

    # 沿 y=200 扫描最右侧红色像素：菱形前顶点在 end，最后填充像素应紧贴 end
    row_y = end[1]
    rightmost = max(
        (x for x in range(400) if img.pixelColor(x, row_y).red() > 100),
        default=-1,
    )
    if not (end[0] - 3 <= rightmost <= end[0]):
        failures.append(f"水平：最右填充像素 x={rightmost}，预期≈{end[0]}（前顶点应在 end）")

    # 菱形中心（end 左移 half_length）应有像素
    if not pixel_colored(img, end[0] - hs * 0.5, end[1]):
        failures.append("菱形中心区域无绘制像素")

    # 菱形后顶点（center 再左移 half_length）
    if not pixel_colored(img, end[0] - hs, end[1]):
        failures.append("菱形后顶点区域无绘制像素")

    # end 前方 3px 不应有像素（旧实现尖端落后半个头长）
    if pixel_colored(img, end[0] + 3, end[1]):
        failures.append("end 前方出现多余像素，尖端超出鼠标位置")

    # 斜向：45 度方向同样验证（沿行/列扫描尖端附近）
    diag_start, diag_end = (60, 60), (260, 260)
    img2 = render_diamond(diag_start, diag_end, head_size=hs)
    dx, dy = 1 / math.sqrt(2), 1 / math.sqrt(2)
    # 尖端内侧一点必须有像素
    if not pixel_colored(img2, diag_end[0] - dx * 2, diag_end[1] - dy * 2):
        failures.append("斜向：菱形前顶点未落在 end 处")
    if pixel_colored(img2, diag_end[0] + dx * 3, diag_end[1] + dy * 3):
        failures.append("斜向：end 前方出现多余像素")

    # 反向（从右往左）
    rev_start, rev_end = (350, 100), (150, 100)
    img3 = render_diamond(rev_start, rev_end, head_size=hs)
    if not pixel_colored(img3, rev_end[0] + 2, rev_end[1]):
        failures.append("反向：菱形前顶点未落在 end 处")
    if pixel_colored(img3, rev_end[0] - 3, rev_end[1]):
        failures.append("反向：end 前方出现多余像素")

    # 包围盒应包含菱形真实顶点与线宽，且不过度外扩
    # 注意：calculate_bounding_rect 内部按 width 计算 head_size = max(14, width*4)
    s, e = QPointF(50, 200), QPointF(300, 200)
    w = 2
    auto_hs = max(14, w * 4)
    half_w, half_l = auto_hs * 0.35, auto_hs * 0.5
    min_x, min_y, max_x, max_y = ArrowDrawer.calculate_bounding_rect(
        s, e, width=w, style=ArrowDrawer.Style.DIAMOND_ARROW, padding=0.0
    )
    half_pen = w / 2
    expected_min_x = min(s.x(), e.x() - 2 * half_l) - half_pen   # 起点 vs 后顶点
    expected_max_x = e.x() + half_pen                            # 前顶点
    expected_min_y = min(s.y(), e.y() - half_w) - half_pen
    expected_max_y = max(s.y(), e.y() + half_w) + half_pen
    for got, exp, name in [
        (min_x, expected_min_x, "min_x"),
        (max_x, expected_max_x, "max_x"),
        (min_y, expected_min_y, "min_y"),
        (max_y, expected_max_y, "max_y"),
    ]:
        if abs(got - exp) > 1e-6:
            failures.append(f"包围盒 {name}={got} 预期={exp}")

    # 点击检测一致性：终点附近应命中，终点前方不应命中
    hit_end = ArrowDrawer.is_point_on_arrow(
        QPointF(e.x(), e.y()), s, e, width=2,
        style=ArrowDrawer.Style.DIAMOND_ARROW, tolerance=4
    )
    hit_beyond = ArrowDrawer.is_point_on_arrow(
        QPointF(e.x() + 8, e.y()), s, e, width=2,
        style=ArrowDrawer.Style.DIAMOND_ARROW, tolerance=4
    )
    if not hit_end:
        failures.append("点击检测：end 处未命中")
    if hit_beyond:
        failures.append("点击检测：end 前方误命中")

    # ---- 最小可见头：短距离时菱形应明显可见而非看似直线 ----
    # 头尺寸公式验证：max(min(head,0.6L), min(max(10,w*3), L))
    hs_cases = [
        (2, 100, 14),   # 长箭头不受影响
        (2, 12, 10),    # 短箭头抬升到最小可见头
        (2, 6, 6),      # 极短：受总长钳制
        (5, 30, 18),    # 粗笔常规收缩仍占优
        (5, 12, 12),    # 粗笔短箭头受总长钳制
    ]
    for w_, len_, exp in hs_cases:
        got = ArrowDrawer._diamond_head_size(w_, float(len_))
        if abs(got - exp) > 1e-6:
            failures.append(f"_diamond_head_size(w={w_},L={len_})={got} 预期={exp}")

    # 渲染验证：12px 短箭头，head=10（half_l=5, half_w=3.5）
    short_s, short_e = (200, 200), (212, 200)
    img4 = render_diamond(short_s, short_e, width=2)
    row_y4 = short_e[1]
    rightmost4 = max(
        (x for x in range(400) if img4.pixelColor(x, row_y4).red() > 100),
        default=-1,
    )
    if not (short_e[0] - 3 <= rightmost4 <= short_e[0]):
        failures.append(f"短箭头：最右填充像素 x={rightmost4}，预期≈{short_e[0]}")
    # 菱形中心 (end-5)，半宽 3.5：中心上下偏 2px 应有像素（菱形轮廓可见）
    if not (pixel_colored(img4, short_e[0] - 5, short_e[1] - 2)
            and pixel_colored(img4, short_e[0] - 5, short_e[1] + 2)):
        failures.append("短箭头：菱形宽度不足，仍近似直线")

    # 极短（6px）：整段为菱形，后顶点在起点处也应有像素
    tiny_s, tiny_e = (300, 300), (306, 300)
    img5 = render_diamond(tiny_s, tiny_e, width=2)
    if not (pixel_colored(img5, tiny_s[0], tiny_s[1])
            or pixel_colored(img5, tiny_s[0] + 1, tiny_s[1])):
        failures.append("极短箭头：起点附近无像素")
    if pixel_colored(img5, tiny_e[0] + 3, tiny_e[1]):
        failures.append("极短箭头：end 前方出现多余像素")

    # 短箭头外接矩形与新几何一致：head=10, half_w=3.5, half_l=5, half_pen=1
    s2, e2 = QPointF(150, 200), QPointF(162, 200)
    bx = ArrowDrawer.calculate_bounding_rect(
        s2, e2, width=2, style=ArrowDrawer.Style.DIAMOND_ARROW, padding=0.0
    )
    exp_bx = (149.0, 195.5, 163.0, 204.5)
    for got, exp, name in zip(bx, exp_bx, ("min_x", "min_y", "max_x", "max_y")):
        if abs(got - exp) > 1e-6:
            failures.append(f"短箭头包围盒 {name}={got} 预期={exp}")

    # 短箭头点击检测：end 内侧命中、前方不误报
    if not ArrowDrawer.is_point_on_arrow(
            QPointF(e2.x() - 1, e2.y()), s2, e2, width=2,
            style=ArrowDrawer.Style.DIAMOND_ARROW, tolerance=3):
        failures.append("短箭头点击检测：end 内侧未命中")
    if ArrowDrawer.is_point_on_arrow(
            QPointF(e2.x() + 6, e2.y()), s2, e2, width=2,
            style=ArrowDrawer.Style.DIAMOND_ARROW, tolerance=3):
        failures.append("短箭头点击检测：end 前方误命中")

    # ---- 鱼尾箭头：头部完全固定大小，任何长度都完整显示 ----
    # 渲染验证：w=18、L=40（start=(100,200) end=(140,200)）
    # 头=72 不收缩：base=end-72=(68,200)，翼展=max(0.55*72,27)=39.6
    fs, fe = QPointF(100, 200), QPointF(140, 200)
    img_ft = QImage(400, 400, QImage.Format_ARGB32)
    img_ft.fill(QColor(0, 0, 0))
    pf = QPainter(img_ft)
    ArrowDrawer.draw(pf, fs, fe, QColor(255, 0, 0), width=18,
                     style=ArrowDrawer.Style.FISH_TAIL_ARROW)
    pf.end()
    # 翼后段（x=110）：下翼带 [200,216.5]、上翼带 [176.9,200]
    if not (pixel_colored(img_ft, 110, 210) and pixel_colored(img_ft, 110, 190)):
        failures.append("鱼尾短箭头：固定头翼展缺失")
    # 尖端贴住 end，前方无多余像素
    rm_ft = max((x for x in range(400) if img_ft.pixelColor(x, 200).red() > 100), default=-1)
    if not (fe.x() - 3 <= rm_ft <= fe.x()):
        failures.append(f"鱼尾：最右填充像素 x={rm_ft}，预期≈{fe.x()}")

    # 极短片段（L=10）同样显示完整头（w=2，head=14）
    ts, te = QPointF(350, 300), QPointF(360, 300)
    img_tiny = QImage(400, 400, QImage.Format_ARGB32)
    img_tiny.fill(QColor(0, 0, 0))
    pt_ = QPainter(img_tiny)
    ArrowDrawer.draw(pt_, ts, te, QColor(255, 0, 0), width=2,
                     style=ArrowDrawer.Style.FISH_TAIL_ARROW)
    pt_.end()
    if not pixel_colored(img_tiny, 356, 298):
        failures.append("鱼尾极短片段（10px）：完整头部未显示")
    if pixel_colored(img_tiny, 364, 300):
        failures.append("鱼尾极短片段：end 前方出现多余像素")

    # 外接矩形与新几何一致：head=72, 翼展=39.6，base 可越回起点之前
    bx_ft = ArrowDrawer.calculate_bounding_rect(
        fs, fe, width=18, style=ArrowDrawer.Style.FISH_TAIL_ARROW, padding=0.0
    )
    exp_bx_ft = (68.0, 160.4, 140.0, 239.6)
    for got, exp, name in zip(bx_ft, exp_bx_ft, ("min_x", "min_y", "max_x", "max_y")):
        if abs(got - exp) > 1e-6:
            failures.append(f"鱼尾包围盒 {name}={got} 预期={exp}")

    # 点击检测：右翼边缘内侧命中、end 前方不误报
    if not ArrowDrawer.is_point_on_arrow(
            QPointF(120, 212.5), fs, fe, width=18,
            style=ArrowDrawer.Style.FISH_TAIL_ARROW, tolerance=3):
        failures.append("鱼尾点击检测：翼缘内侧未命中")
    if ArrowDrawer.is_point_on_arrow(
            QPointF(146, 200), fs, fe, width=18,
            style=ArrowDrawer.Style.FISH_TAIL_ARROW, tolerance=3):
        failures.append("鱼尾点击检测：end 前方误命中")

    # 标准箭头：w=18 L=40 → head=24（0.6L收缩），base=end-24=(116,200)
    bx_std = ArrowDrawer.calculate_bounding_rect(
        QPointF(100, 200), QPointF(140, 200), width=18,
        style=ArrowDrawer.Style.STANDARD_ARROW, padding=0.0
    )
    exp_bx_std = (100.0, 186.8, 140.0, 213.2)
    for got, exp, name in zip(bx_std, exp_bx_std, ("min_x", "min_y", "max_x", "max_y")):
        if abs(got - exp) > 1e-6:
            failures.append(f"标准箭头包围盒 {name}={got} 预期={exp}")

    # V 形箭头保持 0.6L 收缩：w=18 L=40 → head=24，base=end-24=(116,200)
    bx_v = ArrowDrawer.calculate_bounding_rect(
        QPointF(100, 200), QPointF(140, 200), width=18,
        style=ArrowDrawer.Style.V_ARROW, padding=0.0
    )
    exp_bx_v = (100.0, 173.0, 140.0, 227.0)
    for got, exp, name in zip(bx_v, exp_bx_v, ("min_x", "min_y", "max_x", "max_y")):
        if abs(got - exp) > 1e-6:
            failures.append(f"V形包围盒 {name}={got} 预期={exp}")

    if failures:
        print("FAIL")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("PASS")


if __name__ == "__main__":
    main()
