# test/test_ocr_model_page.py
"""OcrModelPage「OCR模型」设置页冒烟测试：
- 卡片三行布局：第一行英文名 + 徽标 + 大小，第二行模型信息/下载|删除，第三行支持语言
- 使用中徽标跟随配置键 ocr/model（当前模型在 OCR 窗口「模型选项」中选择）
- 未下载 → 下载按钮；已下载 → 删除按钮（删除后文件移除、空目录清理）
- 使用中模型删除后回退默认模型
- 筛选：家族 / 语言 / 已下载；信息弹窗内容与主题样式组件存在
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from _qt_platform import ensure_qt_platform
ensure_qt_platform("windows")

# 页面构建/重置会写配置，重定向到临时目录避免污染真实 ~/.pixocr/config.json；
# 模型目录同样指向临时目录，安装/删除测试不触碰真实 ~/.oxocr
from pixocr.utils.config import AppConfig

AppConfig._dir = tempfile.mkdtemp(prefix="pixocr_test_")
AppConfig._path = os.path.join(AppConfig._dir, "config.json")
os.environ["OXOCR_MODEL_DIR"] = tempfile.mkdtemp(prefix="pixocr_test_models_")

from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtCore import Qt

import pixocr.ui.settings.ocr_model_page as page_mod
from pixocr.core.ocr.model_registry import (
    DEFAULT_MODEL_ID, delete_model, model_files,
)
from pixocr.ui.settings.ocr_model_page import (
    ElidedLabel, ModelInfoDialog, ModelCard, OcrModelPage,
)


def _fake_install(name: str):
    """在临时模型目录写入空文件，模拟「已下载」状态（仅校验文件存在性）。"""
    model_dir = os.environ["OXOCR_MODEL_DIR"]
    for rel in model_files(name):
        path = os.path.join(model_dir, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x")


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    cfg = AppConfig()
    page = OcrModelPage(cfg)

    # ── 1. 默认加载：卡片列表与两行布局 ──
    assert page._cards, "卡片列表为空"
    card = page._cards[DEFAULT_MODEL_ID]
    assert card is not None, "默认模型卡片缺失"
    # 第一行：原始英文名称
    assert card.lbl_name.text() == DEFAULT_MODEL_ID
    assert card.lbl_name.toolTip() == DEFAULT_MODEL_ID, "名称应悬浮显示全部"
    # 第二行：支持语言
    langs_text = card.lbl_langs.text()
    assert langs_text.startswith("支持语言："), f"第二行应为支持语言：{langs_text}"
    assert "简体中文" in langs_text, f"语言列表缺简体中文：{langs_text}"
    assert card.lbl_langs.toolTip() == card.lbl_langs.raw_text(), "语言应悬浮显示全部"
    # 排序：未下载部分按当前发布时间倒序（anaksor 2026-11-04 最新在前）
    order = list(page._cards)
    assert order[0] == "anaksor_ocr" and order[1] == "openthai2.0_ocr", \
        f"未下载应按发布时间倒序，得到前两位 {order[:2]}"
    # 名称在最左；大小气泡与安装徽标在最右（名称→大小→徽标），同为气泡样式
    grid = card.layout()
    row0 = grid.itemAtPosition(0, 0)
    assert row0 is not None and row0.layout() is not None, \
        "第一行应为「名称+大小+徽标」行布局"
    lay0 = row0.layout()
    assert lay0.indexOf(card.lbl_name) < lay0.indexOf(card.chip_size) \
        < lay0.indexOf(card.badge), "大小与安装徽标应依次排在名称右侧最右处"
    assert card.chip_size.objectName() == "modelBadge" \
        and card.badge.objectName() == "modelBadge", "大小应与安装信息同款气泡"
    assert card.chip_size.text() == "30.3 MB"
    # 第二行：开源日期；第三行：支持语言
    row_date = grid.getItemPosition(grid.indexOf(card.lbl_date))[0]
    row_langs = grid.getItemPosition(grid.indexOf(card.lbl_langs))[0]
    assert row_date == 1, "开源日期应在第二行"
    assert card.lbl_date.text() == "开源日期：2026-06-18", \
        f"第二行左侧应为「开源日期：+日期」，得到 {card.lbl_date.text()}"
    assert row_langs == 2, "语言须在第三行"
    print("[1] 卡片三行布局与英文名称/支持语言正确")

    # ── 2. 按钮状态：使用中（默认模型未下载）/ 未下载 + 简化「已下载」筛选项 ──
    # 默认模型在全新配置下即为「使用中」（未下载），按钮仍为下载
    assert card.badge.text() == "使用中"
    assert card.btn_action.text() == "下载"
    assert card.btn_action.property("kind") == "download"
    assert card.btn_info.text() == "模型信息"
    other = page._cards["duguang_ocr_small"]
    assert other.badge.text() == "未下载"
    assert other.btn_action.text() == "下载"
    assert page.check_installed_only.text() == "已下载"
    assert page.combo_lang.itemText(0) == "全部语言"
    assert page.combo_lang.itemData(0) == "", "语言筛选默认全部"
    # 常用语言置顶顺序，其余按显示名排后
    lang_items = [page.combo_lang.itemText(i)
                  for i in range(1, page.combo_lang.count())]
    assert lang_items[:15] == ["LaTeX", "简体中文", "繁体中文", "拉丁文",
                               "英文", "日文", "韩文", "法文", "泰文",
                               "俄罗斯文", "德文", "意大利文", "西班牙文",
                               "越南文", "高棉文"], \
        f"语言置顶顺序不符：{lang_items[:15]}"
    assert lang_items[15:] == sorted(lang_items[15:]), "其余语言应按显示名排序"
    print("[2] 未下载/使用中状态与筛选项正确")

    # ── 3. ElidedLabel：超宽截断 + 悬浮完整文本 ──
    el = ElidedLabel("ppocrv5_latin_mobile_xxxxxxxxxxxx")
    el.resize(60, 20)
    el.show()          # resizeEvent 在展示后才会派发（与真实布局一致）
    app.processEvents()
    assert el.text() != el.raw_text() and el.text().endswith("…"), "应单行省略"
    assert el.toolTip() == el.raw_text()
    el.close()
    el2 = ElidedLabel("abc")
    el2.resize(200, 20)
    el2.show()
    app.processEvents()
    assert el2.text() == "abc", "宽度足够时不截断"
    el2.close()
    print("[3] ElidedLabel 单行省略与悬浮全文正确")

    # ── 4. 使用中徽标跟随配置键 ocr/model（OCR 窗口选择后写同一键） ──
    cfg.ocr_model = "duguang_ocr_small"
    page._refresh_cards()
    card = page._cards["duguang_ocr_small"]
    assert card.badge.text() == "使用中"
    assert page._cards[DEFAULT_MODEL_ID].badge.text() == "未下载", \
        "原使用中模型应回退为未下载"
    print("[4] 使用中徽标跟随配置生效")

    # ── 5. 模型信息弹窗 ──
    dlg = ModelInfoDialog(card.info, card.detail, card.installed,
                          card.is_current, lang="zh_CN")
    name_lbl = dlg.findChild(QLabel, "infoName")
    assert name_lbl is not None and name_lbl.text() == "duguang_ocr_small"
    status = dlg.findChild(QLabel, "infoStatus")
    assert status is not None and status.text() == "使用中"
    sections = [w.text() for w in dlg.findChildren(QLabel, "infoSection")]
    assert sections == ["基本信息", "支持语言", "许可与能力"], f"信息分组缺失：{sections}"
    chips = dlg.findChildren(QLabel, "infoChip")
    assert len(chips) == 3, "能力 chip 应为 3 个"
    assert dlg.findChild(QLabel, "infoStars") is None, "识别评级应已移除"
    # 基本信息含原始/当前作者与日期（当前行取库回退值）
    kv = _kv_map(dlg)
    assert kv.get("原始作者") == "通义实验室（阿里巴巴） / Tongyi Lab (Alibaba)"
    assert kv.get("原始开源日期") == "2023-05-29"
    assert kv.get("当前作者") == "luckycucu"
    assert kv.get("当前开源日期") == "2025-05-17"
    assert dlg.windowModality() == Qt.WindowModal, \
        "模型信息弹窗应为窗口级模态（应用级模态会阻塞截图遮罩）"
    print("[5] 模型信息弹窗内容完整")

    # ── 5b. 信息弹窗异步 open()：持有引用，关闭后释放 ──
    page._on_show_info("duguang_ocr_small")
    info = page._info_dialog
    assert info is not None and info.isVisible(), "信息弹窗应以 open() 异步显示"
    assert info.windowModality() == Qt.WindowModal
    info.reject()
    app.processEvents()
    assert page._info_dialog is None, "弹窗关闭后应释放引用"
    print("[5b] 信息弹窗窗口级模态与异步引用管理正确")

    # ── 6. 筛选：家族 + 语言 + 已下载 ──
    idx = page.combo_family.findData("indra_ocr")
    page.combo_family.setCurrentIndex(idx)
    assert page._cards and all(
        m["family"] == "indra_ocr" for m in
        _visible_infos(page)), "家族过滤失效"

    idx = page.combo_lang.findData("latex")
    page.combo_lang.setCurrentIndex(idx)
    latex_cards = page._cards
    assert latex_cards, "语言筛选 latex 结果为空"
    assert all("latex" in m["languages"] for m in _visible_infos(page))
    print("[6] 家族/语言筛选生效")

    page.combo_family.setCurrentIndex(0)
    page.combo_lang.setCurrentIndex(0)

    # ── 7. 已下载 → 删除按钮 → 删除流程（文件移除 + 空目录清理） ──
    target = "openthai2.0_ocr"
    _fake_install(target)
    page._refresh_cards()
    card = page._cards[target]
    assert card.installed and card.badge.text() == "已下载"
    assert card.btn_action.text() == "删除", "已下载应显示删除按钮"
    assert card.btn_action.property("kind") == "danger"

    paths = [os.path.join(os.environ["OXOCR_MODEL_DIR"],
                          rel.replace("/", os.sep))
             for rel in model_files(target)]
    subdirs = {os.path.dirname(p) for p in paths}

    page_mod.message_dialog.confirm = lambda *a, **k: False
    page._on_delete(target)
    assert os.path.exists(paths[0]), "取消删除不应移除文件"

    page_mod.message_dialog.confirm = lambda *a, **k: True
    page._on_delete(target)
    assert not any(os.path.exists(p) for p in paths), "删除后文件应移除"
    assert not any(os.path.isdir(d) for d in subdirs), "空目录应清理"
    card = page._cards[target]
    assert card.badge.text() == "未下载" and card.btn_action.text() == "下载"
    print("[7] 删除按钮与删除流程正确")

    # ── 8. 使用中模型删除 → 回退默认 ──
    _fake_install(target)
    _fake_install("duguang_ocr_small")
    page._refresh_cards()
    cfg.ocr_model = target
    page._refresh_cards()
    assert cfg.ocr_model == target
    page_mod.message_dialog.confirm = lambda *a, **k: True
    page._on_delete(target)
    assert cfg.ocr_model == "duguang_ocr_small", \
        f"删除使用中模型应回退到已下载模型，得到 {cfg.ocr_model}"
    print("[8] 使用中模型删除后回退默认生效")

    # ── 9. 共享文件保护：删除一个模型不影响其他共用文件的模型 ──
    # ppocrv6_small 与 ppocrv6_tiny 共用 cls 权重（18 个 ppocr 模型共用）
    _fake_install("ppocrv6_small")
    _fake_install("ppocrv6_tiny")
    page._refresh_cards()
    shared_cls = next(
        rel for rel in model_files("ppocrv6_small") if "cls" in rel)
    cls_path = os.path.join(os.environ["OXOCR_MODEL_DIR"],
                            shared_cls.replace("/", os.sep))
    assert os.path.exists(cls_path)
    page_mod.message_dialog.confirm = lambda *a, **k: True
    page._on_delete("ppocrv6_small")
    assert os.path.exists(cls_path), "共享 cls 文件删除后应保留"
    assert not page._cards["ppocrv6_small"].installed, "被删模型应为未下载"
    assert page._cards["ppocrv6_tiny"].installed, \
        "共用 cls 的其他模型不应受影响"
    # 两段排序：已下载（ppocrv6_tiny 2026-06-18 > duguang_ocr_small 2025-05-17）
    # 在前且按发布时间倒序；未下载部分同样倒序（anaksor 最新）
    order = list(page._cards)
    assert order[:2] == ["ppocrv6_tiny", "duguang_ocr_small"], \
        f"已下载部分应按发布时间倒序，得到 {order[:2]}"
    assert order.index("anaksor_ocr") > order.index("duguang_ocr_small"), \
        "未下载部分应排在已下载之后"
    print("[9] 共享文件保护与两段发布时间排序生效")

    # ── 10. 已下载筛选 ──
    page._refresh_cards()
    page.check_installed_only.setChecked(True)
    assert page._cards and all(
        m["installed"] for m in _visible_infos(page)), "已下载筛选失效"
    page.check_installed_only.setChecked(False)
    print("[10] 已下载筛选生效")

    # ── 11. 下载失败：剥离 oxocr 重复标题/建议，重排为「失败日志」 ──
    sample_error = (
        "模型 'openthai2.0_ocr' 下载失败（源: modelscope, huggingface）：\n"
        "  [modelscope] [E1020] Connection failed: timeout\n"
        "  [huggingface] cannot find the requested files\n"
        "请检查网络后重试，或手动下载文件放置到 E:\\models"
    )
    log = page_mod._download_error_log(sample_error)
    assert log == (
        "  [modelscope] [E1020] Connection failed: timeout\n"
        "  [huggingface] cannot find the requested files"), log
    assert page_mod._download_error_log("plain error") == "plain error", \
        "非 oxocr 格式应原样保留"

    shown = {}
    orig_show_error = page_mod.message_dialog.show_error
    page_mod.message_dialog.show_error = (
        lambda parent, title, text: shown.update(title=title, text=text))
    try:
        page._on_download_failed("openthai2.0_ocr", sample_error)
    finally:
        page_mod.message_dialog.show_error = orig_show_error
    text = shown["text"]
    lines = text.splitlines()
    assert shown["title"] == "下载失败"
    assert lines[0] == "模型 openthai2.0_ocr 下载失败："
    assert lines[1].startswith("请检查网络后重试，或手动下载文件放置到 ")
    assert os.path.normcase(lines[1].split("放置到 ", 1)[1]) == os.path.normcase(
        str(page_mod.resolve_model_dir())), "建议行应使用当前模型目录"
    assert lines[2] == ""
    assert lines[3] == "失败日志:"
    assert "（源:" not in text, "不应保留 oxocr 重复标题"
    assert text.count("请检查网络后重试") == 1, "建议行不应重复"
    assert "[modelscope]" in text and "[huggingface]" in text
    print("[11] 下载失败日志整理与弹窗文案正确")

    print("\n全部通过")
    return 0


def _visible_infos(page: OcrModelPage):
    """当前列表中卡片的原始 info（不受 _cards dict 顺序影响）。"""
    return [page._cards[n].info for n in page._cards]


def _kv_map(dlg):
    """信息弹窗键值映射：沿每个键所在行的布局取其值控件文本。"""
    out = {}
    for k in dlg.findChildren(QLabel, "infoKey"):
        row = k.parent().layout() if k.parent() else None
        if row is not None and row.count() >= 2:
            v = row.itemAt(1).widget()
            if isinstance(v, QLabel):
                out[k.text()] = v.text()
    return out


if __name__ == "__main__":
    sys.exit(main())
