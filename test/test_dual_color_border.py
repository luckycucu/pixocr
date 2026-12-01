# test/test_dual_color_border.py
"""智能框选候选框双色相间边框回归测试：
- 默认黑白相间（主色 #ffffff / 副色 #000000 交替，段长约等于 4 倍线宽）
- 副色可配置并参与渲染
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"
os.environ["QT_SCALE_FACTOR_ROUNDING_POLICY"] = "PassThrough"

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtCore import QRect

from pixocr.utils.config import AppConfig
from pixocr.core.selection.selection_state import SelectionState
from pixocr.core.selection.selection_renderer import SelectionRenderer


def make_base(w: int, h: int) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(90, 90, 90))
    return img


def render_pending(cfg: AppConfig, base: QImage, dark: QImage) -> QImage:
    st = SelectionState(QRect(0, 0, base.width(), base.height()), 10, False)
    st.set_pending(QRect(10, 10, 50, 40))
    out = QImage(base.width(), base.height(), QImage.Format.Format_ARGB32)
    p = QPainter(out)
    SelectionRenderer(cfg).render(p, st, base, dark,
                                  base.width(), base.height(), 1.0)
    p.end()
    return out


def top_edge_runs(img: QImage, rect: QRect) -> list:
    """顶边描边行（y=rect.top()）避开角部后的颜色行程 [(颜色, 长度), ...]"""
    y = rect.top()
    runs = []
    for x in range(rect.left() + 2, rect.right() - 1):
        c = img.pixelColor(x, y).name(QColor.HexRgb).upper()
        if runs and runs[-1][0] == c:
            runs[-1][1] += 1
        else:
            runs.append([c, 1])
    return [(c, n) for c, n in runs]


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # 测试会写配置（副色 setter 持久化），重定向到临时文件避免污染真实配置
    import tempfile
    tmp_dir = tempfile.mkdtemp(prefix="pixocr_test_")
    AppConfig._dir = tmp_dir
    AppConfig._path = os.path.join(tmp_dir, "config.json")

    W, H = 120, 120
    base = make_base(W, H)
    dark = SelectionRenderer.bake_dark_image(base)
    pending = QRect(10, 10, 50, 40)

    # 1. 默认配置：黑白相间（两种颜色都出现且交替，无实色长段）
    img = render_pending(AppConfig(), base, dark)
    runs = top_edge_runs(img, pending)
    colors = {c for c, _ in runs}
    assert colors == {"#FFFFFF", "#000000"}, \
        f"默认边框颜色应为黑白相间，实际: {runs}"
    assert len(runs) >= 3, f"颜色未交替（行程数 {len(runs)}）: {runs}"
    max_len = max(n for _, n in runs)
    expect = SelectionRenderer.DASH_UNITS * AppConfig().smart_select_width
    assert max_len <= expect + 2, f"出现长度 {max_len} 的实色段: {runs}"
    print(f"[1] 默认黑白相间交替（{len(runs)} 段，段长≤{max_len}px）")

    # 2. 段长符合 dash 规格（4 倍线宽 = 8px），允许端点 ±2px 误差
    lens = {n for _, n in runs}
    assert all(abs(n - expect) <= 2 for n in lens), \
        f"段长 {lens} 偏离期望 {expect}px: {runs}"
    print(f"[2] 段长约等于 {expect}px（4 倍线宽）")

    # 3. 副色可配置：改为红色后边框出现红白交替
    cfg = AppConfig()
    cfg.smart_select_color2 = "#ff0000"
    assert cfg.get_str("capture/smart_select_color2") == "#ff0000"
    img2 = render_pending(cfg, base, dark)
    runs2 = top_edge_runs(img2, pending)
    colors2 = {c for c, _ in runs2}
    assert colors2 == {"#FFFFFF", "#FF0000"}, \
        f"副色 #ff0000 未参与渲染，实际: {runs2}"
    print(f"[3] 副色配置生效（{sorted(colors2)} 交替）")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
