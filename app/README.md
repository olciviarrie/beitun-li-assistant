---
title: Beitun Li Assistant
sdk: gradio
sdk_version: 6.34.0
app_file: app.py
pinned: false
---

# 北屯區里民服務小幫手

生成式 AI 應用課程期末專案。兩個分頁：

- 回覆助手（給承辦人）：產生回覆草稿，並顯示分類、檢索到的規定與檢查結果。
- 自動客服（給里民）：直接對話，小幫手只說明可以找哪個單位、怎麼辦理，不代為通報或處理。

需要在 Space 的 Settings → Variables and secrets 新增 Secret：`GEMINI_API_KEY`。

程式與資料：https://github.com/olciviarrie/beitun-li-assistant
