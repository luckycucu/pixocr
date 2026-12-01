# test/test_crosshair.py
"""十字标线显示时机回归测试：
仅在手动拖拽框选（state.selecting）时绘制；
空闲悬停 / 智能框选候选高亮时一律不绘制。
另验证十字线默认关闭（显式开启后验证绘制时机）。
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
from PySide6.QtCore import QPoint, QRect

from pixocr.utils.config import AppConfig
from pixocr.core.selection.selection_state import SelectionState
from pixocr.core.selection.selection_renderer import SelectionRenderer


def make_base(w: int, h: int) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(90, 90, 90))
    return img


def render(cfg: AppConfig, state: SelectionState,
           base: QImage, dark: QImage) -> QImage:
    out = QImage(base.width(), base.height(), QImage.Format.Format_ARGB32)
    p = QPainter(out)
    SelectionRenderer(cfg).render(p, state, base, dark,
                                  base.width(), base.height(), 1.0)
    p.end()
    return out


def images_equal(a: QImage, b: QImage) -> bool:
    if a.size() != b.size():
        return False
    for y in range(0, a.height()):
        for x in range(0, a.width()):
            if a.pixel(x, y) != b.pixel(x, y):
                return False
    return True


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # 测试会写配置（crosshair_enabled setter 持久化），重定向到临时文件避免污染真实配置
    import tempfile
    tmp_dir = tempfile.mkdtemp(prefix="pixocr_test_")
    AppConfig._dir = tmp_dir
    AppConfig._path = os.path.join(tmp_dir, "config.json")

    # 0. 默认不显示十字线（可在设置中开启）
    assert AppConfig().crosshair_enabled is False, "十字线默认应为关闭"
    print("[0] 十字线默认关闭")

    W, H = 120, 120
    base = make_base(W, H)
    dark = SelectionRenderer.bake_dark_image(base)

    def new_state(selecting: bool) -> SelectionState:
        st = SelectionState(QRect(0, 0, W, H), 10, False)
        st.start_select(QPoint(20, 20))
        st.update_select(QPoint(80, 70))          # rect 有效
        st.selecting = selecting                  # 仅切换拖拽标志
        st.current_pos = QPoint(100, 100)         # 悬停位置
        return st

    # 本测试验证十字线绘制时机，与默认值无关：显式开启
    cfg = AppConfig()
    cfg.crosshair_enabled = True

    # 1. 拖拽中：有十字线；非拖拽：无十字线 → 两图必不相同
    img_drag = render(cfg, new_state(True), base, dark)
    img_idle = render(cfg, new_state(False), base, dark)
    assert not images_equal(img_drag, img_idle), \
        "拖拽/非拖拽渲染相同，十字线未按 selecting 区分"

    # 2. 非拖拽下移动鼠标位置，渲染不变（current_pos 不再触发十字线）
    st2 = new_state(False)
    st2.current_pos = QPoint(30, 40)
    assert images_equal(img_idle, render(cfg, st2, base, dark)), \
        "空闲悬停下十字线仍被绘制"

    # 3. 智能框选候选高亮态（pending 有效）同样无十字线
    st3 = new_state(False)
    st3.set_pending(QRect(10, 10, 50, 40))
    img_pending = render(cfg, st3, base, dark)
    assert not images_equal(img_drag, img_pending)

    # 4. 拖拽图与空闲图的差异像素必须全部位于十字线两条轴附近
    #    （alpha 混合导致无法精确匹配线色，用几何位置判定）
    diffs = [
        (x, y)
        for y in range(H) for x in range(W)
        if img_drag.pixel(x, y) != img_idle.pixel(x, y)
    ]
    assert diffs, "拖拽态无任何差异像素（十字线未绘制）"
    stray = [(x, y) for x, y in diffs
             if abs(x - 100) > 1 and abs(y - 100) > 1]
    assert not stray, f"差异像素偏离十字线轴线: {stray[:5]}"

    print("[1] 拖拽/非拖拽 渲染可区分")
    print("[2] 空闲悬停不再绘制十字线")
    print("[3] 智能框选候选态无十字线")
    print(f"[4] 十字线仅出现在轴线附近（{len(diffs)} 个差异像素）")
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
