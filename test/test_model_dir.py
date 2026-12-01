# test/test_model_dir.py
"""模型目录默认值与旧目录迁移回归：默认 <项目根>/models（打包后 <exe>/models）、
OXOCR_MODEL_DIR 尊重显式配置、启动不做迁移、设置页切换时旧目录
~/.oxocr/models 缺啥补啥复制 + 中断续传、复制跳过 .cache 等元数据。

纯逻辑测试（无 Qt 渲染）：sys.frozen 用猴子补丁模拟，旧目录用 OXOCR_CACHE_DIR
指向临时目录，绝不触碰真实用户目录与真实模型文件。
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pixocr.core.ocr import model_registry as mr


def _reset_ensure_state():
    """重置 ensure 的进程内状态（幂等标记只应影响本轮断言）。"""
    mr._ensured = False


class _EnvRestore:
    """环境变量/模块状态统一回收（脚本风格，不依赖 pytest fixture）。"""

    def __init__(self):
        self._saved_env = dict(os.environ)
        self._saved_ensured = mr._ensured

    def cleanup(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        mr._ensured = self._saved_ensured


def main() -> int:
    # ── 1. default_model_dir：源码运行 = 项目根/models ──
    expected_repo = Path(mr.__file__).resolve().parents[3] / "models"
    assert mr.default_model_dir() == expected_repo, \
        f"源码默认目录应为 {expected_repo}，实际 {mr.default_model_dir()}"

    # ── 2. default_model_dir：冻结(PyInstaller) = <exe>/models（存在与否均返回）──
    saved_frozen = getattr(sys, "frozen", False)
    saved_exe = sys.executable
    try:
        sys.frozen = True
        sys.executable = r"C:\fake\PixOCR\PixOCR.exe"
        assert mr.default_model_dir() == Path(r"C:\fake\PixOCR\models"), \
            "打包后默认目录应为 exe 同级 models"
    finally:
        sys.frozen = saved_frozen
        sys.executable = saved_exe

    env = _EnvRestore()
    try:
        # ── 3. ensure：OXOCR_MODEL_DIR 未设置时写入默认目录，oxocr 全链路跟随 ──
        _reset_ensure_state()
        os.environ.pop("OXOCR_MODEL_DIR", None)
        got = mr.ensure_default_model_dir()
        assert got == expected_repo, f"ensure 应返回 {expected_repo}，实际 {got}"
        assert os.environ.get("OXOCR_MODEL_DIR") == str(expected_repo), \
            "ensure 应把默认目录写回 OXOCR_MODEL_DIR"
        from oxocr.registry.registry import resolve_model_dir as oxocr_resolve
        assert oxocr_resolve() == expected_repo, \
            "oxocr 自身解析应跟随环境变量（下载/安装状态/删除全链路生效）"

        # ── 4. ensure：应用内配置（configured 参数）优先于外部环境变量 ──
        _reset_ensure_state()
        os.environ["OXOCR_MODEL_DIR"] = r"D:\custom\models"
        got = mr.ensure_default_model_dir(configured=r"E:\configured\models")
        assert got == Path(r"E:\configured\models"), \
            f"应用内配置应优先于环境变量，实际 {got}"
        assert os.environ["OXOCR_MODEL_DIR"] == r"E:\configured\models", \
            "应用内配置应写回环境变量"

        # ── 4b. ensure：无应用内配置时尊重外部 OXOCR_MODEL_DIR，不覆盖 ──
        _reset_ensure_state()
        os.environ["OXOCR_MODEL_DIR"] = r"D:\custom\models"
        got = mr.ensure_default_model_dir()
        assert got == Path(r"D:\custom\models"), \
            f"显式环境变量应原样返回，实际 {got}"
        assert os.environ["OXOCR_MODEL_DIR"] == r"D:\custom\models", \
            "显式环境变量不应被覆盖"

        # ── 4c. ensure：应用内配置目录不做旧目录迁移（由设置页复制流程接管）──
        _reset_ensure_state()
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            orig_migrate = mr.migrate_legacy_models
            mr.migrate_legacy_models = (
                lambda target: calls.append(target))
            try:
                mr.ensure_default_model_dir(configured=str(Path(tmp) / "cfg"))
            finally:
                mr.migrate_legacy_models = orig_migrate
            assert calls == [], "应用内配置不应触发旧目录迁移"

        # ── 4d. set_model_dir：切换立即生效，空值回退默认 ──
        saved_env_dir = os.environ.get("OXOCR_MODEL_DIR")
        got = mr.set_model_dir(r"E:\switched\models")
        assert got == Path(r"E:\switched\models")
        assert os.environ["OXOCR_MODEL_DIR"] == r"E:\switched\models", \
            "切换后环境变量应立即更新"
        got = mr.set_model_dir("")
        assert got == mr.default_model_dir() and \
            os.environ["OXOCR_MODEL_DIR"] == str(mr.default_model_dir()), \
            "空值应回退默认目录"
        if saved_env_dir is not None:
            os.environ["OXOCR_MODEL_DIR"] = saved_env_dir

        # ── 4e. copy_model_files：返回复制数、进度回报、跳过已有与元数据 ──
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src" / "models"
            (src / "fam").mkdir(parents=True)
            (src / "a.onnx").write_bytes(b"a")
            (src / "fam" / "b.onnx").write_bytes(b"b")
            # 元数据/缓存：不应进入新目录
            (src / ".cache" / "huggingface" / "download").mkdir(parents=True)
            (src / ".cache" / "huggingface" / "download" / "a.onnx.metadata").write_bytes(b"{}")
            (src / ".cache" / "huggingface" / "CACHEDIR.TAG").write_bytes(b"tag")
            (src / ".gitignore").write_bytes(b"*")
            (src / "half.onnx.part").write_bytes(b"half")
            dst = root / "dst" / "models"
            (dst / "a.onnx").parent.mkdir(parents=True)
            (dst / "a.onnx").write_bytes(b"a-kept")  # 已有 → 跳过
            marks = []
            n = mr.copy_model_files(src, dst,
                                    progress=lambda d, t: marks.append((d, t)))
            assert n == 1, f"应实际复制 1 个文件（已有跳过），实际 {n}"
            assert (dst / "a.onnx").read_bytes() == b"a-kept", "已有文件不覆盖"
            assert (dst / "fam" / "b.onnx").read_bytes() == b"b", "子结构保持"
            assert not (dst / ".cache").exists(), "不应复制 .cache 缓存目录"
            assert not (dst / ".gitignore").exists(), "不应复制隐藏元数据文件"
            assert not (dst / "half.onnx.part").exists(), "不应复制 .part 残留"
            assert marks, "进度应被回报"
            assert marks[-1] == (2, 2), f"进度应报满 {marks[-1]}"
            assert not list(dst.rglob("*.part")), "无 .part 残留"
            # 旧目录不存在 / 同目录 → 0
            assert mr.copy_model_files(root / "nope", dst) == 0
            assert mr.copy_model_files(dst, dst) == 0

        # ── 5. ensure：进程内幂等，且启动不迁移旧目录模型 ──
        _reset_ensure_state()
        os.environ.pop("OXOCR_MODEL_DIR", None)
        calls = []
        orig_migrate = mr.migrate_legacy_models
        mr.migrate_legacy_models = (
            lambda *a, **k: calls.append(a) or 0)
        try:
            mr.ensure_default_model_dir()
            mr.ensure_default_model_dir()
        finally:
            mr.migrate_legacy_models = orig_migrate
        assert calls == [], f"启动启用目录不应迁移旧模型，实际 {len(calls)} 次"

        # ── 6. 迁移：缺啥补啥、保持相对结构、已有文件跳过、写标记、无 .part 残留 ──
        _reset_ensure_state()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "legacy" / "models"
            target = root / "target" / "models"
            (legacy / "rapid-ocr" / "PP-OCRv6" / "det").mkdir(parents=True)
            (legacy / "rapid-ocr" / "PP-OCRv6" / "rec").mkdir(parents=True)
            (legacy / "rapid-ocr" / "PP-OCRv6" / "det" / "det.onnx").write_bytes(b"det")
            (legacy / "rapid-ocr" / "PP-OCRv6" / "rec" / "rec.onnx").write_bytes(b"rec-old")
            (legacy / "rapid-ocr" / "PP-OCRv6" / "cls").mkdir(parents=True)
            (legacy / "rapid-ocr" / "PP-OCRv6" / "cls" / "cls.onnx").write_bytes(b"cls")
            (legacy / "empty_dir").mkdir()  # 空目录不产生文件
            # 目标预置同名文件：一轮复制内同时验证「跳过已有」与「补齐缺失」
            (target / "rapid-ocr" / "PP-OCRv6" / "rec").mkdir(parents=True)
            (target / "rapid-ocr" / "PP-OCRv6" / "rec" / "rec.onnx").write_bytes(b"rec-new")
            os.environ["OXOCR_CACHE_DIR"] = str(root / "legacy")

            mr.migrate_legacy_models(target)
            assert (target / "rapid-ocr" / "PP-OCRv6" / "det" / "det.onnx").read_bytes() == b"det", \
                "子目录相对结构应保持"
            assert (target / "rapid-ocr" / "PP-OCRv6" / "rec" / "rec.onnx").read_bytes() == b"rec-new", \
                "目标已有文件应跳过不被旧文件覆盖"
            assert (target / "rapid-ocr" / "PP-OCRv6" / "cls" / "cls.onnx").read_bytes() == b"cls", \
                "缺失文件应补齐"
            assert (target / mr._MIGRATE_MARKER).exists(), "全部完成后应写迁移标记"
            assert not list(target.rglob("*.part")), "成功后不应残留 .part 临时文件"

            # ── 7. 迁移：标记落盘后旧目录新增/删除不再跟随（一次性语义）──
            (legacy / "rapid-ocr" / "PP-OCRv6" / "det" / "det.onnx").unlink()
            mr.migrate_legacy_models(target)
            assert (target / "rapid-ocr" / "PP-OCRv6" / "det" / "det.onnx").exists(), \
                "标记后旧目录删除不应导致目标文件被删"
            (legacy / "new-model.onnx").write_bytes(b"new")
            mr.migrate_legacy_models(target)
            assert not (target / "new-model.onnx").exists(), \
                "标记后旧目录新增文件不应再复制"

        # ── 8. 迁移中断续传：copy2 中途抛出 → 无标记，重跑补齐 ──
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "legacy" / "models"
            target = root / "target" / "models"
            for name in ("a.onnx", "b.onnx"):
                (legacy / name).parent.mkdir(parents=True, exist_ok=True)
                (legacy / name).write_bytes(name.encode())
            os.environ["OXOCR_CACHE_DIR"] = str(root / "legacy")

            orig_copy2 = shutil.copy2
            state = {"n": 0}

            def _flaky(src, dst, **kw):
                state["n"] += 1
                if state["n"] >= 2:  # 第一个文件成功后第二个抛出（模拟中断）
                    raise OSError("模拟复制中断")
                return orig_copy2(src, dst, **kw)

            shutil.copy2 = _flaky
            try:
                try:
                    mr.migrate_legacy_models(target)
                except OSError:
                    pass
            finally:
                shutil.copy2 = orig_copy2
            assert not (target / mr._MIGRATE_MARKER).exists(), \
                "中断后不应写标记"
            assert (target / "a.onnx").exists(), "已完成的文件保留"

            mr.migrate_legacy_models(target)  # 重跑续传
            assert (target / mr._MIGRATE_MARKER).exists(), "续传完成后应写标记"
            assert (target / "b.onnx").read_bytes() == b"b.onnx", "缺失文件应补齐"
            assert not list(target.rglob("*.part")), "续传后不应残留 .part"

        # ── 9. 迁移：旧目录不存在 / 与目标同目录 → 静默跳过 ──
        _reset_ensure_state()
        os.environ["OXOCR_CACHE_DIR"] = "Z:\\nonexistent-oxocr"
        mr.migrate_legacy_models(Path(tempfile.gettempdir()) / "pixocr-md-selfcheck")
        with tempfile.TemporaryDirectory() as tmp:
            same = Path(tmp) / "models"
            same.mkdir()
            mr.migrate_legacy_models(same)  # src==target 直接跳过
            assert not (same / mr._MIGRATE_MARKER).exists(), "同目录跳过不应写标记"
    finally:
        env.cleanup()

    print("test_model_dir: 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
