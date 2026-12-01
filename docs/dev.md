# PixOCR 开发者指南

本文面向**参与 PixOCR 源码开发 / 自行打包**的读者。使用者请先看仓库根目录的 [README.md](../README.md)。

| 主题       | 文档                                                                 |
| ---------- | -------------------------------------------------------------------- |
| 功能与使用 | [README.md](../README.md)                                             |
| OCR 模型   | [models/README.md](../models/README.md)                               |
| 国际化流程 | [pixocr/i18n/README.md](../pixocr/i18n/README.md)                     |
| 图标规范   | [pixocr/resources/icon/readme.md](../pixocr/resources/icon/readme.md) |

## 目录

- [开发环境与运行](#开发环境与运行)
- [目录结构与依赖方向](#目录结构与依赖方向)
- [架构要点](#架构要点)
- [测试](#测试)
- [国际化](#国际化)
- [图标与资源](#图标与资源)
- [打包发布](#打包发布)
- [编码与提交约定](#编码与提交约定)
- [开发者常见问题](#开发者常见问题)

## 开发环境与运行

### 系统要求

| 项目     | 要求                                                                      |
| -------- | ------------------------------------------------------------------------- |
| 操作系统 | Windows 10 / 11（依赖 UI Automation 与 Win32 特性，不支持 macOS / Linux） |
| Python   | 3.10+                                                                     |
| GUI 框架 | PySide6 6.11.x                                                            |
| 显卡     | 不需要，OCR使用 CPU 推理（onnxruntime）                                   |

### 依赖

```bash
python -m pip install -r requirements.txt
python -m pip install pytest             # 可选：运行测试
```

### 编译图标和语言

```bash
# 编译图标
pyside6-rcc pixocr/resources.qrc -o pixocr/resources_rc.py        # Qt 资源
# 编译语言
pyside6-lrelease pixocr/i18n/zh_CN.ts pixocr/i18n/en_US.ts      # 翻译 .qm
```

改过 `pixocr/resources.qrc` / 图标文件 / 界面文案后需重新执行对应命令。

### 运行与调试

```bash
python -m pixocr.main        # 或 python pixocr/main.py（两者等价，main.py 会自动补 sys.path）
```

- 程序退出需要通过托盘「退出」选项。

## 目录结构

```text
pixocr/
├── main.py                    # 应用入口与主控制器（截图会话调度、托盘、热键）
├── core/                      # 业务核心，与界面解耦
├── ui/                        # 界面层
├── utils/                     # 配置持久化、i18n、OCR / 剪贴板历史、系统工具函数
├── i18n/                      # .ts 源文件与提取/填充脚本
├── resources/                 # 图标资源（SVG/PNG）与来源记录
└── version.json               # 版本号与构建日期
```

依赖方向必须保持单向、无环：

```text
pixocr.main → pixocr.ui → pixocr.core ← pixocr.utils
```

## 测试

- 测试与冒烟脚本统一放在仓库根 `test/`
- `test_*.py` 可被 pytest 收集；`t_*.py` 多为需要桌面会话的 GUI 冒烟脚本，直接单文件运行：

```bash
python -m pytest test/
python test/test_translate.py
```

- 涉及真实抓屏、全局热键、托盘的用例需要交互式 Windows 会话，CI 上请只挑纯逻辑用例（如 `test_translate.py`、`test_ocr_corrections.py`）。
- `test/t_hotkey_advanced.py` 例外：它需要 `windows` 平台插件（不使用 offscreen），会真实注册系统热键并用 `keybd_event` 合成 Ctrl+Alt+Shift+F15，跑时会短暂抢占该组合键。
- 所有 GUI 测试在创建 `QApplication` 前经 `test/_qt_platform.py` 校正 `QT_QPA_PLATFORM`：外部残留的非法平台值（如 Linux 的 `xcb`、带空格的 `"xcb "`）会回退到脚本期望的平台，避免 Qt 弹出「no Qt platform plugin could be initialized」错误框。
- 新增图形交互功能时，优先把可断言的逻辑下沉到 `core/`，在 `test/` 里针对 core 写用例。

## 国际化

源语言为简体中文，代码内直接写 `self.tr("中文")`，翻译上下文取所在类名。新增/修改文案后按 [pixocr/i18n/README.md](../pixocr/i18n/README.md) 的标准流程执行，不要重复研究：

```text
lupdate (run_lupdate.py) → fill_ts.py 补译文 → lrelease 编译 .qm
```

要点：

- 提取：`python pixocr/i18n/run_lupdate.py`
- 补译：在 `pixocr/i18n/fill_ts.py` 的 `TRANSLATIONS` 中加 `("类名", "中文"): "English"`，再 `python pixocr/i18n/fill_ts.py`（有遗漏会报错列出）
- 编译：`pyside6-lrelease pixocr/i18n/zh_CN.ts pixocr/i18n/en_US.ts`

## 图标与资源

- 目录：`pixocr/resources/icon/{white,black,blue,gray,red,yellow}/`，按用途前缀命名（`tool_`、`action_`、`nav_`、`ocr_`）。
- 每个第三方图标都要在 `pixocr/resources/icon/readme.md` 的来源表中登记。
- 改完执行 `pyside6-rcc` 重新生成 `pixocr/resources_rc.py`。

## 打包发布

一键脚本 `script/build_exe.ps1`（PyInstaller）：

```powershell
.\script\build_exe.ps1 -Version 0.1.0   # 目录模式，指定版本号（推荐）
.\script\build_exe.ps1 -OneFile         # 单文件 exe
.\script\build_exe.ps1 -ConsoleMode     # 带控制台，调试用
.\script\build_exe.ps1 -DryRun          # 只打印选中的解释器，不打包
.\script\build_exe.ps1 -Python <env>    # 显式指定解释器或环境根目录
.\script\build_exe.ps1                  # 不指定版本号发布
```

## 编码与提交约定

- 只改任务范围内的文件，改动前先读相关文件与既有注释，不要推翻他人代码。
- 优先编辑已有文件，不创建文档/README（除非确有必要）；同类逻辑跟随现有命名与风格。
- 注释解释「为什么」，尤其是内存、DPI、时序、性能相关的取舍。
- 保持 `core / ui / utils` 分层与单向依赖，UI 层不承载业务计算。
- 涉及界面文案的改动必须走 i18n 流程，界面文本不得硬编码中文裸串。
- 提交信息沿用仓库历史风格：`feat:` / `fix:` / `refactor:` / `chore:` 前缀 + 简洁中文描述，一个提交只做一件事。

## 开发者常见问题

**克隆后启动报 `ModuleNotFoundError: pixocr`？**
从仓库根目录运行 `python -m pixocr.main`，而不是在 `pixocr/` 目录内运行。

**托盘图标与工具栏按钮全是空白？**
`pixocr/resources_rc.py` 未生成，执行 `pyside6-rcc pixocr/resources.qrc -o pixocr/resources_rc.py`。

**切到 English 仍有中文残留？**
先确认 `.qm` 已编译；再确认该条文案被 `tr()` / `QT_TRANSLATE_NOOP()` 提取到 `.ts`（在 `.ts` 里搜源文，搜不到即未提取，通常是把 `tr()` 参数写成了带外层括号的多行拼接）。

**pytest 收集不到脚本 / 收集了 GUI 脚本把会话卡住？**
`test/` 下 `t_*.py` 不会被收集；跑 GUI 冒烟脚本需交互式桌面会话，建议单文件执行。

**改完代码想确认解释器选对没有（打包场景）？**
`.\script\build_exe.ps1 -DryRun` 会打印实际选中的 `python.exe` 路径。
