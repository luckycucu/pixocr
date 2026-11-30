# -*- coding: utf-8 -*-
"""向 lupdate 生成的 .ts 文件填充译文并标记 finished。

- en_US.ts：按 TRANSLATIONS 填充专业英文译文
- zh_CN.ts：源语言等值译文（source == translation）
用法：python fill_ts.py
"""
import sys
import pathlib
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent

# (上下文, 源文) -> 英文译文；遵循截图类软件行业术语与 UI 文案惯例
TRANSLATIONS = {
    # ── ArrowStyle ──
    ("ArrowStyle", "➡️ 标准箭头"): "➡️ Standard Arrow",
    ("ArrowStyle", "─ 实线"): "─ Line",
    ("ArrowStyle", "▶️ 锥形箭头"): "▶️ Tapered Arrow",
    ("ArrowStyle", "➤ 鱼尾箭头"): "➤ Fishtail Arrow",
    ("ArrowStyle", "> V形箭头"): "> V-Shaped Arrow",
    ("ArrowStyle", "◆ 菱形箭头"): "◆ Diamond Arrow",

    # ── BaseSettingsPage ──
    ("BaseSettingsPage", "恢复默认值"): "Restore Defaults",
    ("BaseSettingsPage", "将本页所有设置恢复为默认值"): "Reset all settings on this page to their defaults",

    # ── CapturePage ──
    ("CapturePage", "截图"): "Capture",
    ("CapturePage", "手动选框"): "Selection Box",
    ("CapturePage", "十字线"): "Crosshair",
    ("CapturePage", "手柄"): "Handles",
    ("CapturePage", "手柄描边"): "Handle Outline",
    ("CapturePage", "智能框选"): "Smart Selection",
    ("CapturePage", "启用智能框选"): "Enable smart selection",
    ("CapturePage", "启用十字线"): "Enable crosshair",
    ("CapturePage", "窗口级"): "Window level",
    ("CapturePage", "子窗口级"): "Child window level",
    ("CapturePage", "控件元素级"): "UI element level",
    ("CapturePage", "框选级别:"): "Detection level:",
    ("CapturePage", "鼠标所在屏幕"): "Screen under mouse",
    ("CapturePage", "所有屏幕（拼接）"): "All screens (stitched)",
    ("CapturePage", "全屏截图范围:"): "Fullscreen capture scope:",
    ("CapturePage", "颜色:"): " Color:",
    ("CapturePage", "副色:"): " Secondary Color:",
    ("CapturePage", "宽度:"): " Width:",

    # ── CaptureService ──
    ("CaptureService", "保存截图"): "Save Screenshot",

    # ── CircleType ──
    ("CircleType", "空心圆（无填充）"): "Hollow circle (no fill)",
    ("CircleType", "实心填充圆"): "Filled circle",
    ("CircleType", "半透明填充圆"): "Semi-transparent circle",
    ("CircleType", "双圈圆"): "Double circle",
    ("CircleType", "虚线圆"): "Dashed circle",
    ("CircleType", "点线圆"): "Dotted circle",
    ("CircleType", "徽章圆（填充+白边）"): "Badge circle (fill + white border)",
    ("CircleType", "阴影圆"): "Shadowed circle",
    ("CircleType", "正6边形（无填充）"): "Hexagon (no fill)",
    ("CircleType", "正6边形（填充）"): "Hexagon (filled)",
    ("CircleType", "正12边形（无填充）"): "Dodecagon (no fill)",
    ("CircleType", "正12边形（填充）"): "Dodecagon (filled)",
    ("CircleType", "正10星形（无填充）"): "10-point star (no fill)",
    ("CircleType", "正10星形（填充）"): "10-point star (filled)",

    # ── ColorBlockButton / ColorSettingWidget ──
    ("ColorBlockButton", "选择颜色"): "Select Color",
    ("ColorSettingWidget", "颜色（点击弹出颜色选择器）"): "Color (click to open the color picker)",
    ("ColorSettingWidget", "选择颜色"): "Select Color",

    # ── ClipboardPage ──
    ("ClipboardPage", "剪贴板"): "Clipboard",
    ("ClipboardPage", "剪贴板记录"): "Clipboard History",
    ("ClipboardPage", "启用剪贴板记录"): "Enable clipboard history",
    ("ClipboardPage", "关闭后暂停记录剪贴板，已有记录仍可查看"): "When off, clipboard recording pauses; existing records remain viewable",
    ("ClipboardPage", "保存路径:"): "Save path:",
    ("ClipboardPage", "浏览..."): "Browse...",
    ("ClipboardPage", "选择剪贴板历史记录目录"): "Select clipboard history directory",
    ("ClipboardPage", "记录数量上限:"): "Max records:",
    ("ClipboardPage", "条"): "records",
    ("ClipboardPage", "超出上限的旧记录将自动删除"): "Old records beyond the limit will be automatically deleted",
    ("ClipboardPage", "清除剪贴板记录"): "Clear clipboard history",
    ("ClipboardPage", "确定要删除所有剪贴板记录吗？此操作不可撤销。"): "Are you sure you want to delete all clipboard history? This action cannot be undone.",
    ("ClipboardPage", "清除完成"): "Done",
    ("ClipboardPage", "剪贴板记录已清除。"): "Clipboard history has been cleared.",
    ("ClipboardPage", "清除失败"): "Failed",
    ("ClipboardPage", "无法删除历史记录文件，请检查目录权限。"): "Cannot delete history file. Please check directory permissions.",

    # ── ClipboardWindow ──
    ("ClipboardWindow", "剪贴板记录"): "Clipboard History",
    ("ClipboardWindow", "搜索剪贴板记录"): "Search clipboard history",
    ("ClipboardWindow", "暂无剪贴板记录"): "No clipboard history yet",
    ("ClipboardWindow", "没有匹配的记录"): "No matching records",

    # ── EditBarManager ──
    ("EditBarManager", "形状"): "Shape",
    ("EditBarManager", "箭头"): "Arrow",
    ("EditBarManager", "画笔"): "Pen",
    ("EditBarManager", "文字"): "Text",
    ("EditBarManager", "标记"): "Marker",
    ("EditBarManager", "马赛克"): "Mosaic",
    ("EditBarManager", "橡皮擦（点击标注删除）"): "Eraser (click an annotation to delete it)",
    ("EditBarManager", "放大镜取色"): "Magnifier Color Picker",
    ("EditBarManager", "撤销"): "Undo",
    ("EditBarManager", "重做"): "Redo",
    ("EditBarManager", "保存"): "Save",
    ("EditBarManager", "复制"): "Copy",
    ("EditBarManager", "贴图"): "Pin to Screen",
    ("EditBarManager", "OCR"): "OCR",
    ("EditBarManager", "关闭截图"): "Close Capture",

    # ── HotkeyPage ──
    ("HotkeyPage", "区域截图"): "Region capture",
    ("HotkeyPage", "全屏截图"): "Fullscreen capture",
    ("HotkeyPage", "OCR"): "OCR",
    ("HotkeyPage", "剪贴板记录"): "Clipboard History",
    ("HotkeyPage", "全局"): "Global",
    ("HotkeyPage", "截图"): "Capture",
    ("HotkeyPage", "编辑"): "Editing",
    ("HotkeyPage", "贴图"): "Pins",
    ("HotkeyPage", "其他"): "Other",
    ("HotkeyPage", "快捷键"): "Shortcuts",
    ("HotkeyPage", "未设置"): "Not set",
    ("HotkeyPage", "删除快捷键（恢复默认：滚轮直接缩放）"): "Clear shortcut (restores default: wheel zooms directly)",
    ("HotkeyPage", "删除该快捷键，使功能不生效"): "Clear this shortcut to disable the action",
    ("HotkeyPage", "+滚轮"): "+Wheel",
    ("HotkeyPage", "确认截图"): "Confirm capture",
    ("HotkeyPage", "取消 / 退出"): "Cancel / Exit",
    ("HotkeyPage", "取消当前截图或退出编辑"): "Cancel the current capture or exit editing",
    ("HotkeyPage", "关闭贴图"): "Close pin",
    ("HotkeyPage", "撤销"): "Undo",
    ("HotkeyPage", "重做"): "Redo",
    ("HotkeyPage", "复制"): "Copy",
    ("HotkeyPage", "保存"): "Save",
    ("HotkeyPage", "复制颜色 (HEX)"): "Copy color (HEX)",
    ("HotkeyPage", "复制颜色 (RGB)"): "Copy color (RGB)",
    ("HotkeyPage", "形状"): "Shape",
    ("HotkeyPage", "箭头"): "Arrow",
    ("HotkeyPage", "画笔"): "Pen",
    ("HotkeyPage", "文字"): "Text",
    ("HotkeyPage", "标记"): "Marker",
    ("HotkeyPage", "马赛克"): "Mosaic",
    ("HotkeyPage", "橡皮擦"): "Eraser",
    ("HotkeyPage", "放大镜"): "Magnifier",
    ("HotkeyPage", "编辑标注"): "Annotate",
    ("HotkeyPage", "保持置顶"): "Always on top",
    ("HotkeyPage", "窗口阴影"): "Window shadow",
    ("HotkeyPage", "透明度 (滚轮)"): "Opacity (wheel)",
    ("HotkeyPage", "缩放 (滚轮)"): "Zoom (wheel)",
    ("HotkeyPage", "高级热键（被占用时也生效）"): "Advanced hotkeys (work when occupied)",
    ("HotkeyPage", "勾选：注册全局热键，优先级高，即使被其他软件占用也能正常触发。\n不勾选：使用键盘监听模式，易受其他软件干扰，可能导致触发失败。"): "Selected: registers global hotkeys with high priority, so they still trigger even when another app uses the same key.\nClear: uses keyboard listening, which other apps may interfere with and cause the trigger to fail.",

    # ── MagnifierWidget ──
    ("MagnifierWidget", "{0}: 复制HEX   {1}: 复制RGB"): "{0}: Copy HEX   {1}: Copy RGB",
    ("MagnifierWidget", "已复制 {0}"): "Copied {0}",

    # ── MosaicStyle ──
    ("MosaicStyle", "原色"): "Original Color",
    ("MosaicStyle", "黑白"): "Grayscale",

    # ── NumberType ──
    ("NumberType", "阿拉伯数字 (0, 1, 2)"): "Arabic numerals (0, 1, 2)",
    ("NumberType", "中文小写 (零, 一, 二)"): "Chinese lowercase (一, 二, 三)",
    ("NumberType", "中文大写 (零, 壹, 贰)"): "Chinese uppercase (壹, 贰, 叁)",
    ("NumberType", "罗马数字 (N, I, II)"): "Roman numerals (N, I, II)",
    ("NumberType", "大写字母 (@, A, B)"): "Uppercase letters (A, B, C)",
    ("NumberType", "小写字母 (@, a, b)"): "Lowercase letters (a, b, c)",

    # ── NumericWidget ──
    ("NumericWidget", "{0}，滚轮调节（{1}-{2}，步长{3}）"): "{0}, mouse wheel to adjust ({1}-{2}, step {3})",

    # ── PenStyle ──
    ("PenStyle", "铅笔"): "Pencil",
    ("PenStyle", "记号笔"): "Highlighter",

    # ── PenWidthWidget ──
    ("PenWidthWidget", "笔画粗细，滚轮调节（1-100，步长1）"): "Stroke width, mouse wheel to adjust (1-100, step 1)",

    # ── PinContextMenu ──
    ("PinContextMenu", "复制"): "Copy",
    ("PinContextMenu", "保存"): "Save",
    ("PinContextMenu", "OCR识别"): "OCR",
    ("PinContextMenu", "编辑标注"): "Annotate",
    ("PinContextMenu", "保持置顶"): "Always on top",
    ("PinContextMenu", "窗口阴影"): "Window shadow",
    ("PinContextMenu", "缩放比例"): "Zoom",
    ("PinContextMenu", "旋转 / 翻转"): "Rotate / Flip",
    ("PinContextMenu", "向左旋转 90°"): "Rotate left 90°",
    ("PinContextMenu", "向右旋转 90°"): "Rotate right 90°",
    ("PinContextMenu", "水平翻转"): "Flip horizontal",
    ("PinContextMenu", "垂直翻转"): "Flip vertical",
    ("PinContextMenu", "透明度"): "Opacity",
    ("PinContextMenu", "{0}%  (不透明)"): "{0}%  (Opaque)",
    ("PinContextMenu", "{0}%  (最透明)"): "{0}%  (Most transparent)",
    ("PinContextMenu", "复制原始贴图"): "Copy original image",
    ("PinContextMenu", "保存原始贴图"): "Save original image",
    ("PinContextMenu", "关闭贴图"): "Close pin",

    # ── PinPage ──
    ("PinPage", "贴图"): "Pin",
    ("PinPage", "阴影聚焦颜色"): "Glow color (focused)",
    ("PinPage", "阴影未聚焦颜色"): "Glow color (unfocused)",
    ("PinPage", "显示缩放比例"): "Show scale",
    ("PinPage", "显示透明度"): "Show opacity",
    ("PinPage", "默认透明度:"): "Default opacity:",

    # ── HistoryPanel ──
    ("HistoryPanel", "识别历史"): "Recognition History",
    ("HistoryPanel", "暂无识别记录"): "No recognition history yet",

    # ── LeftPanel ──
    ("LeftPanel", "正在识别，请稍候…"): "Recognizing, please wait…",
    ("LeftPanel", "置顶"): "Always on top",
    ("LeftPanel", "截图识别"): "Capture & Recognize",
    ("LeftPanel", "最小化"): "Minimize",
    ("LeftPanel", "关闭"): "Close",
    ("LeftPanel", "复制"): "Copy",
    ("LeftPanel", "重新识别"): "Recognize again",
    ("LeftPanel", "模型选项"): "Model Options",
    ("LeftPanel", "暂无已下载模型"): "No downloaded models",
    ("LeftPanel", "公式预览"): "Formula Preview",
    ("LeftPanel", "历史"): "History",
    ("LeftPanel", "原图"): "Original Screenshot",
    ("LeftPanel", "翻译"): "Translate",
    ("LeftPanel", "耗时：--"): "Time: --",
    ("LeftPanel", "按行排版"): "Line by line",
    ("LeftPanel", "版式排版（多栏）"): "Keep layout (multi-column)",
    ("LeftPanel", "段落排版"): "By paragraph",
    ("LeftPanel", "原始结果"): "Original result",

    # ── OcrPage ──
    ("OcrPage", "OCR"): "OCR",
    ("OcrPage", "模型:"): "Model:",
    ("OcrPage", "使用方向识别模型"): "Use text direction classifier",
    ("OcrPage", "自动检测文字方向并旋转（0°/180°）"): "Auto-detect text direction and rotate (0°/180°)",
    ("OcrPage", "引擎"): "Engine",
    ("OcrPage", "推理模式:"): "Inference mode:",
    ("OcrPage", "进程内（常驻模型，识别快）"): "In-process (resident model, fast)",
    ("OcrPage", "子进程（识别后释放内存）"): "Subprocess (frees memory after recognition)",
    ("OcrPage", "进程内：模型常驻内存，首次识别后每次识别都很快；子进程：每次识别单独起进程，结束后释放全部内存（每次略慢）"):
        "In-process: the model stays in memory and every recognition after the first is fast; Subprocess: each recognition runs in its own process and frees all memory when done (slightly slower)",
    ("OcrPage", "OCR 手动框选的边框颜色"): "Border color of the manual OCR selection",
    ("OcrPage", "OCR 手动框选的边框宽度"): "Border width of the manual OCR selection",
    ("OcrPage", "文本框阈值:"): "Text score threshold:",
    ("OcrPage", "低于此分数的文本框将被过滤"): "Text boxes below this score will be filtered out",
    ("OcrPage", "推理线程数:"): "Inference threads:",
    ("OcrPage", "推理并行线程数"): "Number of parallel inference threads",
    ("OcrPage", "自动"): "Auto",
    ("OcrPage", "OCR模型"): "OCR Model",
    ("OcrPage", "历史记录"): "History",
    ("OcrPage", "保存路径:"): "Save path:",
    ("OcrPage", "浏览..."): "Browse...",
    ("OcrPage", "选择OCR历史记录目录"): "Select OCR history directory",
    ("OcrPage", "保存数量:"): "Max records:",
    ("OcrPage", "条"): "records",
    ("OcrPage", "超出上限的旧记录将自动删除"): "Old records beyond the limit will be automatically deleted",
    ("OcrPage", "清除所有历史记录"): "Clear all history",
    ("OcrPage", "清除历史记录"): "Clear History",
    ("OcrPage", "确定要删除所有OCR识别历史记录吗？此操作不可撤销。"): "Are you sure you want to delete all OCR history? This action cannot be undone.",
    ("OcrPage", "清除完成"): "Done",
    ("OcrPage", "OCR历史记录已清除。"): "OCR history has been cleared.",
    ("OcrPage", "清除失败"): "Failed",
    ("OcrPage", "无法删除历史记录文件，请检查目录权限。"): "Cannot delete history file. Please check directory permissions.",
    ("OcrPage", "深色截图自动转换"): "Auto-convert dark screenshots",
    ("OcrPage", "识别前自动检测深色主题截图并转换为浅色，提高深色界面识别率"): "Detect dark-theme screenshots and convert them to light before recognition, improving accuracy on dark UIs",
    ("OcrPage", "框选样式"): "Selection Style",
    ("OcrPage", "选框颜色:"): "Box color:",
    ("OcrPage", "选框宽度:"): "Box width:",
    ("OcrPage", "启用智能选框"): "Enable smart box selection",
    ("OcrPage", "启用放大镜"): "Enable magnifier",
    ("OcrPage", "框选时显示放大镜辅助精确选择（默认关闭）"): "Show a magnifier to assist precise selection (off by default)",
    ("OcrPage", "OCR手动框选的边框颜色"): "Border color of the manual OCR selection box",
    ("OcrPage", "OCR手动框选的边框宽度"): "Border width of the manual OCR selection box",
    ("OcrPage", "框选时悬停自动高亮窗口/控件，单击即可选中（默认关闭）"): "Highlight the window/control under the cursor while selecting; click to select it (off by default)",

    # ── OcrToolWindow ──
    ("OcrToolWindow", "OCR"): "OCR",
    ("OcrToolWindow", "取消置顶"): "Unpin",
    ("OcrToolWindow", "置顶"): "Always on top",
    ("OcrToolWindow", "耗时：--"): "Time: --",
    ("OcrToolWindow", "正在识别，请稍候…"): "Recognizing, please wait…",
    ("OcrToolWindow", "耗时：{0}s"): "Time: {0}s",
    ("OcrToolWindow", "未识别到文字"): "No text detected",
    ("OcrToolWindow", "识别失败：{0}"): "Recognition failed: {0}",
    ("OcrToolWindow", "已复制"): "Copied",
    ("OcrToolWindow", "没有可复制的内容"): "Nothing to copy",
    ("OcrToolWindow", "{0}行 {1}字符"): "{0} lines, {1} characters",

    # ── ScreenshotPanel ──
    ("ScreenshotPanel", "原始截图"): "Original Screenshot",
    ("ScreenshotPanel", "保存原图"): "Save Screenshot",
    ("ScreenshotPanel", "保存为 PNG"): "Save as PNG",
    ("ScreenshotPanel", "保存为 JPG"): "Save as JPG",
    ("ScreenshotPanel", "保存失败：{0}"): "Save failed: {0}",

    # ── LatexPanel ──
    ("LatexPanel", "公式预览"): "Formula Preview",
    ("LatexPanel", "暂无可预览的公式"): "No formula to preview",
    ("LatexPanel", "公式解析失败，请检查 LaTeX 语法"):
        "Failed to parse formula; check the LaTeX syntax",
    ("LatexPanel", "保存公式"): "Save Formula",
    ("LatexPanel", "保存为 SVG"): "Save as SVG",
    ("LatexPanel", "保存为 PNG"): "Save as PNG",
    ("LatexPanel", "保存失败：{0}"): "Save failed: {0}",

    # ── TranslationPanel ──
    ("TranslationPanel", "自动检测"): "Detect language",
    ("TranslationPanel", "简体中文"): "Chinese (Simplified)",
    ("TranslationPanel", "英语"): "English",
    ("TranslationPanel", "交换语言"): "Swap languages",
    ("TranslationPanel", "翻译"): "Translate",
    ("TranslationPanel", "译文"): "Translation",
    ("TranslationPanel", "没有可翻译的内容"): "Nothing to translate",
    ("TranslationPanel", "正在翻译，请稍候…"): "Translating, please wait…",
    ("TranslationPanel", "翻译失败：{0}"): "Translation failed: {0}",
    ("TranslationPanel", "尚未配置翻译服务，请在「设置 → 翻译」中添加"):
        "No translation service configured. Add one in Settings → Translate.",
    ("TranslationPanel", "所有翻译服务已停用，请在「设置 → 翻译」中启用"):
        "All translation services are disabled. Enable them in Settings → Translate.",

    # ── TranslatePage ──
    ("TranslatePage", "翻译"): "Translate",
    ("TranslatePage", "打开即翻译"): "Auto-translate on open",
    ("TranslatePage", "打开翻译面板时自动开始翻译；未勾选时需手动点击「翻译」"):
        "Translate automatically when the panel opens; "
        "otherwise click Translate manually",
    ("TranslatePage", "目标语言:"): "Target Language:",
    ("TranslatePage", "启用"): "Enabled",
    ("TranslatePage", "模型配置"): "Model Profiles",
    ("TranslatePage", "翻译时将仅请求已启用的服务；点击「添加」新增服务配置。"):
        "Only enabled services are requested; click Add to add one.",
    ("TranslatePage", "尚未添加翻译服务，点击「添加」新增"):
        "No translation service yet. Click Add to create one.",
    ("TranslatePage", "添加"): "Add",
    ("TranslatePage", "编辑"): "Edit",
    ("TranslatePage", "删除"): "Delete",
    ("TranslatePage", "删除翻译服务"): "Delete Translation Service",
    ("TranslatePage", "确定删除「{0}」吗？"): "Delete \"{0}\"?",
    ("TranslatePage", "支持 OpenAI 兼容接口（API 地址 / API Key / 模型名称）；「编辑 / 删除」作用于当前选中的服务。"):
        "OpenAI-compatible APIs (API URL / API Key / model name); Edit / Delete apply to the selected service.",

    # ── TranslateProviderDialog ──
    ("TranslateProviderDialog", "添加翻译服务"): "Add Translation Service",
    ("TranslateProviderDialog", "编辑翻译服务"): "Edit Translation Service",
    ("TranslateProviderDialog", "提供商"): "Provider",
    ("TranslateProviderDialog", "自定义OpenAI接口"): "Custom OpenAI API",
    ("TranslateProviderDialog", "名称"): "Name",
    ("TranslateProviderDialog", "连接配置"): "Connection",
    ("TranslateProviderDialog", "请求参数"): "Request Parameters",
    ("TranslateProviderDialog", "API 地址"): "API URL",
    ("TranslateProviderDialog", "API Key"): "API Key",
    ("TranslateProviderDialog", "模型名称"): "Model Name",
    ("TranslateProviderDialog", "超时时间"): "Timeout",
    ("TranslateProviderDialog", "关闭思考"): "Disable Thinking",
    ("TranslateProviderDialog", "不同模型关闭思考的参数不同：勾选后请求会同时附带thinking=disabled 与 enable_thinking=false 两种字段"):
        "Models disable thinking via different parameters: when checked, "
        "the request carries both thinking=disabled and enable_thinking=false",
    ("TranslateProviderDialog", "超时时间:"): "Timeout:",
    ("TranslateProviderDialog", "秒"): "s",
    ("TranslateProviderDialog", "单次翻译请求的最长等待时间"):
        "Maximum wait time for each translation request",
    ("TranslateProviderDialog", "例如：http://127.0.0.1:8001/v1"):
        "e.g. http://127.0.0.1:8001/v1",
    ("TranslateProviderDialog", "例如：qwen3.5-4b"): "e.g. qwen3.5-4b",
    ("TranslateProviderDialog", "本地服务可留空或填任意值"):
        "Can be empty or arbitrary for local servers",
    ("TranslateProviderDialog", "取消"): "Cancel",
    ("TranslateProviderDialog", "确定"): "OK",
    ("TranslateProviderDialog", "提示"): "Notice",
    ("TranslateProviderDialog", "请输入有效的 API 地址，例如 http://127.0.0.1:8001/v1"):
        "Enter a valid API URL, e.g. http://127.0.0.1:8001/v1",
    ("TranslateProviderDialog", "模型名称不能为空"): "Model name cannot be empty",

    # ── PinWindow ──
    ("PinWindow", "保持置顶: 开"): "Always on top: On",
    ("PinWindow", "保持置顶: 关"): "Always on top: Off",
    ("PinWindow", "阴影: 开"): "Shadow: On",
    ("PinWindow", "阴影: 关"): "Shadow: Off",
    ("PinWindow", "透明度: {0}%"): "Opacity: {0}%",
    ("PinWindow", "标记大小: {0}"): "Marker size: {0}",
    ("PinWindow", "粗细: {0}"): "Stroke width: {0}",
    ("PinWindow", "旋转 {0}{1}°"): "Rotated {0}{1}°",
    ("PinWindow", "水平翻转"): "Flipped horizontally",
    ("PinWindow", "垂直翻转"): "Flipped vertically",
    ("PinWindow", "保存贴图"): "Save Pin",

    # ── SavePage ──
    ("SavePage", "保存"): "Save",
    ("SavePage", "浏览..."): "Browse...",
    ("SavePage", "默认路径:"): "Default path:",
    ("SavePage", "默认格式:"): "Default format:",
    ("SavePage", "文件名格式:"): "Filename template:",
    ("SavePage", "预览名称将显示在这里"): "Preview will appear here",
    ("SavePage", "预览:"): "Preview:",
    ("SavePage", "规则说明:"): "Rules:",
    ("SavePage", "查看"): "View",
    ("SavePage", "自动保存"): "Auto save",
    ("SavePage", "按数量"): "By count",
    ("SavePage", "按天数"): "By days",
    ("SavePage", "自动保存方式:"): "Auto-save policy:",
    ("SavePage", "张"): "items",
    ("SavePage", "自动保存数量:"): "Auto-save limit:",
    ("SavePage", "天"): "days",
    ("SavePage", "自动保存天数:"): "Auto-save retention:",
    ("SavePage", "自动保存目录:"): "Auto-save folder:",
    ("SavePage", "选择保存目录"): "Select Save Folder",
    ("SavePage", "选择自动保存目录"): "Select Auto-Save Folder",

    # ── SaveRulesDialog（保存页「查看」变量规则弹窗） ──
    ("SaveRulesDialog", "规则说明"): "Rules",
    ("SaveRulesDialog", "关闭"): "Close",
    ("SaveRulesDialog", "$...$ 块内支持以下变量："): "Supported inside $...$ blocks:",
    ("SaveRulesDialog", "例如："): "Example: ",
    ("SaveRulesDialog", "年，月，日，时，分，秒，微秒"): "year, month, day, hour, minute, second, microsecond",
    ("SaveRulesDialog", "图片宽度（像素）"): "Image width (pixels)",
    ("SaveRulesDialog", "图片高度（像素）"): "Image height (pixels)",
    ("SaveRulesDialog", "操作系统名称"): "Operating system name",
    ("SaveRulesDialog", "当前用户名"): "Current user name",
    ("SaveRulesDialog", "随机 uuid 字符串"): "Random UUID string",
    ("SaveRulesDialog", "时间戳（秒）"): "Unix timestamp (seconds)",
    ("SaveRulesDialog", "时间戳（毫秒）"): "Unix timestamp (milliseconds)",

    # ── SelectionRenderer ──
    ("SelectionRenderer", "拖动鼠标框选截图区域\n ESC 取消"): "Drag to select a capture area\n ESC to cancel",
    ("SelectionRenderer", "Enter/双击: 确认  |  ESC: 取消"): "Enter/double-click: confirm  |  ESC: cancel",
    ("SelectionRenderer", "单击选中该窗口"): "Click to select this window",

    # ── ServiceCard ──
    ("ServiceCard", "写入到聚焦的输入框"): "Write to focused input box",
    ("ServiceCard", "复制"): "Copy",
    ("ServiceCard", "删除"): "Delete",

    # ── SizeBadgeWidget ──
    ("SizeBadgeWidget", "宽度（像素），滚轮微调，Shift 加速"): "Width (px), scroll to adjust, Shift to accelerate",
    ("SizeBadgeWidget", "高度（像素），滚轮微调，Shift 加速"): "Height (px), scroll to adjust, Shift to accelerate",
    ("SizeBadgeWidget", "编辑选区尺寸（像素）：键入后 Enter，滚轮微调"): "Edit selection size (px): type and press Enter, scroll to fine-tune",

    # ── SettingsDialog ──
    ("SettingsDialog", "PixOCR - 设置"): "PixOCR - Settings",
    ("SettingsDialog", "关闭"): "Close",
    ("SettingsDialog", "系统"): "System",
    ("SettingsDialog", "快捷键"): "Shortcuts",
    ("SettingsDialog", "保存"): "Save",
    ("SettingsDialog", "截图"): "Capture",
    ("SettingsDialog", "贴图"): "Pin",
    ("SettingsDialog", "OCR"): "OCR",
    ("SettingsDialog", "OCR模型"): "OCR Models",
    ("SettingsDialog", "翻译"): "Translate",
    ("SettingsDialog", "剪贴板"): "Clipboard",

    # ── ShapeStyle ──
    ("ShapeStyle", "矩形"): "Rectangle",
    ("ShapeStyle", "圆形"): "Ellipse",
    ("ShapeStyle", "三角形"): "Triangle",
    ("ShapeStyle", "菱形"): "Diamond",

    # ── SystemPage ──
    ("SystemPage", "自动（跟随系统）"): "Auto (Follow System)",
    ("SystemPage", "浅色"): "Light",
    ("SystemPage", "深色"): "Dark",
    ("SystemPage", "系统"): "System",
    ("SystemPage", "切换后立即生效"): "Takes effect immediately",
    ("SystemPage", "界面语言:"): "Language:",
    ("SystemPage", "界面主题:"): "Theme:",
    ("SystemPage", "开机自动启动"): "Run at startup",
    ("SystemPage", "关于"): "About",
    ("SystemPage", "桌面OCR工具，支持截图、贴图与翻译"): "Desktop OCR tool with screenshot, pin & translation",
    ("SystemPage", "版本号:"): "Version:",
    ("SystemPage", "开源地址:"): "Repository:",
    ("SystemPage", "开源协议:"): "License:",
    ("SystemPage", "在浏览器中打开项目主页"): "Open project home page in browser",
    ("SystemPage", "在浏览器中打开 Issue 页面"): "Open the issues page in browser",
    ("SystemPage", "如果遇到问题，请到 GitHub 提交 issue 反馈。"): "Hit a problem? Please open an issue on GitHub.",
    ("SystemPage", "如果有帮助，欢迎到 GitHub 仓库给个 Star！"): "Finding it useful? A star on the GitHub repo would be appreciated!",

    # ── TextAnnotationManager ──
    ("TextAnnotationManager", "文字粗细：粗（点击切换为细）"): "Text stroke: bold (click for regular)",
    ("TextAnnotationManager", "文字粗细：细（点击切换为粗）"): "Text stroke: regular (click for bold)",
    ("TextAnnotationManager", "文字样式：斜体（点击切换为正体）"): "Text style: italic (click for upright)",
    ("TextAnnotationManager", "文字样式：正体（点击切换为斜体）"): "Text style: upright (click for italic)",

    # ── EditToolSettingsBar ──
    ("EditToolSettingsBar", "形状样式"): "Shape Style",
    ("EditToolSettingsBar", "填充"): "Fill",
    ("EditToolSettingsBar", "勾选后形状为实心填充"): "When checked, shapes are drawn filled",
    ("EditToolSettingsBar", "形状填充：开（实心）"): "Shape fill: on (solid)",
    ("EditToolSettingsBar", "形状填充：关（空心）"): "Shape fill: off (hollow)",
    ("EditToolSettingsBar", "圆角"): "Corner",
    ("EditToolSettingsBar", "圆角大小"): "Corner radius",
    ("EditToolSettingsBar", "马赛克块大小"): "Mosaic block size",
    ("EditToolSettingsBar", "圆圈半径"): "Circle radius",
    ("EditToolSettingsBar", "起始数字"): "Start number",
    ("EditToolSettingsBar", "圆圈描边粗细"): "Circle stroke width",
    ("EditToolSettingsBar", "数字与圆圈内距"): "Digit-to-circle padding",
    ("EditToolSettingsBar", "箭头类型"): "Arrow Type",
    ("EditToolSettingsBar", "画笔类型"): "Pen Type",
    ("EditToolSettingsBar", "马赛克样式"): "Mosaic Style",
    ("EditToolSettingsBar", "大小"): "Size",
    ("EditToolSettingsBar", "文字字体"): "Font",
    ("EditToolSettingsBar", "文字大小"): "Font Size",
    ("EditToolSettingsBar", "当前编号"): "Current number",
    ("EditToolSettingsBar", "起始"): "Start",
    ("EditToolSettingsBar", "圆圈样式"): "Circle Style",
    ("EditToolSettingsBar", "数字类型"): "Number Type",
    ("EditToolSettingsBar", "数字字体"): "Number Font",
    ("EditToolSettingsBar", "数字粗体（点击切换）"): "Bold numbers (click to toggle)",
    ("EditToolSettingsBar", "数字粗体（点击切换为正）"): "Bold numbers (click for regular)",
    ("EditToolSettingsBar", "数字斜体（点击切换）"): "Italic numbers (click to toggle)",
    ("EditToolSettingsBar", "数字斜体（点击切换为正）"): "Italic numbers (click for upright)",
    ("EditToolSettingsBar", "半径"): "Radius",
    ("EditToolSettingsBar", "描边"): "Stroke",
    ("EditToolSettingsBar", "内距"): "Padding",
    ("EditToolSettingsBar", "填充色（点击弹出颜色选择器）"): "Fill color (click to open the color picker)",
    ("EditToolSettingsBar", "圆边"): "Border",
    ("EditToolSettingsBar", "圆边色（点击弹出颜色选择器）"): "Border color (click to open the color picker)",
    ("EditToolSettingsBar", "数字"): "Number",
    ("EditToolSettingsBar", "数字色（点击弹出颜色选择器）"): "Number color (click to open the color picker)",
    ("EditToolSettingsBar", "圆圈样式：{0}"): "Circle style: {0}",
    ("EditToolSettingsBar", "数字类型：{0}"): "Number type: {0}",
    ("EditToolSettingsBar", "清空全部标注（Ctrl+Z 可撤销）"): "Clear all annotations (Ctrl+Z to undo)",

    # ── MagnifierSettingsBar ──
    ("MagnifierSettingsBar", "全屏"): "Full screen",
    ("MagnifierSettingsBar", "勾选后放大镜跟随鼠标放大整个屏幕；取消勾选则仅放大贴图内容"): "When checked, the magnifier follows the mouse across the entire screen; when unchecked, only the pin content is magnified",
    ("MagnifierSettingsBar", "放大镜范围：全屏"): "Magnifier range: full screen",
    ("MagnifierSettingsBar", "放大镜范围：仅贴图"): "Magnifier range: pin content only",

    # ── MessageDialog ──
    ("MessageDialog", "确定"): "OK",
    ("MessageDialog", "取消"): "Cancel",
    ("MessageDialog", "复制"): "Copy",
    ("MessageDialog", "已复制"): "Copied",

    # ── ModelCard ──
    ("ModelCard", "下载"): "Download",
    ("ModelCard", "下载中…"): "Downloading…",
    ("ModelCard", "下载中 {0}/{1}"): "Downloading {0}/{1}",
    ("ModelCard", "使用中"): "In Use",
    ("ModelCard", "已下载"): "Downloaded",
    ("ModelCard", "未下载"): "Not Downloaded",
    ("ModelCard", "删除"): "Delete",
    ("ModelCard", "模型信息"): "Model Info",
    ("ModelCard", "查看模型详细信息"): "View detailed model information",
    ("ModelCard", "支持语言："): "Languages: ",
    ("ModelCard", "开源日期："): "Released: ",

    # ── ModelInfoDialog ──
    ("ModelInfoDialog", "模型信息"): "Model Info",
    ("ModelInfoDialog", "关闭"): "Close",
    ("ModelInfoDialog", "使用中"): "In Use",
    ("ModelInfoDialog", "已下载"): "Downloaded",
    ("ModelInfoDialog", "未下载"): "Not Downloaded",
    ("ModelInfoDialog", "基本信息"): "Basic Information",
    ("ModelInfoDialog", "家族"): "Family",
    ("ModelInfoDialog", "类型"): "Type",
    ("ModelInfoDialog", "模型大小"): "Size",
    ("ModelInfoDialog", "模型文件"): "Files",
    ("ModelInfoDialog", "{0} 个文件"): "{0} file(s)",
    ("ModelInfoDialog", "原始作者"): "Original Author",
    ("ModelInfoDialog", "原始作者国家"): "Original Author Country",
    ("ModelInfoDialog", "原始开源日期"): "Original Release Date",
    ("ModelInfoDialog", "当前作者"): "Current Author",
    ("ModelInfoDialog", "当前作者国家"): "Current Author Country",
    ("ModelInfoDialog", "当前开源日期"): "Current Release Date",
    ("ModelInfoDialog", "支持语言"): "Supported Languages",
    ("ModelInfoDialog", "许可与能力"): "License & Capabilities",
    ("ModelInfoDialog", "许可证"): "License",
    ("ModelInfoDialog", "商用许可"): "Commercial Use",
    ("ModelInfoDialog", "能力"): "Capabilities",
    ("ModelInfoDialog", "来源仓库"): "Source Repositories",
    ("ModelInfoDialog", "公式识别"): "Formula Recognition",
    ("ModelInfoDialog", "文本识别"): "Text Recognition",
    ("ModelInfoDialog", "允许商用"): "Commercial use allowed",
    ("ModelInfoDialog", "不允许商用"): "Commercial use not allowed",
    ("ModelInfoDialog", "限制商用"): "Commercial use restricted",
    ("ModelInfoDialog", "未知"): "Unknown",
    ("ModelInfoDialog", "文字检测"): "Text Detection",
    ("ModelInfoDialog", "文字识别"): "Text Recognition",
    ("ModelInfoDialog", "角度分类"): "Angle Classification",

    # ── OcrModelPage ──
    ("OcrModelPage", "OCR模型"): "OCR Models",
    ("OcrModelPage", "模型目录:"): "Model folder:",
    ("OcrModelPage", "浏览..."): "Browse...",
    ("OcrModelPage", "选择模型目录"): "Select Model Folder",
    ("OcrModelPage", "修改模型目录"): "Change Model Folder",
    ("OcrModelPage", "是否将当前模型文件复制到新路径？"): "Copy the current model files to the new folder?",
    ("OcrModelPage", "当前目录：{0}\n新目录：{1}"): "Current folder: {0}\nNew folder: {1}",
    ("OcrModelPage", "正在复制模型文件…"): "Copying model files…",
    ("OcrModelPage", "正在复制模型文件…（{0}/{1}）"): "Copying model files… ({0}/{1})",
    ("OcrModelPage", "复制失败"): "Copy Failed",
    ("OcrModelPage", "模型文件复制失败：\n{0}"): "Failed to copy model files:\n{0}",
    ("OcrModelPage", "全部模型"): "All Models",
    ("OcrModelPage", "PaddleOCR（中/英/多语言）"): "PaddleOCR (Chinese/English/Multilingual)",
    ("OcrModelPage", "DuGuang（中英文）"): "DuGuang (Chinese & English)",
    ("OcrModelPage", "Indra（多语言）"): "Indra (Multilingual)",
    ("OcrModelPage", "Pix2Text（公式）"): "Pix2Text (Formulas)",
    ("OcrModelPage", "LaTeX 公式"): "LaTeX Formulas",
    ("OcrModelPage", "Anaksor（高棉语）"): "Anaksor (Khmer)",
    ("OcrModelPage", "OpenThai（泰语）"): "OpenThai (Thai)",
    ("OcrModelPage", "按模型家族过滤卡片列表"): "Filter the model cards by family",
    ("OcrModelPage", "按支持语言过滤卡片列表"): "Filter the model cards by supported language",
    ("OcrModelPage", "全部语言"): "All Languages",
    ("OcrModelPage", "已下载"): "Downloaded",
    ("OcrModelPage", "删除模型"): "Delete Model",
    ("OcrModelPage", "确定删除模型 {0} 吗？删除后需重新下载才能使用。"): "Delete model {0}? You will need to download it again to use it.",
    ("OcrModelPage", "该模型正在使用中，删除后将回退到其他已下载模型。"): "This model is currently in use; after deletion the default falls back to another downloaded model.",
    ("OcrModelPage", "删除失败"): "Delete Failed",
    ("OcrModelPage", "模型 {0} 删除失败：\n{1}"): "Failed to delete model {0}:\n{1}",
    ("OcrModelPage", "模型清单加载失败：{0}"): "Failed to load the model list: {0}",
    ("OcrModelPage", "没有符合条件的模型"): "No models match the filter",
    ("OcrModelPage", "还没有已下载的模型，点击卡片上的「下载」获取"): "No models downloaded yet. Click \"Download\" on a card to get one",
    ("OcrModelPage", "下载失败"): "Download Failed",
    ("OcrModelPage", "模型 {0} 下载失败："): "Failed to download model {0}:",
    ("OcrModelPage", "请检查网络后重试，或手动下载文件放置到 {0}"): "Check your network connection and try again, or download the files manually to {0}",
    ("OcrModelPage", "失败日志:"): "Failure log:",

    # ── TrayIcon ──
    ("TrayIcon", "PixOCR - 桌面OCR工具"): "PixOCR - Desktop OCR Tool",
    ("TrayIcon", "PixOCR - 桌面OCR工具 ({0} 识别)"): "PixOCR - Desktop OCR Tool ({0} to recognize)",
    ("TrayIcon", "区域截图"): "Region Capture",
    ("TrayIcon", "全屏截图"): "Fullscreen Capture",
    ("TrayIcon", "OCR"): "OCR",
    ("TrayIcon", "剪贴板记录"): "Clipboard History",
    ("TrayIcon", "禁用快捷键"): "Disable Shortcuts",
    ("TrayIcon", "截图保存目录"): "Screenshot Folder",
    ("TrayIcon", "设置"): "Settings",
    ("TrayIcon", "退出"): "Quit",
    ("TrayIcon", "未设置"): "Not set",
}


def fill(ts_path: pathlib.Path, lang: str, identity: bool) -> None:
    tree = ET.parse(ts_path)
    root = tree.getroot()
    root.set("language", lang)
    missing = []
    for ctx in root.iter("context"):
        ctx_name = ctx.find("name").text
        for msg in ctx.iter("message"):
            src = msg.find("source").text or ""
            key = (ctx_name, src)
            if identity:
                text = src
            elif key in TRANSLATIONS:
                text = TRANSLATIONS[key]
            else:
                missing.append(key)
                continue
            tr = msg.find("translation")
            tr.attrib.pop("type", None)
            tr.text = text
    tree.write(ts_path, encoding="utf-8", xml_declaration=True)
    # ET 会写成单行 <?xml version='1.0' encoding='utf-8'?>，lrelease 可正常解析
    return missing


def main():
    en_missing = fill(ROOT / "en_US.ts", "en_US", identity=False)
    fill(ROOT / "zh_CN.ts", "zh_CN", identity=True)
    if en_missing:
        print("[WARN] 缺少译文的条目：")
        for k in en_missing:
            print("  ", k)
        sys.exit(1)
    print("OK：已填充 en_US.ts / zh_CN.ts")


if __name__ == "__main__":
    main()
