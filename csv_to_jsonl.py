"""把人工校對過的 data/chunks_fixed.csv 轉成 RAG 用的 data/chunks.jsonl。

build_chunks.py 產生初稿 → 人工在 CSV 校對修正 → 這支程式轉成正式資料。
之後若要修改段落內容，改 chunks_fixed.csv 再重跑這支程式即可。
"""
import csv
import json
from build_chunks import SOURCES  # 沿用來源網址

rows = list(csv.DictReader(open("data/chunks_fixed.csv", encoding="utf-8-sig")))
with open("data/chunks.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        src = r["id"].rsplit("-", 1)[0]
        f.write(json.dumps({
            "id": r["id"], "source": src, "title": r["來源"], "section": r["段落"],
            "url": SOURCES[src]["url"], "date": r["資料日期"], "text": r["內容"],
        }, ensure_ascii=False) + "\n")
print(len(rows), "段")
