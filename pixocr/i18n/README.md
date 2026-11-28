# 国际化（i18n）操作步骤

源语言为简体中文：代码内直接写 `self.tr("中文")`，上下文为所在类名。
新增/修改文案后按以下步骤操作：

1. 运行 lupdate 扫描源码，更新 `.ts`：

   ```
   "xxx\python.exe" pixocr/i18n/run_lupdate.py
   ```
2. 在 `pixocr/i18n/fill_ts.py` 的 `TRANSLATIONS` 字典中补英文译文，键为 `(类名, 中文源文)`：

   ```python
   ("TrayIcon", "截图保存目录"): "Screenshot Folder",
   ```
3. 填充译文（有遗漏会报错列出，补齐后重跑）：

   ```
   "xxx\python.exe" pixocr/i18n/fill_ts.py
   ```
4. 编译 `.qm`（`.qm` 被 gitignore，换机后需重新编译）：

   ```
   "xxx\Scripts\pyside6-lrelease.exe" pixocr/i18n/zh_CN.ts pixocr/i18n/en_US.ts
   ```

## 常见坑

- **lupdate 提取不到某条文案**（表现为切换语言后该处仍是中文）：
  `tr()` / `QT_TRANSLATE_NOOP()` 的字符串参数**不要写成 `("..." "...")` 带外层括号的多行隐式拼接**，
  pyside6-lupdate 会跳过它。要么去掉外层括号直接拼接，要么写成单个字符串字面量。
  排查方法：在 `.ts` 里搜源文关键词，搜不到即未被提取。
