<div align="center">
  <img src="pixocr/resources/icon/logo.svg" alt="PixOCR Logo" width="128" height="128" />
  <h1>PixOCR</h1>
  <p><strong>桌面OCR · 截图 · 贴图 · 标注 · 翻译</strong></p>
  <p><em>A Windows desktop OCR tool with fully offline recognition, screenshot, pin & translation.</em></p>
  <p>
    <a href="#许可证"><img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" alt="License" /></a>
    <img src="https://img.shields.io/badge/Platform-Windows-0078d4.svg" alt="Platform" />
    <img src="https://img.shields.io/badge/Python-3.10+-3776ab.svg" alt="Python" />
    <img src="https://img.shields.io/badge/UI-PySide6-41cdad.svg" alt="PySide6" />
    <img src="https://img.shields.io/badge/OCR-oxocr%20%C2%B7%20PP--OCRv6%20ONNX-orange.svg" alt="OCR" />
  </p>
  <p>
    <a href="#界面预览">界面预览</a> ·
    <a href="#快速开始">快速开始</a> ·
    <a href="#快捷键">快捷键</a> ·
    <a href="docs/FAQ.md">FQA</a> ·
    <a href="docs/dev.md">开发指南</a>
  </p>
  <p>
    <b>简体中文</b> ·
    <a href="README_EN.md">English</a>
  </p>
</div>

---

PixOCR 是一款面向 Windows 的 **OCR 工具软件**，包含以下功能：

- **OCR**：基于 [oxocr](examples/oxocr/README_zh.md)的离线识别，支持45个模型；覆盖简体中文、繁体中文、英文、日文等125种语言文字、包含Latex公式识别。内置**模型管理**，可以一键下载OCR模型。
- **截图**：区域截图与全屏截图，支持多显示器与窗口 / 控件级智能框选。
- **标注**：选区确定后原地编辑，提供矩形、圆形、箭头、铅笔 / 记号笔、文字、序号标记、马赛克等工具。
- **贴图**：支持贴图，贴图内可继续标注或直接 OCR。
- **翻译**：识别结果一键送入大模型（OpenAI 兼容接口）翻译。
- **常驻托盘 + 全局热键**：默认 `F4` OCR、`F1` 区域截图、`F3` 全屏截图。

## 目录

