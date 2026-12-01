# test/test_model_dir_page.py
"""OcrModelPage「模型目录」文本框交互回归（样式同保存页默认路径）：
- 目录行 = 文本框 + 「浏览...」按钮，文本框回显当前目录
- 文本提交（回车/失焦）→ 弹窗确定 → 后台线程复制当前模型文件到新目录
  （跳过已有与 .cache 等元数据）→ 旧目录 ~/.oxocr/models 一次性补齐
  → 完成后统一切换环境变量 + 持久化 ocr/model_dir + 刷新
- 「浏览...」选完目录走同一确认流程
- 弹窗取消 / 同目录 → 不修改、不复制，文本框回显当前目录
- 复制失败 → 不切换、控件恢复、警告弹窗
- 重置 → 模型目录回默认并同步环境变量与文本框

须 windows 平台 + WA_DontShowOnScreen 渲染；确认弹窗/浏览对话框打桩，
复制目标为临时小目录，不触碰真实模型文件。
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

# 页面重置/修改会写配置，重定向到临时目录避免污染真实 ~/.pixocr/config.json
from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

import pixocr.ui.settings.ocr_model_page as page_mod
from pixocr.core.ocr import model_registry as mr
from pixocr.ui.settings.ocr_model_page import OcrModelPage


def _normcase(p) -> str:
    return os.path.normcase(os.path.normpath(str(p)))


def _make_model_dir(root: str, files: dict) -> str:
    """造一个小模型目录：files 为相对路径 → 内容。"""
    for rel, data in files.items():
        p = os.path.join(root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    return root


def _wait_until(cond, timeout_ms=8000) -> bool:
    """驱动事件循环直到条件满足（复制线程完成经队列信号回主线程）。"""
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    saved_env = os.environ.get("OXOCR_MODEL_DIR")
    saved_cache = os.environ.get("OXOCR_CACHE_DIR")
    orig_dialog = page_mod.QFileDialog.getExistingDirectory
    orig_confirm = page_mod.message_dialog.confirm
    orig_show_error = page_mod.message_dialog.show_error
    try:
        # 旧模型目录隔离：默认指向不存在的临时路径，绝不触碰真实
        # ~/.oxocr/models（切换目录会触发那里的迁移）
        os.environ["OXOCR_CACHE_DIR"] = os.path.join(
            tempfile.mkdtemp(prefix="pixocr_md_cache_"), "none")
        # ── 1. 构建页面：文本框 + 浏览按钮，回显当前目录 ──
        cur_dir = tempfile.mkdtemp(prefix="pixocr_md_cur_")
        os.environ["OXOCR_MODEL_DIR"] = cur_dir
        page = OcrModelPage(AppConfig())
        page.setAttribute(Qt.WA_DontShowOnScreen, True)
        assert page.edit_model_dir is not None and page.btn_browse_dir is not None, \
            "目录行控件缺失"
        assert page.btn_browse_dir.text() in ("浏览...", "Browse..."), \
            f"按钮文案异常：{page.btn_browse_dir.text()}"
        assert page.edit_model_dir.isEnabled(), "文本框初始应可用"
        assert _normcase(page.edit_model_dir.text()) == _normcase(cur_dir), \
            f"文本框应回显当前目录：{page.edit_model_dir.text()}"

        # ── 2. 文本提交 → 确定 → 复制并切换 ──
        old_dir = _make_model_dir(tempfile.mkdtemp(prefix="pixocr_md_old_"), {
            "rapid-ocr/det/det.onnx": b"det",
            "rapid-ocr/rec/rec.onnx": b"rec",
        })
        os.environ["OXOCR_MODEL_DIR"] = old_dir
        page._update_dir_edit()
        new_dir = os.path.join(tempfile.mkdtemp(prefix="pixocr_md_new_"), "models")
        os.makedirs(new_dir, exist_ok=True)
        # 新目录预置同名文件：验证复制「跳过已有」语义
        _make_model_dir(new_dir, {"rapid-ocr/det/det.onnx": b"newdir-kept"})

        page_mod.message_dialog.confirm = lambda *a, **k: True
        page.edit_model_dir.setText(new_dir)
        page._change_model_dir()   # 模拟编辑后回车/失焦提交
        assert _wait_until(lambda: page._copy_worker is None), \
            "复制线程未在超时内完成"
        assert _normcase(os.environ["OXOCR_MODEL_DIR"]) == _normcase(new_dir), \
            f"复制完成后应切换到新目录，实际 {os.environ.get('OXOCR_MODEL_DIR')}"
        assert page.config.get("ocr/model_dir") == new_dir, \
            "新目录应持久化到 ocr/model_dir"
        assert page.edit_model_dir.text() == new_dir, "文本框应回显新目录"
        assert page.edit_model_dir.isEnabled() and page.btn_browse_dir.isEnabled(), \
            "完成后控件应恢复可用"
        assert page._progress_dlg is None and page._pending_dir is None, \
            "进度弹窗与待切换目录应清理"
        # 复制语义：新目录已有文件保留，其余补齐，无 .part 残留
        assert open(os.path.join(new_dir, "rapid-ocr", "det", "det.onnx"),
                    "rb").read() == b"newdir-kept", "已有文件不应被覆盖"
        assert open(os.path.join(new_dir, "rapid-ocr", "rec", "rec.onnx"),
                    "rb").read() == b"rec", "缺失文件应复制"
        assert not [p for p in page_mod.Path(new_dir).rglob("*.part")], \
            "不应残留 .part 临时文件"

        # ── 2b. 切换目录时迁移旧目录模型（跳过 .cache 元数据）──
        legacy_root = tempfile.mkdtemp(prefix="pixocr_md_legacy_")
        _make_model_dir(os.path.join(legacy_root, "models"), {
            "pix2text-mfr-quantized/encoder_model.onnx": b"enc",
            ".cache/huggingface/download/encoder_model.onnx.metadata": b"{}",
        })
        os.environ["OXOCR_CACHE_DIR"] = legacy_root
        migrate_dir = os.path.join(tempfile.mkdtemp(prefix="pixocr_md_mig_"), "m")
        page._update_dir_edit()   # 当前目录已是 new_dir
        page.edit_model_dir.setText(migrate_dir)
        page._change_model_dir()
        assert _wait_until(lambda: page._copy_worker is None), \
            "迁移流程复制线程未在超时内完成"
        assert os.path.exists(os.path.join(
            migrate_dir, "pix2text-mfr-quantized", "encoder_model.onnx")), \
            "旧目录模型应迁移到新目录"
        assert not os.path.exists(os.path.join(migrate_dir, ".cache")), \
            "不应迁移 .cache 元数据目录"
        assert os.path.exists(os.path.join(migrate_dir, mr._MIGRATE_MARKER)), \
            "迁移完成应写一次性标记"
        # 隔离后续步骤：恢复为不存在的旧目录
        os.environ["OXOCR_CACHE_DIR"] = os.path.join(
            tempfile.mkdtemp(prefix="pixocr_md_cache_"), "none")

        # ── 3. 浏览确定 → 同一确认流程 ──
        another = os.path.join(tempfile.mkdtemp(prefix="pixocr_md_browse_"), "m")
        page_mod.QFileDialog.getExistingDirectory = \
            staticmethod(lambda *a, **k: another)
        try:
            page.btn_browse_dir.click()
            assert _wait_until(lambda: page._copy_worker is None), \
                "浏览流程复制线程未在超时内完成"
        finally:
            page_mod.QFileDialog.getExistingDirectory = orig_dialog
        assert _normcase(os.environ["OXOCR_MODEL_DIR"]) == _normcase(another), \
            "浏览选完应确认并切换到新目录"
        assert page.config.get("ocr/model_dir") == another, "浏览流程应持久化"

        # ── 4. 取消弹窗：不修改、不复制，文本框回显 ──
        env_before = os.environ["OXOCR_MODEL_DIR"]
        cfg_before = page.config.get("ocr/model_dir")
        page_mod.message_dialog.confirm = lambda *a, **k: False
        page.edit_model_dir.setText(old_dir)
        page._change_model_dir()
        assert os.environ["OXOCR_MODEL_DIR"] == env_before, "取消后目录不应变"
        assert page.config.get("ocr/model_dir") == cfg_before, "取消后配置不应变"
        assert page._copy_worker is None, "取消不应发起复制线程"
        assert page.edit_model_dir.text() == env_before, "取消后文本框应回显当前目录"

        # ── 5. 同目录提交：不弹确认、不复制 ──
        asked = {"n": 0}

        def _count_confirm(*a, **k):
            asked["n"] += 1
            return False
        page_mod.message_dialog.confirm = _count_confirm
        page.edit_model_dir.setText(os.environ["OXOCR_MODEL_DIR"])
        page._change_model_dir()
        assert asked["n"] == 0, "同目录不应弹出确认"

        # ── 6. 复制失败：不切换、控件恢复、警告弹窗、文本框回显 ──
        fail_dir = os.path.join(tempfile.mkdtemp(prefix="pixocr_md_fail_"), "m")
        orig_copy = page_mod.copy_model_files

        def _boom(*a, **k):
            raise OSError("disk full")
        page_mod.message_dialog.confirm = lambda *a, **k: True
        warned = {"n": 0}
        page_mod.message_dialog.show_error = (
            lambda *a, **k: warned.__setitem__("n", warned["n"] + 1))
        page_mod.copy_model_files = _boom
        try:
            page.edit_model_dir.setText(fail_dir)
            page._change_model_dir()
            assert _wait_until(lambda: page._copy_worker is None), \
                "失败后线程状态未清理"
        finally:
            page_mod.message_dialog.confirm = orig_confirm
            page_mod.message_dialog.show_error = orig_show_error
            page_mod.copy_model_files = orig_copy
        assert warned["n"] == 1, "复制失败应弹警告"
        assert os.environ["OXOCR_MODEL_DIR"] == env_before, "复制失败不应切换目录"
        assert page.edit_model_dir.text() == env_before, "失败后文本框应回显当前目录"
        assert page.edit_model_dir.isEnabled() and page.btn_browse_dir.isEnabled(), \
            "失败后控件应恢复可用"

        # ── 7. 重置：模型目录回默认并同步环境变量与文本框 ──
        page._on_reset()
        assert os.environ["OXOCR_MODEL_DIR"] == str(mr.default_model_dir()), \
            "重置后应回默认模型目录"
        assert page.config.get("ocr/model_dir") in (None, ""), \
            "重置后配置键应清除（回默认空值）"
        assert page.edit_model_dir.text() == str(mr.default_model_dir()), \
            "重置后文本框应回显默认目录"
    finally:
        page_mod.QFileDialog.getExistingDirectory = orig_dialog
        page_mod.message_dialog.confirm = orig_confirm
        page_mod.message_dialog.show_error = orig_show_error
        if saved_cache is not None:
            os.environ["OXOCR_CACHE_DIR"] = saved_cache
        elif "OXOCR_CACHE_DIR" in os.environ:
            del os.environ["OXOCR_CACHE_DIR"]
        if saved_env is not None:
            os.environ["OXOCR_MODEL_DIR"] = saved_env
        elif "OXOCR_MODEL_DIR" in os.environ:
            del os.environ["OXOCR_MODEL_DIR"]

    print("test_model_dir_page: 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
