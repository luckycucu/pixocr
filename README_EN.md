<div align="center">
  <img src="pixocr/resources/icon/logo.svg" alt="PixOCR Logo" width="128" height="128" />
  <h1>PixOCR</h1>
  <p><strong>Desktop OCR · Screenshot · Pin · Annotation · Translation</strong></p>
  <p><em>A Windows desktop OCR tool with fully offline recognition, screenshot, pin & translation.</em></p>
  <p>
    <a href="#license"><img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" alt="License" /></a>
    <img src="https://img.shields.io/badge/Platform-Windows-0078d4.svg" alt="Platform" />
    <img src="https://img.shields.io/badge/Python-3.10+-3776ab.svg" alt="Python" />
    <img src="https://img.shields.io/badge/UI-PySide6-41cdad.svg" alt="PySide6" />
    <img src="https://img.shields.io/badge/OCR-oxocr%20%C2%B7%20PP--OCRv6%20ONNX-orange.svg" alt="OCR" />
  </p>
  <p>
    <a href="#interface-preview">Interface Preview</a> ·
    <a href="#quick-start">Quick Start</a> ·
    <a href="#keyboard-shortcuts">Keyboard Shortcuts</a> ·
    <a href="docs/FAQ_EN.md">FAQ</a> ·
    <a href="docs/dev.md">Developer Guide</a>
  </p>
  <p>
    <a href="README.md">简体中文</a> ·
    <b>English</b>
  </p>
</div>

---

PixOCR is an **OCR tool for Windows** with the following features:

- **OCR**: Offline recognition powered by [oxocr](examples/oxocr/README_zh.md), with 45 models; covers 125 languages & scripts including Simplified Chinese, Traditional Chinese, English and Japanese, plus LaTeX formula recognition. A built-in **model manager** lets you download OCR models in one click.
- **Screenshot**: Region and full-screen capture; supports multiple monitors and smart window / widget-level selection.
- **Annotation**: Edit the selection in place once confirmed; tools include rectangle, ellipse, arrow, pencil / highlighter, text, numbered markers, mosaic and more.
- **Pin**: Pin images to the screen; a pinned image can be annotated further or OCR-ed directly.
- **Translation**: Send recognition results to an LLM (OpenAI-compatible API) for translation in one click.
- **Tray resident + global hotkeys**: `F4` OCR, `F1` region screenshot, `F3` full-screen screenshot by default.

## Table of Contents

- [Interface Preview](#interface-preview)
- [Quick Start](#quick-start)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [Supported Languages](#supported-languages)
- [FAQ](docs/FAQ_EN.md)
- [Acknowledgments](#acknowledgments)
- [License](#license)

## Interface Preview

<p align="center"><strong>OCR</strong><br/><img src="docs/images/ocr-history.png" alt="Text recognition & recognition history" width="415" /></p>

<p align="center"><strong>OCR Model Management</strong><br/><img src="docs/images/settings-ocr-model.png" alt="OCR model management" width="415" /></p>

## Quick Start

### Option 1: Use the release build

Download `pixocr-win-x64-v<version>.zip` from the [Release](https://github.com/luckycucu/pixocr/releases) page — no installation required: extract it to any directory and run `PixOCR.exe`; the app then resides in the system tray.

Models are downloaded inside the app: right-click the tray icon → Settings → **OCR Models**, then click "Download" on the card (the default model `ppocrv6_small` ships preinstalled with the package, ready to use out of the box).

### Option 2: Run from source

```bash
git clone https://github.com/luckycucu/pixocr.git
cd pixocr

# 1) Install dependencies (a conda / venv virtual environment is recommended)
python -m pip install -r requirements.txt

# 2) Generate Qt resources and translations (required after the first clone; artifacts are not committed)
pyside6-rcc pixocr/resources.qrc -o pixocr/resources_rc.py
pyside6-lrelease pixocr/i18n/zh_CN.ts pixocr/i18n/en_US.ts

# 3) Launch
python -m pixocr.main
```

The first time you use OCR, download the model you need under Settings → OCR Models (default `ppocrv6_small`, about 30 MB; stored in the project-root `models/` when running from source, or in `models/` next to `PixOCR.exe` for the packaged build). Screenshot, pin and other features are unaffected if you don't download a model.

## Keyboard Shortcuts

All shortcuts can be re-recorded under Settings → Shortcuts; you can also tick "Disable shortcuts" in the tray menu to temporarily disable all of them.

| Scenario             | Shortcut                                                                                                                                                                                                                                                                                                                   |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Global hotkeys       | `F4` OCR · `F1` Region screenshot · `F3` Full-screen screenshot · `Alt+V` Clipboard history                                                                                                                                                                                                                                                                               |
| Screenshot & annotation | `Enter` Confirm · `Esc` Cancel/Exit · `Ctrl+C` Copy · `Ctrl+S` Save · `Ctrl+Z` Undo · `Ctrl+Y` Redo · `1`–`7` Switch tools · `H`/`R` Copy HEX/RGB color · Scroll wheel Adjust stroke width |
| Pin window           | `Esc` Close · `Ctrl+E` Edit · `Ctrl+T` Always on top · `Ctrl+Shift+S` Shadow · Scroll wheel Zoom · `Alt`+Scroll wheel Opacity                                                                                                                                                                                            |

## Supported Languages

The OCR models support **125 languages** in total.

| Chinese              | English              |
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

## FAQ

For secondary development or packaging it yourself, head to the **[Developer Guide (docs/dev.md)](docs/dev.md)**.

For frequently asked questions (config & data locations, shortcut issues, model download, memory usage, translation failures, etc.), see **[docs/FAQ_EN.md](docs/FAQ_EN.md)**.

## Acknowledgments

- [RapidOCR](https://modelscope.cn/models/RapidAI/RapidOCR)
- [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)
- [hiroi-sora/Umi-OCR](https://github.com/hiroi-sora/Umi-OCR)
- [qwen](https://www.qianwen.com/)
- [opencode](https://opencode.ai/zh)
- [zcode](https://zcode.z.ai/cn)
- [deepseek](https://chat.deepseek.com/)
- [modelscope](https://modelscope.cn/home)

## License

PixOCR is open-sourced under the **Apache License 2.0** (model weights follow their respective licenses).

---

<div align="center">
  <sub>If PixOCR helps you, a Star on the <a href="https://github.com/luckycucu/pixocr">GitHub repository</a> is much appreciated.</sub>
</div>
