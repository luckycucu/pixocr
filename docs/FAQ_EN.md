# Frequently Asked Questions

**Where are configuration and data stored?**

| Path                                                            | Contents                                                                                                                                                    |
| --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `~/.pixocr/config.json`                                       | All settings (shortcuts, appearance, save, screenshot, pin, OCR, translation)                                                                                |
| `./models/` (from source) or `models/` next to `PixOCR.exe` (packaged) | OCR model files (downloaded in-app; the directory can be changed under Settings → OCR Models, or via the `OXOCR_MODEL_DIR` environment variable) |
| `~/Pictures/PixOCR/`                                          | Auto-save directory for screenshots (changeable under Settings → Save)                                                                                      |
| `~/Pictures/PixOCR/history/`                                  | Screenshot history, cleaned up automatically by count or age in days                                                                                        |
| `~/Pictures/PixOCR/ocr_history/`                              | OCR history (`history.json`)                                                                                                                              |
| `~/.pixocr/clipboard_history.json`                            | Clipboard history, keeping 1000 entries by default (directory and entry count changeable under Settings → Clipboard)                                        |

Save filenames support strftime plus the built-in variables `$%width$`, `$%height$`, `$%os$`, `$%username$`, `$%uuid$`, `$%timestampS$`, `$%timestampMS$`, e.g. `PixOCR_$%os_%Y%m%d_%H%M%S_%f$` → `PixOCR_windows_20260815_101647_438`.

**Hotkeys don't respond?**
First check whether "Disable shortcuts" is ticked in the tray menu, then verify the current bindings under Settings → Shortcuts. If that doesn't help, the keys may be taken by other software — set different shortcuts instead.

**OCR says the model can't be found?**
Go to Settings → OCR Models and click "Download" on the matching card. In offline environments, manually download the files from [ModelScope (mscoder/oxocr)](https://modelscope.cn/models/mscoder/oxocr) or [HuggingFace (Luoaho/oxocr)](https://huggingface.co/Luoaho/oxocr) and place them into the model directory (project-root `models/` when running from source, or the `models/` folder next to `PixOCR.exe` for the packaged build; the directory structure and file names must match the model manifest exactly).

**Memory keeps growing in Task Manager?**
Building the settings window and a screenshot session causes one-off memory growth; while idle the app garbage-collects and prunes to reduce memory usage. The OCR model stays resident in memory (under Settings → OCR you can switch to subprocess mode, which releases memory after recognition).

**Translation keeps failing?**
The API address under Settings → Translation must be an OpenAI-compatible base URL (`http://host:port/v1`; an address ending with `/chat/completions` also works). If responses are slow, increase the "Timeout" or toggle the "Thinking" switch.
