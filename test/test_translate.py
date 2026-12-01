# test/test_translate.py
"""翻译功能测试：
1. core/translate.py 端点推导 / 提示词构造 / think 标签过滤 / 异常路径
2. AppConfig 翻译配置属性读写与归一化（含启用 / 打开即翻译 / 目标语言默认英语）
3. TranslatePage / TranslateProviderDialog UI 冒烟（重定向临时配置目录）
4. TranslationPanel 组合、启用过滤、打开即翻译开关与真实翻译请求

运行：python test/test_translate.py
"""
import sys
import os
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog

# 页面构建/重置会写配置，重定向到临时目录避免污染真实 ~/.pixocr/config.json
from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_translate_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")

from pixocr.core.translate import (
    TranslateError, _endpoint, build_messages, build_payload, _strip_think,
    target_lang_options, translate_text,
)
from pixocr.ui.settings.translate_page import TranslatePage, TranslateProviderDialog
import pixocr.ui.settings.translate_page as translate_page_mod
from pixocr.ui.ocr.translation_panel import TranslationPanel

TEST_PROVIDER = {
    "api_url": "http://127.0.0.1:8001/v1",
    "api_key": "llama",
    "model": "qwen3.5-4b",
}

# 内置默认服务（对齐 config._defaults，避免硬编码端口漂移导致误报）
DEFAULT_PROVIDER = AppConfig()._defaults["translate/providers"][0]


def server_reachable() -> bool:
    import requests
    try:
        requests.post(f"{TEST_PROVIDER['api_url']}/chat/completions",
                      json={"model": TEST_PROVIDER["model"], "messages": [],
                            "max_tokens": 1}, timeout=3)
        return True
    except requests.exceptions.RequestException:
        return False


def check(cond, msg):
    assert cond, msg
    print("  ok -", msg)


def test_core_unit():
    print("[1] core/translate 单元测试")
    check(_endpoint("http://127.0.0.1:8001/v1")
          == "http://127.0.0.1:8001/v1/chat/completions", "端点拼接 /v1")
    check(_endpoint("http://127.0.0.1:8001/v1/")
          == "http://127.0.0.1:8001/v1/chat/completions", "端点容忍尾部斜杠")
    check(_endpoint("http://127.0.0.1:8001")
          == "http://127.0.0.1:8001/chat/completions", "端点容忍无 /v1")
    check(_endpoint("http://h/a/chat/completions")
          == "http://h/a/chat/completions", "端点不重复拼接")

    msgs = build_messages("hi", "auto", "zh_CN")
    check(msgs[0]["role"] == "system" and "自动识别" in msgs[0]["content"],
          "auto 源语言提示词")
    msgs = build_messages("hi", "en_US", "zh_CN")
    check("从英语翻译成简体中文" in msgs[0]["content"], "指定源语言提示词")
    check(msgs[1] == {"role": "user", "content": "hi"}, "原文作为 user 消息")

    # 注册表语言代码目标：提示词取注册表中文名；未知代码原样透传
    msgs = build_messages("hi", "auto", "ja")
    check("翻译成日文" in msgs[0]["content"], "注册表代码目标语言提示词")
    msgs = build_messages("hi", "auto", "xyz")
    check("翻译成xyz" in msgs[0]["content"], "未知目标语言代码透传")

    # 目标语言清单：来自模型注册表（排除 LaTeX），排序与模型筛选一致
    opts = target_lang_options("zh_CN")
    codes = [data for _label, data in opts]
    check("latex" not in codes and "zh" in codes and "en" in codes,
          "目标语言清单排除 LaTeX 且含中英")
    check(codes[0] == "zh", "目标语言清单简体中文置顶（同模型筛选排序）")
    opts_en = target_lang_options("en_US")
    en_label = next((lbl for lbl, data in opts_en if data == "en"), "")
    check(en_label == "English", "英文界面显示注册表英文名")

    check(_strip_think("<think>推理</think>答案") == "答案", "think 标签过滤")

    # 思考开关：开启（默认）附带启用思考字段；关闭时附带禁用思考字段
    payload = build_payload("m", "hi")
    check(payload.get("thinking") == {"type": "enabled"}
          and payload.get("reasoning_effort") == "high"
          and payload.get("chat_template_kwargs") == {"enable_thinking": True},
          "思考开启（默认）请求体附带启用思考字段")
    payload = build_payload("m", "hi", thinking=False)
    check(payload.get("thinking") == {"type": "disabled"}
          and payload.get("chat_template_kwargs") == {"enable_thinking": False}
          and "reasoning_effort" not in payload,
          "关闭思考时附带禁用思考字段")

    try:
        translate_text("hi", "http://127.0.0.1:1/v1", "", "m", timeout=2)
        raise AssertionError("不可达地址应抛 TranslateError")
    except TranslateError as e:
        check("翻译服务" in str(e) or "无法连接" in str(e), f"连接失败报错：{e}")

    try:
        translate_text("  ", TEST_PROVIDER["api_url"],
                       TEST_PROVIDER["api_key"], TEST_PROVIDER["model"])
        raise AssertionError("空文本应抛 TranslateError")
    except TranslateError:
        check("空文本报错", "空文本报错")