- [界面预览](#界面预览)
- [快速开始](#快速开始)
- [快捷键](#快捷键)
- [支持语言](#支持语言)
- [FQA](docs/FAQ.md)
- [致谢](#致谢)
- [许可证](#许可证)

## 界面预览

<p align="center"><strong>OCR</strong><br/><img src="docs/images/ocr-history.png" alt="文字识别与识别历史" width="415" /></p>

<p align="center"><strong>OCR 模型管理</strong><br/><img src="docs/images/settings-ocr-model.png" alt="OCR 模型管理" width="415" /></p>

## 快速开始

### 方式一：使用发布版

下载 [Release](https://github.com/luckycucu/pixocr/releases) 中的 `pixocr-win-x64-v<版本号>.zip`，免安装、解压到任意目录后运行 `PixOCR.exe`，程序常驻托盘。

模型在应用内下载：托盘右键 → 设置 → **OCR模型**，点击卡片上的「下载」即可（默认模型 `ppocrv6_small` 已随包预置，开箱即用）。

### 方式二：从源码运行

```bash
git clone https://github.com/luckycucu/pixocr.git
cd pixocr

# 1) 安装依赖（建议使用 conda / venv 虚拟环境）
python -m pip install -r requirements.txt

# 2) 生成 Qt 资源与翻译（首次克隆后必做，产物不入库）
pyside6-rcc pixocr/resources.qrc -o pixocr/resources_rc.py
pyside6-lrelease pixocr/i18n/zh_CN.ts pixocr/i18n/en_US.ts

# 3) 启动
python -m pixocr.main
```

首次使用 OCR 时，在「设置 → OCR模型」下载所需模型（默认 `ppocrv6_small`，约 30 MB，存放在源码运行时的项目根 `models/` 或打包后的 `PixOCR.exe` 同级 `models/`）；不下载模型时截图、贴图等功能不受影响。

## 快捷键

全部可在「设置 → 快捷键」中重新录制，也可在托盘勾选「禁用快捷键」临时全部停用。

| 场景     | 快捷键                                                                                                                                                                                     |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 全局热键 | `F4` OCR · `F1` 区域截图 · `F3` 全屏截图 · `Alt+V` 剪贴板记录                                                                                                                   |
| 截图标注 | `Enter` 确认 · `Esc` 取消/退出 · `Ctrl+C` 复制 · `Ctrl+S` 保存 · `Ctrl+Z` 撤销 · `Ctrl+Y` 重做 · `1`–`7` 切换工具 · `H`/`R` 复制 HEX/RGB 色值 · 滚轮 调整粗细 |
| 贴图窗口 | `Esc` 关闭 · `Ctrl+E` 编辑 · `Ctrl+T` 置顶 · `Ctrl+Shift+S` 阴影 · 滚轮 缩放 · `Alt`+滚轮 透明度                                                                            |

## 支持语言

OCR 模型共支持 **125 种语言**。

| 中文                 | English              |
| -------------------- | -------------------- |
| LaTeX（公式）        | LaTeX (formulas)     |
| 简体中文             | Chinese (Simplified) |
| 繁体中文             | Traditional Chinese  |
| 拉丁文               | Latin                |
| 英文                 | English              |
| 日文                 | Japanese             |
| 韩文                 | Korean               |
| 法文                 | French               |
| 泰文                 | Thai                 |
| 俄罗斯文             | Russian              |
| 德文                 | German               |
| 意大利文             | Italian              |
| 西班牙文             | Spanish              |
| 越南文               | Vietnamese           |
| 高棉文               | Khmer                |
| 丹麦文               | Danish               |
| 乌克兰文             | Ukrainian            |
| 乌兹别克文           | Uzbek                |
| 乌尔都文             | Urdu                 |
| 乌德穆尔特文         | Udmurt               |
| 亚美尼亚文           | Armenian             |
| 保加利亚文           | Bulgarian            |
| 信德文               | Sindhi               |
| 俾路支文             | Balochi              |
| 僧伽罗文             | Sinhala              |
| 克丘亚文             | Quechua              |
| 克罗地亚文           | Croatian             |
| 冰岛文               | Icelandic            |
| 列兹金文             | Lezgian              |
| 加利西亚文           | Galician             |
| 加泰罗尼亚文         | Catalan              |
| 匈牙利文             | Hungarian            |
| 南非荷兰文           | Afrikaans            |
| 博杰普尔文           | Bhojpuri             |
| 卡尔梅克文           | Kalmyk               |
| 卡巴尔达文           | Kabardian            |
| 卡拉卡尔帕克文       | Karakalpak           |
| 卡纳达文             | Kannada              |
| 卢森堡文             | Luxembourgish        |
| 印古什文             | Ingush               |
| 印地文               | Hindi                |
| 印度尼西亚文         | Indonesian           |
| 古英文               | Old English          |
| 吉尔吉斯文           | Kyrgyz               |
| 哈萨克文             | Kazakh               |
| 哈里亚纳文           | Haryanvi             |
| 图瓦文               | Tuvinian             |
| 土耳其文             | Turkish              |
| 塔加洛文             | Tagalog              |
| 塔吉克文             | Tajik                |
| 塔巴萨兰文           | Tabasaran            |
| 塞尔维亚文（拉丁）   | Serbian (Latin)      |
| 塞尔维亚文（西里尔） | Serbian (Cyrillic)   |
| 天城文               | Devanagari           |
| 奥塞梯文             | Ossetian             |
| 威尔士文             | Welsh                |
| 孔卡尼文             | Konkani              |
| 孟加拉文             | Bengali              |
| 富拉文               | Fula                 |
| 尼泊尔文             | Nepali               |
| 尼瓦尔文             | Newar                |
| 巴什基尔文           | Bashkir              |
| 巴利文               | Pali                 |
| 巴斯克文             | Basque               |
| 布里亚特文           | Buriat               |
| 希伯来文             | Hebrew               |
| 希腊文               | Greek                |
| 库尔德文             | Kurdish              |
| 拉克文               | Lak                  |
| 拉脱维亚文           | Latvian              |
| 挪威文               | Norwegian            |
| 捷克文               | Czech                |
| 斯洛伐克文           | Slovak               |
| 斯洛文尼亚文         | Slovenian            |
| 斯瓦希里文           | Swahili              |
| 普什图文             | Pashto               |
| 梵文                 | Sanskrit             |
| 楚瓦什文             | Chuvash              |
| 欧西坦文             | Occitan              |
| 比哈尔文             | Bihari               |
| 毛利文               | Maori                |
| 波兰文               | Polish               |
| 波斯尼亚文           | Bosnian              |
| 波斯文               | Persian              |
| 泰卢固文             | Telugu               |
| 泰米尔文             | Tamil                |
| 爱尔兰文             | Irish                |
| 爱沙尼亚文           | Estonian             |
| 瑞典文               | Swedish              |
| 白俄罗斯文           | Belarusian           |
| 科米文               | Komi                 |
| 立陶宛文             | Lithuanian           |
| 约鲁巴文             | Yoruba               |
| 维吾尔文             | Uyghur               |
| 缅甸文               | Burmese              |
| 罗曼什文             | Romansh              |
| 罗马尼亚文           | Romanian             |
| 老挝文               | Lao                  |
| 芬兰文               | Finnish              |
| 荷兰文               | Dutch                |
| 莫尔多瓦文           | Moldovan             |
| 萨哈文               | Sakha                |
| 萨达里文             | Sadri                |
| 葡萄牙文             | Portuguese           |
| 蒙古文               | Mongolian            |
| 西里尔文             | Cyrillic             |
| 豪萨文               | Hausa                |
| 车臣文               | Chechen              |
| 达尔格瓦文           | Dargwa               |
| 迈蒂利文             | Maithili             |
| 阿坎文               | Akan                 |
| 阿塞拜疆文           | Azerbaijani          |
| 阿姆哈拉文           | Amharic              |
| 阿尔巴尼亚文         | Albanian             |
| 阿布哈兹文           | Abkhaz               |
| 阿拉伯文             | Arabic               |
| 阿瓦尔文             | Avar                 |
| 阿迪赫文             | Adyghe               |
| 鞑靼文               | Tatar                |
| 马其顿文             | Macedonian           |
| 马加希文             | Magahi               |
| 马拉地文             | Marathi              |
| 马来文               | Malay                |
| 马耳他文             | Maltese              |
| 马里文               | Mari                 |

## FQA

二次开发、自行打包请移步 **[开发者指南 docs/dev.md](docs/dev.md)**。

常见问题（配置与数据位置、快捷键失灵、模型下载、内存占用、翻译失败等）见 **[docs/FAQ.md](docs/FAQ.md)**。

## 致谢

- [RapidOCR](https://modelscope.cn/models/RapidAI/RapidOCR)
- [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)
- [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR)
- [qwen](https://www.qianwen.com/)
- [opencode](https://opencode.ai/zh)
- [zcode](https://zcode.z.ai/cn)
- [deepseek](https://chat.deepseek.com/)
- [modelscope](https://modelscope.cn/home)

## 许可证

PixOCR 采用 **Apache License 2.0** 开源（模型权重遵循其各自许可）。

---

<div align="center">
  <sub>如果 PixOCR 对你有帮助，欢迎到 <a href="https://github.com/luckycucu/pixocr">GitHub 仓库</a> 点个 Star。</sub>
</div>
