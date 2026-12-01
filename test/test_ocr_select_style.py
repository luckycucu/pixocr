# test/test_ocr_select_style.py
"""OCR 模式选框样式回归测试：
1. OCR 模式选区边框使用独立键 ocr/select_color、ocr/select_width；
2. OCR 模式手动拖拽时不再绘制十字线；
3. 普通截图模式不受影响（仍用 capture/select_* + 十字线）；
4. 配置默认值：ocr/smart_select_enabled 关闭、颜色 #4096ff、宽度 2。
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

OCR_COLOR = "#ff00ff"     # 测试用 OCR 边框色（异于默认）
CAP_COLOR = "#00ff00"     # 测试用普通截图边框色


def make_base(w: int, h: int) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(90, 90, 90))
    return img


def render(cfg: AppConfig, ocr_mode: bool, state: SelectionState,
           base: QImage, dark: QImage) -> QImage:
    out = QImage(base.width(), base.height(), QImage.Format.Format_ARGB32)
    p = QPainter(out)
    SelectionRenderer(cfg, ocr_mode=ocr_mode).render(
        p, state, base, dark, base.width(), base.height(), 1.0)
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


def count_run(img: QImage, y: int, x_lo: int, x_hi: int, color: int) -> int:
    """统计 [x_lo, x_hi) 内连续匹配 color 的像素数（取最大连续段）。"""
    best = run = 0
    for x in range(x_lo, x_hi):
        if img.pixel(x, y) == color:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    # 测试会写配置（颜色/宽度 setter 持久化），重定向到临时文件避免污染真实配置
    import tempfile
    tmp_dir = tempfile.mkdtemp(prefix="pixocr_test_")
    AppConfig._dir = tmp_dir
    AppConfig._path = os.path.join(tmp_dir, "config.json")

    # ── 1. 默认值：ocr/smart_select_enabled 关闭、样式回退 capture 同款 ──
    dcfg = AppConfig()
    assert dcfg.ocr_smart_select_enabled is False, "OCR 智能选框默认应为关闭"
    assert dcfg.ocr_select_color.name().lower() == "#4096ff", "OCR 边框色默认 #4096ff"
    assert dcfg.ocr_select_width == 2, "OCR 边框宽默认 2"
    print("[1] 默认值正确（智能选框关闭 / #4096ff / 宽度 2）")

    W, H = 200, 160
    base = make_base(W, H)
    dark = SelectionRenderer.bake_dark_image(base)

    def new_state() -> SelectionState:
        st = SelectionState(QRect(0, 0, W, H), 10, False)
        st.start_select(QPoint(40, 30))
        st.update_select(QPoint(150, 120))
        st.current_pos = QPoint(170, 130)
        return st

    cfg = AppConfig()
    cfg.ocr_select_color = OCR_COLOR
    cfg.ocr_select_width = 2
    cfg.select_color = CAP_COLOR
    cfg.select_width = 2
    ocr = int(QColor(OCR_COLOR).rgb())

    # ── 2. OCR 模式：边框颜色来自 ocr/select_color ──
    img = render(cfg, True, new_state(), base, dark)
    st = new_state()
    assert img.pixel(st.rect.left(), st.rect.top() + 10) == ocr, \
        "OCR 模式边框颜色不是 ocr/select_color"
    print("[2] OCR 边框颜色 = ocr/select_color")

    # ── 3. OCR 模式：拖拽中不再绘制十字线（current_pos 不影响渲染） ──
    st_drag = new_state()
    st_drag.selecting = True
    st_drag.current_pos = QPoint(100, 80)
    img_drag = render(cfg, True, st_drag, base, dark)
    img_idle = render(cfg, True, new_state(), base, dark)
    assert images_equal(img_drag, img_idle), \
        "OCR 模式拖拽/空闲渲染不同 → 十字线仍被绘制"
    print("[3] OCR 模式无十字线")

    # ── 4. OCR 模式：边框宽度来自 ocr/select_width ──
    cfg.ocr_select_width = 4
    img4 = render(cfg, True, new_state(), base, dark)
    cfg.ocr_select_width = 1
    img1 = render(cfg, True, new_state(), base, dark)
    st = new_state()
    y = st.rect.top() + 10
    x0 = st.rect.left() - 8
    run4 = count_run(img4, y, x0, st.rect.left() + 8, ocr)
    run1 = count_run(img1, y, x0, st.rect.left() + 8, ocr)
    assert run4 == 4, f"宽度 4 实测 {run4}"
    assert run1 == 1, f"宽度 1 实测 {run1}"
    print(f"[4] OCR 边框宽度 = ocr/select_width（4→{run4}px, 1→{run1}px）")

    # ── 5. 普通截图模式：仍用 capture/select_* 且绘制十字线 ──
    # 十字线默认已关闭，此处显式开启以验证普通模式的绘制时机
    cfg.crosshair_enabled = True
    cap = int(QColor(CAP_COLOR).rgb())
    img_cap = render(cfg, False, st_drag, base, dark)
    st = new_state()
    assert img_cap.pixel(st.rect.left(), st.rect.top() + 10) == cap, \
        "普通模式边框颜色不是 capture/select_color"
    img_cap_idle = render(cfg, False, new_state(), base, dark)
    assert not images_equal(img_cap, img_cap_idle), \
        "普通模式拖拽/空闲渲染相同 → 十字线丢失"
    print("[5] 普通模式边框样式与十字线不受影响")

    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