def test_config():
    print("[2] AppConfig 翻译配置")
    cfg = AppConfig()
    providers = cfg.translate_providers
    check(len(providers) == 1, "默认内置 1 套测试服务")
    check(providers[0]["api_url"] == DEFAULT_PROVIDER["api_url"]
          and providers[0]["model"] == DEFAULT_PROVIDER["model"]
          and providers[0]["api_key"] == DEFAULT_PROVIDER["api_key"],
          "默认服务与内置默认配置一致")
    check(providers[0]["type"] == "openai"
          and providers[0]["thinking"] is True
          and providers[0]["timeout"] == 120,
          "默认服务 type=openai / thinking=True / timeout=120")
    check(providers[0]["enabled"] is True, "默认服务为启用状态")
    check(cfg.translate_source_lang == "auto", "源语言默认 auto")
    check(cfg.translate_target_lang == "en", "目标语言默认英语 en（注册表代码）")
    check(cfg.translate_auto_translate is False, "打开即翻译默认关闭")
    cfg.translate_auto_translate = True
    check(cfg.translate_auto_translate is True, "打开即翻译写入生效")
    cfg.translate_auto_translate = False  # 还原，避免影响后续 UI 测试

    cfg.translate_providers = [
        {"name": "A", "api_url": "http://a/v1", "api_key": "k", "model": "m1"},
        {"name": "B", "api_url": "http://b/v1", "api_key": "", "model": "m2",
         "type": "openai", "thinking": False, "timeout": 30, "enabled": False},
    ]
    check([p["name"] for p in cfg.translate_providers] == ["A", "B"],
          "多套服务读写生效")
    norm = cfg.translate_providers
    check(norm[0]["thinking"] is True and norm[0]["timeout"] == 120,
          "缺失 thinking/timeout 时回退默认值")
    check(norm[0]["enabled"] is True, "缺失 enabled 时回退启用")
    check(norm[1]["thinking"] is False and norm[1]["timeout"] == 30,
          "thinking/timeout 读写生效")
    check(norm[1]["enabled"] is False, "enabled=False 读写生效")
    cfg.translate_providers = [{"thinking": "x", "timeout": "abc"}]
    norm = cfg.translate_providers
    check(norm[0]["thinking"] is True and norm[0]["timeout"] == 120,
          "非法 thinking/timeout 回退默认值")
    cfg.translate_providers = [{"timeout": 9999}]
    check(cfg.translate_providers[0]["timeout"] == 600, "超时上限 600 秒")
    cfg.translate_source_lang = "bad"
    check(cfg.translate_source_lang == "auto", "非法源语言回退 auto")
    cfg.translate_target_lang = "bad"
    check(cfg.translate_target_lang == "en", "非法目标语言回退 en")
    cfg.translate_target_lang = "zh_CN"
    check(cfg.translate_target_lang == "zh", "旧配置值 zh_CN 映射为 zh")
    cfg.translate_target_lang = "en_US"
    check(cfg.translate_target_lang == "en", "旧配置值 en_US 映射为 en")
    cfg.translate_providers = [{"bad": 1}, "x", {"name": "C"}]
    check(len(cfg.translate_providers) == 2
          and cfg.translate_providers[0]["name"] == "OpenAI"
          and cfg.translate_providers[1]["name"] == "C",
          "非法条目归一化（缺失名称回退 OpenAI，非 dict 剔除）")


def _row_names(page) -> list:
    """按顺序取服务列表各行的名称标签文本。"""
    from PySide6.QtWidgets import QLabel
    out = []
    for i in range(page.list_lay.count()):
        w = page.list_lay.itemAt(i).widget()
        if w is None:
            continue
        lbl = w.findChild(QLabel, "providerName")
        if lbl is not None:
            out.append(lbl.text())
    return out


def _row_checks(page) -> list:
    """按顺序取服务列表各行的「启用」勾选框。"""
    out = []
    for i in range(page.list_lay.count()):
        w = page.list_lay.itemAt(i).widget()
        if w is None:
            continue
        cb = w.findChild(QCheckBox)
        if cb is not None:
            out.append(cb)
    return out


