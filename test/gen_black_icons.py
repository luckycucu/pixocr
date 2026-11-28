# test/gen_black_icons.py
"""生成浅色主题黑色图标（resources/black，颜色 #3C3C43）。

- SVG：复制 resources/white 同名文件，将 #F5F5F5 / #E8E8E8 / #B6BCC4 替换为 #3C3C43。
- 语义彩色图标（undo/redo 灰蓝、done 蓝、hover 红、check.svg 白勾、
  yellow/gray/blue 工具图标）不转换。
"""
import os

BLACK = "#3C3C43"
WHITE_COLORS = ("#F5F5F5", "#E8E8E8", "#B6BCC4")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WHITE_DIR = os.path.join(ROOT, "pixocr", "resources", "icon", "white")
BLACK_DIR = os.path.join(ROOT, "pixocr", "resources", "icon", "black")

SVG_NAMES = [
    # 编辑栏常规态图标
    "tool_shape.svg",
    "tool_arrow.svg",
    "tool_pen.svg",
    "tool_text.svg",
    "tool_marker.svg",
    "tool_mosaic.svg",
    "tool_eraser.svg",
    "action_eyedropper.svg",
    "action_save.svg",
    "action_copy.svg",
    "action_pin.svg",
    "action_check.svg",
    "action_exit.svg",
    # 工具设置栏加粗/斜体
    "tool_bold.svg",
    "tool_italic.svg",
    # 橡皮擦「清空」按钮（hover 红色保持不变）
    "tool_trash.svg",
    # 工具下拉列表中性图标
    "tool_shape_rect.svg",
    "tool_shape_circle.svg",
    "tool_shape_triangle.svg",
    "tool_shape_diamond.svg",
    "tool_pen_pencil.svg",
    "tool_arrow_standard_arrow.svg",
    "tool_arrow_solid_line.svg",
    "tool_arrow_tapered_arrow.svg",
    "tool_arrow_fish_tail_arrow.svg",
    "tool_arrow_v_arrow.svg",
    "tool_arrow_diamond_arrow.svg",
    # 二级设置面板文字→图标替换（填充/圆角/大小/全屏 + 标记 7 枚）
    "tool_fill.svg",
    "tool_corner.svg",
    "tool_mosaic_size.svg",
    "action_fullscreen.svg",
    "marker_radius.svg",
    "marker_fill.svg",
    "marker_border.svg",
    "marker_number.svg",
    "marker_start.svg",
    "marker_stroke.svg",
    "marker_padding.svg",
    # 设置导航 / 关闭按钮
    "nav_system.svg",
    "nav_hotkey.svg",
    "nav_save.svg",
    "nav_capture.svg",
    "nav_pin.svg",
    "nav_ocr_model.svg",
    "setting_action_close.svg",
    # 下拉/步进箭头（矢量三角，原为 PNG）
    "arrow_up.svg",
    "arrow_down.svg",
]


def gen_svgs():
    for name in SVG_NAMES:
        src = os.path.join(WHITE_DIR, name)
        dst = os.path.join(BLACK_DIR, name)
        with open(src, "r", encoding="utf-8") as f:
            content = f.read()
        for c in WHITE_COLORS:
            content = content.replace(c, BLACK)
        with open(dst, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"[svg] {name}")


def main():
    os.makedirs(BLACK_DIR, exist_ok=True)
    gen_svgs()
    print(f"完成：{len(SVG_NAMES)} 个 SVG → {BLACK_DIR}")


if __name__ == "__main__":
    main()
