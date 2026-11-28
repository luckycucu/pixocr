# 常见问题

**配置与数据存在哪里？**

| 路径                                                            | 内容                                                                                           |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `~/.pixocr/config.json`                                       | 全部设置项（快捷键、外观、保存、截图、贴图、OCR、翻译）                                        |
| `./models/`（源码）或 `PixOCR.exe` 同级 `models/`（打包） | OCR 模型文件（应用内下载；可在「设置 → OCR模型」修改目录，环境变量 `OXOCR_MODEL_DIR` 可改） |
| `~/Pictures/PixOCR/`                                          | 截图自动保存目录（可在「设置 → 保存」中修改）                                                 |
| `~/Pictures/PixOCR/history/`                                  | 截图历史，按数量或天数自动清理                                                                 |
| `~/Pictures/PixOCR/ocr_history/`                              | OCR 历史（`history.json`）                                                                   |
| `~/.pixocr/clipboard_history.json`                            | 剪贴板记录，默认保留 1000 条（目录与条数可在「设置 → 剪贴板」中修改）                         |

保存文件名支持 strftime 与内置变量 `$%width$`、`$%height$`、`$%os$`、`$%username$`、`$%uuid$`、`$%timestampS$`、`$%timestampMS$`，例如 `PixOCR_$%os_%Y%m%d_%H%M%S_%f$` → `PixOCR_windows_20260815_101647_438`。

**按快捷键没反应？**
先看托盘「禁用快捷键」是否勾选，再核对「设置 → 快捷键」的当前绑定。如果不行，可能是被其他软件占用干扰，请设置其他快捷键。

**OCR 提示找不到模型？**
到「设置 → OCR模型」点击对应卡片的「下载」；离线环境可从 [ModelScope（mscoder/oxocr）](https://modelscope.cn/models/mscoder/oxocr) 或 [HuggingFace（Luoaho/oxocr）](https://huggingface.co/Luoaho/oxocr) 手动下载文件放入模型目录（源码运行为项目根 `models/`，打包版为 `PixOCR.exe` 同级的 `models/` 目录；目录结构与文件名必须与模型清单一致）。

**任务管理器里内存看起来一直在涨？**
设置窗口与截图会话构建时会产生一次性内存增长，空闲时程序会 GC 并修剪减少内存占用。OCR 模型常驻内存（「设置 → OCR」可切换为子进程模式，识别后释放内存）。

**翻译一直失败？**
「设置 → 翻译」里的 API 地址需为 OpenAI 兼容根地址（`http://host:port/v1`，写到 `/chat/completions` 也可）；响应慢时调大「超时时间」或切换「思考」开关。