def test_settings_page(app):
    print("[3] TranslatePage / 弹窗 UI 冒烟")
    cfg = AppConfig()
    cfg.translate_providers = [
        {"name": "A", "api_url": "http://a/v1", "api_key": "k", "model": "m1"},
        {"name": "B", "api_url": "http://b/v1", "api_key": "k", "model": "m2",
         "thinking": False, "timeout": 30},
    ]
    page = TranslatePage(cfg)
    check(_row_names(page) == ["A", "B"], "服务列表按配置渲染")

    # 顶部开关与目标语言
    check(page.check_auto.isChecked() is False, "打开即翻译默认不勾选")
    check(page.combo_target.currentData() == "en", "设置页目标语言默认英语")
    page.check_auto.setChecked(True)
    check(cfg.translate_auto_translate is True, "勾选「打开即翻译」写回配置")
    page.combo_target.setCurrentIndex(page.combo_target.findData("zh"))
    check(cfg.translate_target_lang == "zh", "切换目标语言写回配置")

    # 行内「启用」勾选
    checks = _row_checks(page)
    check(len(checks) == 2 and all(c.isChecked() for c in checks),
          "服务行默认全部启用")
    checks[0].setChecked(False)
    check(cfg.translate_providers[0]["enabled"] is False
          and cfg.translate_providers[1]["enabled"] is True,
          "取消勾选仅停用对应服务")
    page._load()
    checks = _row_checks(page)
    check(not checks[0].isChecked() and checks[1].isChecked(),
          "列表重建后启用状态与配置一致")

    fired = []
    page.changed.connect(lambda: fired.append(1))

    # 编辑弹窗：预填 + 校验 + get_provider
    dlg = TranslateProviderDialog(page, provider=cfg.translate_providers[1])
    check(dlg.windowModality() == Qt.WindowModal, "编辑弹窗为窗口级模态")
    check(dlg.windowTitle() == dlg.tr("编辑翻译服务"), "编辑模式标题")
    check(dlg.edit_url.text() == "http://b/v1" and dlg.edit_model.text() == "m2",
          "编辑模式字段预填")
    check(dlg.combo_type.currentData() == "openai", "编辑模式服务类型预填")
    check(dlg.check_thinking.isChecked() and dlg.spin_timeout.value() == 30,
          "编辑模式思考 / 超时预填")
    dlg.edit_url.setText("notaurl")
    dlg._on_accept()
    check(dlg.result() != QDialog.Accepted, "非法 API 地址不通过校验")
    dlg.edit_url.setText("http://new/v1")
    dlg.edit_model.setText("")
    dlg._on_accept()
    check(dlg.result() != QDialog.Accepted, "空模型名称不通过校验")
    dlg.edit_model.setText("m9")
    dlg._on_accept()
    check(dlg.result() == QDialog.Accepted, "合法输入通过校验")
    got = dlg.get_provider()
    check(got == {"type": "openai", "name": "B", "api_url": "http://new/v1",
                  "api_key": "k", "model": "m9",
                  "thinking": False, "timeout": 30},
          "get_provider 返回填写内容（含 type/thinking/timeout）")

    # 新增弹窗：服务类型首项、默认 OpenAI / 思考开启 / 超时 120
    dlg = TranslateProviderDialog(page)
    check(dlg.combo_type.currentIndex() == 0
          and dlg.combo_type.currentData() == "openai", "新增弹窗服务类型默认 OpenAI")
    check(not dlg.check_thinking.isChecked()
          and dlg.spin_timeout.value() == 120, "新增弹窗默认思考开启 / 超时 120")
    dlg.check_thinking.setChecked(True)
    check(dlg.get_provider()["thinking"] is False, "勾选关闭思考 → thinking=False")

    # 行内编辑（绕过 exec 弹窗：走与 _on_edit 相同的数据流）
    providers = cfg.translate_providers
    providers[1] = got
    cfg.translate_providers = providers
    page._load()
    check(_row_names(page) == ["A", "B"] and cfg.translate_providers[1]["model"] == "m9",
          "编辑写回配置并刷新列表")

    # 模拟「添加」：直接走页面的数据流（exec 弹窗交互无法自动化）
    providers = cfg.translate_providers
    providers.append({"name": "C", "api_url": "http://c/v1",
                      "api_key": "", "model": "m3"})
    cfg.translate_providers = providers
    page._load()
    check(_row_names(page) == ["A", "B", "C"], "添加后列表刷新")

    # 模拟「删除」第一行
    providers = cfg.translate_providers
    del providers[0]
    cfg.translate_providers = providers
    page._load()
    check(_row_names(page) == ["B", "C"], "删除后列表刷新")

    # 空列表占位提示
    cfg.translate_providers = []
    page._load()
    check(_row_names(page) == [], "空列表无服务行")

    # 恢复默认值
    page._on_reset()
    check(len(cfg.translate_providers) == 1, "重置后回退默认服务列表")
    check(cfg.translate_providers[0]["api_url"] == DEFAULT_PROVIDER["api_url"],
          "重置后回退内置默认服务")
    check(page.check_auto.isChecked() is False
          and cfg.translate_auto_translate is False,
          "重置后打开即翻译关闭")
    check(page.combo_target.currentData() == "en"
          and cfg.translate_target_lang == "en",
          "重置后目标语言回退英语")


