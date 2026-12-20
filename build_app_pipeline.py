"""從 notebooks/02_reply.ipynb 取出分類、檢索、回覆、檢查的程式，組成 app/pipeline.py。

這樣網頁和 notebook 用的是同一份 prompt 與規則，不會改了一邊忘了另一邊。
"""
import nbformat

nb = nbformat.read("notebooks/02_reply.ipynb", 4)
codes = [c.source for c in nb.cells if c.cell_type == "code"]
pick = lambda key: next(c for c in codes if key in c)

HEADER = '''"""北屯區里民服務小幫手：分類、檢索、產生回覆、檢查。

此檔案由 build_app_pipeline.py 從 notebooks/02_reply.ipynb 產生，請勿直接修改。
API key 從環境變數 GEMINI_API_KEY 讀取（Hugging Face Spaces 的 Secrets）。
"""
import io
import json
import os

import numpy as np
import requests
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

CLS_MODEL = "gemini-3.5-flash-lite"
GEN_MODEL = "gemini-3.8-flash"
EMBED_MODEL = "gemini-embedding-2"
DIM = 768

try:
    available = [m.name.replace("models/", "") for m in client.models.list()]
    if CLS_MODEL not in available:
        CLS_MODEL = GEN_MODEL
except Exception:
    pass

REPO_RAW = "https://raw.githubusercontent.com/olciviarrie/beitun-li-assistant/main"
chunks = [json.loads(l) for l in requests.get(f"{REPO_RAW}/data/chunks.jsonl").text.splitlines() if l.strip()]
chunk_by_id = {c["id"]: c for c in chunks}
emb_name = f"chunk_emb_{EMBED_MODEL}_{DIM}"
chunk_emb = np.load(io.BytesIO(requests.get(f"{REPO_RAW}/embeddings/{emb_name}.npy").content))
fewshot = requests.get(f"{REPO_RAW}/prompts/fewshot.json").json()
INTRO = fewshot["intro"]
'''

body = [
    pick("def call_with_retry").replace("SLEEP = 1 ", "SLEEP = 0 ").replace("RUN_DEMOS = True", "RUN_DEMOS = False"),
    pick("class Classification").split("if RUN_DEMOS:")[0],
    pick("class Reply"),
    pick("def check_reply"),
    pick("def answer(").split("if RUN_DEMOS:")[0],
]
with open("app/pipeline.py", "w", encoding="utf-8") as f:
    f.write(HEADER + "\n\n" + "\n\n\n".join(b.strip() for b in body) + "\n")
print("app/pipeline.py 完成")
