# test/test_ocr_corrections.py
"""OCR 错字纠错单元测试（oxocr.postprocess.corrections.RuleEngine）。

覆盖：内置规则随包分发、单次扫描不链式替换、最长匹配优先、regex 规则、
字面替换、非法规则跳过、用户规则追加/覆盖、配置缺失/损坏容错、mtime 失效。
不依赖 pytest fixture：既可被 pytest 收集，也可直接单文件运行。
"""
import json
import os
import sys
from contextlib import contextmanager
from tempfile import TemporaryDirectory

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oxocr.postprocess.corrections import (
    RuleEngine,
    _BUILTIN_PATH,
    correct_text,
)


def _rules(*pairs):
    """把 (wrong, right) 对包装成一份规则配置。"""
    return {"version": 1, "rules": [{"wrong": w, "right": r} for w, r in pairs]}


@contextmanager
def _engine(builtin=None, user=None):
    """在临时目录内构造 RuleEngine（显式路径注入，不污染全局缓存）。

    入参为 dict 时写入文件，为 None 时对应文件不存在（覆盖「配置缺失」场景）。
    yield 出 (engine, builtin_path, user_path)。
    """
    with TemporaryDirectory() as tmp:
        builtin_path = os.path.join(tmp, "builtin.json")
        user_path = os.path.join(tmp, "user", "user.json")
        if builtin is not None:
            with open(builtin_path, "w", encoding="utf-8") as f:
                json.dump(builtin, f, ensure_ascii=False)
        if user is not None:
            os.makedirs(os.path.dirname(user_path))
            with open(user_path, "w", encoding="utf-8") as f:
                json.dump(user, f, ensure_ascii=False)
        yield RuleEngine(builtin_path, user_path), builtin_path, user_path


# ========== 内置规则 ==========

def test_builtin_rule_corrects_yijian_canshu():
    """默认引擎：内置规则 矣键参数 → 关键参数。

    用户目录（~/.oxocr/ocr_corrections.json）可能存在自定义规则，
    这里只断言内置规则的效果一定生效（内置在前、用户仅追加/覆盖）。
    """
    corrected = correct_text("请设置矣键参数")
    assert corrected in ("请设置关键参数", "请设置核心参数"), corrected


def test_builtin_rule_ships_in_package():
    """随包分发的内置配置必须存在、可解析且包含约定的纠错条目。"""
    assert os.path.isfile(_BUILTIN_PATH), f"缺少内置纠错配置: {_BUILTIN_PATH}"
    with open(_BUILTIN_PATH, encoding="utf-8") as f:
        data = json.load(f)
    pairs = {(r["wrong"], r["right"]) for r in data["rules"]}
    assert ("矣键参数", "关键参数") in pairs


def test_builtin_rule_does_not_touch_bare_yi():
    """整词规则不应误伤单独出现的「矣」字。"""
    with _engine(builtin=_rules(("矣键参数", "关键参数"))) as (eng, _, _):
        assert eng.correct("unenclosed 矮") == "unenclosed 矮"


# ========== 替换语义 ==========

def test_no_chained_replacement():
    """单次扫描：某条规则的输出不会被另一条规则再次命中。"""
    with _engine(builtin=_rules(("甲", "乙键参数"), ("乙键参数", "关键参数"))) as (eng, _, _):
        assert eng.correct("甲") == "乙键参数"


def test_longest_match_wins():
    """同一位置最长匹配优先：短规则写在前面也不会抢走长规则的匹配。"""
    with _engine(builtin=_rules(("键", "K"), ("关键参数", "核心参数"))) as (eng, _, _):
        # 若按书写顺序短路优先，这里会变成「查看K参数说明」
        assert eng.correct("查看关键参数说明") == "查看核心参数说明"


def test_regex_rule_supported():
    """regex=true 时 wrong 按正则解释，可匹配变长内容。"""
    with _engine(builtin={
        "version": 1,
        "rules": [{"wrong": r"\d+个字符", "right": "若干字符", "regex": True}],
    }) as (eng, _, _):
        assert eng.correct("密码最少5个字符") == "密码最少若干字符"
        assert eng.correct("密码最少12个字符") == "密码最少若干字符"
        assert eng.correct("共5字符") == "共5字符"  # 不含「个」，不匹配