def test_translation_panel(app, live: bool):
    print("[4] TranslationPanel 冒烟" + ("（含真实请求）" if live else "（服务不可达，跳过真实请求）"))
    import time
    cfg = AppConfig()
    panel = TranslationPanel(config=cfg)
    check(len(panel._cards) == 1
          and panel._cards[0]["card"].name_label.text() == "OpenAI",
          "默认服务生成 1 张卡片，标题为服务名")
    check(panel.combo_target.currentData() == "en", "面板目标语言默认英语")

    # 空文本：force=True（按钮路径）给出友好提示且不发起请求
    panel.set_source_text("")
    panel.translate_now(force=True)
    check(panel._cards[0]["card"].edit.placeholderText() != ""
          and not panel._jobs, "空文本有友好提示且不发起请求")

    # 「启用」过滤：停用的服务不生成卡片，全部停用仅显示提示
    live_provider = {"api_url": TEST_PROVIDER["api_url"],
                     "api_key": TEST_PROVIDER["api_key"],
                     "model": TEST_PROVIDER["model"]}
    cfg.translate_providers = [
        {"name": "On", **live_provider},
        {"name": "Off", **live_provider, "enabled": False},
    ]
    panel.set_source_text("Hello world, this is a translation test.")
    check(len(panel._cards) == 1
          and panel._cards[0]["card"].name_label.text() == "On",
          "停用的服务不生成卡片")
    cfg.translate_providers = [{"name": "Off", "enabled": False}]
    panel.set_source_text("Hello world")
    check(len(panel._cards) == 0, "全部停用时无服务卡片")

    # 「打开即翻译」开关：默认关闭，自动路径（force=False）不发起请求
    cfg.translate_providers = [{"name": "OpenAI", **live_provider}]
    panel.set_source_text("Hello world, this is a translation test.")
    check(cfg.translate_auto_translate is False, "打开即翻译默认关闭")
    panel.translate_now()
    check(not panel._jobs, "未勾选「打开即翻译」时自动路径不请求")

    cfg.translate_auto_translate = True
    panel.translate_now()
    check(len(panel._jobs) == 1, "勾选后自动路径发起请求")
    if not live:
        # 本地服务未启动：请求会快速失败，等待收尾即可
        t0 = time.time()
        while panel._jobs and time.time() - t0 < 30:
            app.processEvents()
            time.sleep(0.05)
        check(not panel._jobs, "失败后恢复空闲")
        return

    # 两个服务（同一本地接口）并行请求，各自出结果
    cfg.translate_providers = [
        {"name": "OpenAI", **live_provider},
        {"name": "Local2", **live_provider},
    ]
    panel.set_source_text("Hello world, this is a translation test.")
    check(len(panel._cards) == 2, "重建后 2 张服务卡片")
    check(panel.trans_btn.isEnabled(), "翻译按钮初始可用")
    panel.translate_now()
    check(len(panel._jobs) == 2, "两个服务并行发起请求")
    t0 = time.time()
    while panel._jobs and time.time() - t0 < 300:  # 本地模型可能很慢，耐心等
        app.processEvents()
        time.sleep(0.05)
    check(not panel._jobs and panel.trans_btn.isEnabled(), "全部请求完成")
    for c in panel._cards:
        text = c["card"].edit.toPlainText()
        check(bool(text.strip()) and "翻译失败" not in text,
              f"{c['card'].name_label.text()} 译文：{text[:40]}")


def main() -> int:
    # Windows GBK 控制台无法编码 ✔ 等字符，统一按 UTF-8 输出
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    app = QApplication.instance() or QApplication(sys.argv)
    # 弹窗校验/确认在无人值守下会阻塞：固定返回「确定/是」
    translate_page_mod.message_dialog.confirm = lambda *args, **kwargs: True
    test_core_unit()
    test_config()
    test_settings_page(app)
    live = server_reachable()
    test_translation_panel(app, live)
    print("\n全部通过 ✔" + ("" if live else "（真实请求部分已跳过：本地翻译服务未启动）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
