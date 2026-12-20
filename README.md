# 北屯區里民服務回覆系統

生成式 AI 應用課程期末專案。里民傳訊息給里辦公處，系統先判斷問題類型、合不合理和對方情緒，再從臺中市與北屯區公所的公開規定中找出相關條文，產生回覆：合理的問題耐心回答並引用規定，荒謬的要求用不帶髒字的方式委婉回應。

## 資料夾結構

```
data/raw/             原始公開文件（PDF、DOC）
data/text/            從原始文件抽出的文字
data/chunks_fixed.csv 切段結果（人工校對版，修改段落請改這份）
data/chunks.jsonl     RAG 使用的段落資料，由 chunks_fixed.csv 轉出
build_chunks.py       從原始文字產生切段初稿（data/chunks_draft.jsonl）
csv_to_jsonl.py       把校對後的 CSV 轉成 chunks.jsonl
testset.csv           測試題（荒謬、灰色、合理三類）
notebooks/            Colab notebook（01_retrieval：檢索；02_reply：分類、產生回覆、評估）
prompts/fewshot.json  回覆範例（荒謬、灰色、合理三類，各附自動模式與草稿模式兩種版本）
embeddings/           算好的段落向量，notebook 會直接載入
results/              測試結果（reply_results_v1.csv：第一版 prompt）
app/                  部署在 Hugging Face Spaces 的 LINE 機器人與網頁聊天
                      pipeline.py 由 build_app_pipeline.py 從 notebook 02 產生；conversation.py 處理多輪對話；line_bot.py 接收 LINE 訊息
```

## 資料處理流程

1. `build_chunks.py`：規定類文件依「一、二、三」條次切段；條列式宣導資料依項次切段；表格或網頁文章只擷取與里民詢問相關的段落。
2. 人工對照原始文件校對，修正後存成 `data/chunks_fixed.csv`。
3. `csv_to_jsonl.py`：轉成 `data/chunks.jsonl`，每段附來源名稱、網址與資料日期。
4. 公寓大廈管理條例、鄉鎮市調解條例只收和里民詢問有關的條文（條號列在 `build_chunks.py` 的 `LAW_PICKS`）。
5. 「1999 派工服務 23 大類」拆成每類一段。第一輪檢索測試發現，23 類放在同一段時，流浪狗、紅綠燈這類單一問題找不到它。

## 資料來源

| 文件 | 資料日期 | 網址 |
| --- | --- | --- |
| 臺中市里鄰組織及里鄰長服務要點 | 民國108年12月19日修正 | https://www.civil.taichung.gov.tw/media/1053685/臺中市里鄰組織及里鄰長服務要點1081219.pdf |
| 臺中市里幹事服勤及工作考核要點 | 民國105年8月25日修訂 | https://www.civil.taichung.gov.tw/media/16841/new-taichung-sy-public-attachment-1001d-68269312879.doc |
| 臺中市各區里活動中心使用管理要點 | 民國113年2月1日修正 | https://law.taichung.gov.tw/LawContent.aspx?id=GL000382 |
| 臺中市里活動中心E化資訊網：借用程序 | 2026年12月10日擷取 | https://acenter.taichung.gov.tw/list/rental |
| 臺中市北屯區里活動中心使用收費標準明細表 | 2026年12月10日擷取 | https://www.beitun.taichung.gov.tw/media/1253540/2_臺中市北屯區里活動中心使用收費標準明細表.pdf |
| 臺中市噪音管制區內禁止從事妨礙安寧行為之時間、地區或場所 | 民國115年1月16日公告修正 | https://www.epb.taichung.gov.tw/2829460/post |
| 道路交通管理處罰條例（第7-1、55、56條） | 民國115年8月17日修正 | https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=K0040012 |
| 公寓大廈管理條例（第6、10、16、36、47條） | 民國111年5月11日修正 | https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070118 |
| 鄉鎮市調解條例（第1、10、11、13、15、19、20、22、23、27、30、35條） | 民國112年1月13日修正 | https://mojlaw.moj.gov.tw/LawContent.aspx?LSID=FL010107 |
| 臺中垃圾清運大車隊即時查詢系統網站及APP（環保局） | 民國109年 | https://www.ethics.taichung.gov.tw/media/673689/0202_環保局_臺中垃圾清運大車隊即時查詢系統網站及app.pdf |
| 1999臺中市民一碼通統計概況分析（111年度） | 民國112年8月 | https://www.rdec.taichung.gov.tw/media/1000892/臺中市政府研究發展考核委員會1999臺中市民一碼通統計概況分析-111年度.pdf |
| 北屯區公所低收入戶就學交通補助線上申請系統（含111年社會課宣導事項） | 民國111年 | https://www.ethics.taichung.gov.tw/media/871637/03_北屯區公所_低收入戶就學交通補助線上申請系統.pdf |
| 臺中市北屯區公所115年度工作計畫 | 民國114年12月編印 | https://www.beitun.taichung.gov.tw/media/1309904/臺中市北屯區公所115年工作計畫.pdf |
| 發現台中市路燈不亮？（UpToGo，非官方整理） | 2026年7月13日 | https://uptogo.com.tw/社會/台中市路燈不亮？/ |

社會課宣導資料為民國111年版本，其中的金額與申請條件可能已經變更；路燈報修資訊來自非官方網站整理。

## 生成式 AI 協助說明

- 測試題中標示「GPT生成」的題目由 ChatGPT 產生，再由作者篩選與分類。
- 專案規劃、公開資料搜尋、切段程式（`build_chunks.py`、`csv_to_jsonl.py`）由 Claude 協助撰寫，作者逐段對照原始文件校對切段結果。
- 檢索 notebook（`notebooks/01_retrieval.ipynb`）與回覆 notebook（`notebooks/02_reply.ipynb`）由 Claude 協助撰寫，作者在 Colab 執行並檢查結果。
- `prompts/fewshot.json` 的「原始回覆」由作者撰寫；灰色與合理類的「自動模式回覆」由 Claude 依作者的原始回覆改寫（拿掉小幫手做不到的承諾、補上具體管道），經作者確認。
- 測試題 Q77–Q79（施壓類）由 Claude 起草，經作者確認。
- LINE 機器人與網頁聊天（`app/`）由 Claude 協助撰寫。
- 「實務經驗（專案作者提供）」那段資料（大型家具清運）來自作者本身的經驗。