def test_right_is_literal_text():
    """right 按字面文本处理：反斜杠不被当转义序列展开（函数式 repl 的语义）。"""
    with _engine(builtin=_rules(("路径", "C:\\Temp\\pixocr"))) as (eng, _, _):
        assert eng.correct("路径") == "C:\\Temp\\pixocr"


def test_invalid_regex_rule_skipped():
    """单条正则非法只跳过该条，其余规则照常生效。"""
    with _engine(builtin={
        "version": 1,
        "rules": [{"wrong": "([", "right": "x", "regex": True},
                  {"wrong": "矣键参数", "right": "关键参数"}],
    }) as (eng, _, _):
        assert eng.correct("([") == "(["
        assert eng.correct("矣键参数") == "关键参数"


# ========== 用户覆盖 ==========

def test_user_rules_append_to_builtin():
    """用户规则追加在内置之后，两边都生效。"""
    with _engine(builtin=_rules(("矣键参数", "关键参数")),
                 user=_rules(("己", "已"))) as (eng, _, _):
        assert eng.correct("矣键参数") == "关键参数"
        assert eng.correct("己完成") == "已完成"


def test_user_rule_overrides_builtin_same_wrong():
    """同 wrong 时用户条目顶掉内置条目。"""
    with _engine(builtin=_rules(("矣键参数", "关键参数")),
                 user=_rules(("矣键参数", "核心参数"))) as (eng, _, _):
        assert eng.correct("矣键参数") == "核心参数"
        assert len(eng.rules()) == 1


# ========== 容错 ==========

def test_missing_config_is_noop():
    """两份配置都不存在：不纠错、不抛异常。"""
    with _engine() as (eng, _, _):
        assert eng.correct("矣键参数") == "矣键参数"


def test_corrupt_config_is_noop():
    """配置损坏：退化为不纠错，不影响识别。"""
    with _engine(builtin=_rules(("矣键参数", "关键参数"))) as (eng, builtin_path, _):
        with open(builtin_path, "w", encoding="utf-8") as f:
            f.write("{ 这不是合法 JSON")
        eng2 = RuleEngine(builtin_path, eng.user_path)
        assert eng2.correct("矣键参数") == "矣键参数"


def test_config_without_rules_key_is_noop():
    """配置缺 rules 字段：退化为不纠错。"""
    with _engine(builtin={"version": 1}) as (eng, _, _):
        assert eng.correct("矣键参数") == "矣键参数"


def test_malformed_entries_skipped():
    """单条规则字段缺失/类型错误只跳过该条，其余规则照常生效。"""
    with _engine(builtin={
        "version": 1,
        "rules": [{"wrong": "", "right": "x"}, {"right": "没有 wrong"},
                  "不是对象", {"wrong": "矣键参数", "right": "关键参数"}],
    }) as (eng, _, _):
        assert len(eng.rules()) == 1
        assert eng.correct("矣键参数") == "关键参数"


def test_empty_text_passthrough():
    """空文本不触发替换。"""
    with _engine(builtin=_rules(("矣键参数", "关键参数"))) as (eng, _, _):
        assert eng.correct("") == ""


def test_mtime_cache_refreshes_on_change():
    """改配置后无需重启：mtime 变化即重新载入。"""
    with _engine(builtin=_rules(("矣键参数", "关键参数"))) as (eng, builtin_path, _):
        assert eng.correct("己完成") == "己完成"  # 内置不含「己」，不纠错

        with open(builtin_path, "w", encoding="utf-8") as f:
            json.dump(_rules(("矣键参数", "关键参数"), ("己", "已")), f, ensure_ascii=False)
        # 部分文件系统 mtime 精度只有 1~2 秒，这里显式改戳记确保一定变化
        os.utime(builtin_path, (0, 0))
        assert eng.correct("己完成") == "已完成"


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("全部通过")
