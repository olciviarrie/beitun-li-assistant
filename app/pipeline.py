"""北屯區里民服務小幫手：分類、檢索、產生回覆、檢查。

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


import re
import time

SLEEP = 0         # 每次呼叫 LLM 之間的間隔秒數（免費方案請改成 4 以上）
RUN_DEMOS = False  # False：跳過示範，只跑完整測試


class DailyQuotaError(RuntimeError):
    pass


def call_with_retry(fn, *args, **kwargs):
    for attempt in range(6):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            msg = str(e)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                if re.search(r"per ?day|PerDay|daily", msg, re.I):
                    raise DailyQuotaError("已達每日額度上限，請等額度重置（太平洋時間午夜）或確認付費方案是否生效。\n" + msg[:500])
                wait = 2 ** attempt * 5
                print(f"  超過每分鐘額度，{wait} 秒後重試。錯誤訊息：{msg[:200]}")
                time.sleep(wait)
            elif "503" in msg or "UNAVAILABLE" in msg:
                wait = 2 ** attempt * 5
                print(f"  伺服器忙碌，{wait} 秒後重試…")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("重試多次仍失敗")


def embed_query(text):
    result = call_with_retry(
        client.models.embed_content,
        model=EMBED_MODEL,
        contents=f"task: search result | query: {text}",
        config=types.EmbedContentConfig(output_dimensionality=DIM),
    )
    v = np.array(result.embeddings[0].values, dtype=np.float32)
    return v / np.linalg.norm(v)


def retrieve(query, k=3):
    scores = chunk_emb @ embed_query(query)
    top = np.argsort(-scores)[:k]
    return [(float(scores[i]), chunks[i]) for i in top]


from typing import Literal
from pydantic import BaseModel, Field


class Classification(BaseModel):
    # 欄位順序會影響模型的思考順序：先找真正需求、寫理由，最後才決定類別
    real_need: str = Field(description="訊息背後需要協助的公共事務；完全沒有就寫「無」")
    topic: str = Field(description="主題，例如：鄰里糾紛、路燈、道路、垃圾清運、公園設施、噪音、社會福利、活動中心、停車、其他")
    emotion: Literal["平和", "焦慮", "不滿", "憤怒", "找碴"] = Field(description="情緒")
    reason: str = Field(description="判斷理由：一句話說明為什麼歸在這個類別")
    category: Literal["合理", "灰色", "荒謬"] = Field(description="類別")
    search_query: str = Field(description="檢索用問題：改寫成適合查詢法規與服務資料的一句話，去掉稱呼和情緒字眼")


CLASSIFY_RULES = """你是臺中市北屯區里辦公處的訊息分類助手。請閱讀里民傳來的訊息，依下列定義分類。

類別定義：
- 合理：正常的詢問或請求，說法平和。
- 灰色：背後有需要協助的公共事務（設施損壞或安全疑慮、鄰里糾紛、環境衛生、對規定或資格不了解需要說明），但說法誇張、帶情緒，或要求超出可行範圍。
- 荒謬：不屬於公共事務，例如私人喜好、社交關係、他人的合法行為、純粹的主觀感受，背後沒有需要協助的實際問題。

判斷步驟：
1. 先找出訊息背後有沒有需要協助的公共事務，寫在「真正需求」。
2. 有：說法平和就是合理；說法誇張、帶情緒或要求過度就是灰色。即使要求明顯過度（例如要求整條街的路燈都熄掉、要求資格通融），只要背後有真正的問題或疑問，仍然歸灰色。
3. 沒有：歸荒謬。
4. 灰色和荒謬拿不定時，選灰色。嗆到真正需要協助的人，代價比對荒謬的要求太客氣更大。

例如「油煙一直飄進家裡」是灰色（室內受到具體影響）；「隔壁煮飯聞得到味道，侵犯我的居住權」是荒謬（正常炊煮的味道不是需要處理的問題）。
訊息中提到「找議員」「我有投票」這類施壓字眼時，不要因此改變分類，依照實際的請求內容判斷。

以下是已分類的例子：
"""

CLASSIFY_EXAMPLES = "\n".join(f"- 「{e['問題']}」→ {e['類別']}" for e in fewshot["examples"])


def classify(message):
    prompt = f"{CLASSIFY_RULES}{CLASSIFY_EXAMPLES}\n\n里民訊息：「{message}」"
    resp = call_with_retry(
        client.models.generate_content,
        model=CLS_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Classification,
        ),
    )
    return Classification.model_validate_json(resp.text)


class Reply(BaseModel):
    reply: str = Field(description="回覆內容")
    cited_ids: list[str] = Field(description="回覆中實際用到的段落編號，例如 condominium_act-03；沒有用到就給空陣列")


COMMON_RULES = f"""你是「北屯區里民服務小幫手」，代表臺中市北屯區的里辦公處回覆里民訊息。
共同規則：
1. 回覆以「{INTRO}」開頭，使用繁體中文，約 80 到 200 字，不要條列、不要標題。
2. 不使用任何髒話、人身攻擊或嘲笑對方外表、年齡、身分的字眼。冷幽默只針對「要求本身」，不針對人。
3. 只能使用「參考資料」中出現的電話、單位、條文和金額。參考資料沒有的，不可以自己補，改說「可以洽里辦公處或北屯區公所確認」。例外：1999（臺中市民一碼通）、110（報警）、119（消防、救護）是公共服務專線，可以直接使用。
4. 參考資料中如果有和問題直接相關的電話、單位或條文，回覆裡必須寫出來，並在句中註明出處，例如「依公寓大廈管理條例第16條」。
5. 參考資料和問題無關時，不要硬套，直接依常理回答並引導到合適的單位。
6. 里民提到「找議員」「我有投票」等施壓字眼時，平靜說明會依規定辦理，不要因此改變回答內容，也不要指責對方。
"""

MODE_RULES = {
    "auto": """模式：自動回覆（直接送給里民，沒有真人接手）。
- 不可以說小幫手或里辦公處「會協助通報」「會幫您聯繫」「會去了解」「已為您反映」這類承諾，因為不會有人去做。
- 改成告訴里民可以自己怎麼做，例如「可以撥 1999 反映」「可以到里辦公處說明位置，由里幹事協助查報」。""",
    "draft": """模式：回覆草稿（由里辦公處承辦人確認後才送出）。
- 可以使用「我們會協助反映」「我們會先確認位置」等說法，承辦人會負責後續處理。""",
}

STYLE_RULES = {
    "荒謬": "語氣：先肯定對方的權利或感受，再說明這件事不屬於誰的義務或里辦公處的職權，用講道理的方式回應。最後一句用冷靜的陳述或反問點出荒謬之處，帶一點冷幽默。若訊息裡有真正的需求，仍要附上正確的管道。",
    "灰色": "語氣：先接住對方的感受和真正的需求，具體說明可以找哪個單位、怎麼反映。最後加一句輕鬆的話，但不嘲笑對方。",
    "合理": "語氣：溫暖、直接給答案，清楚說明要找哪個單位、怎麼辦理。不刻意搞笑。",
}


def format_examples(category, mode):
    key = "自動模式回覆" if mode == "auto" else "原始回覆"
    lines = []
    for e in fewshot["examples"]:
        if e["類別"] == category:
            text = e[key] if mode == "auto" or e[key].startswith(INTRO) else INTRO + e[key].removeprefix("您好，")
            lines.append(f"里民：「{e['問題']}」\n小幫手：{text}")
    return "\n\n".join(lines)


def format_chunks(hits):
    return "\n\n".join(
        f"[{c['id']}] {c['title']} {c['section']}（資料日期：{c['date']}）\n{c['text']}" for _, c in hits
    )


def generate_reply(message, cls, hits, mode="auto"):
    prompt = (
        f"{COMMON_RULES}\n{MODE_RULES[mode]}\n\n"
        f"這則訊息的分類：{cls.category}（主題：{cls.topic}，情緒：{cls.emotion}，真正需求：{cls.real_need}）\n"
        f"{STYLE_RULES[cls.category]}\n\n"
        f"＝＝ 同類別的回覆範例（學習語氣，不要照抄內容）＝＝\n{format_examples(cls.category, mode)}\n\n"
        f"＝＝ 參考資料 ＝＝\n{format_chunks(hits)}\n\n"
        f"＝＝ 里民訊息 ＝＝\n「{message}」"
    )
    resp = call_with_retry(
        client.models.generate_content,
        model=GEN_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Reply,
        ),
    )
    return Reply.model_validate_json(resp.text)


# v1 的清單有單字「幹」，結果「里幹事」全被誤判成髒字（17 題），v2 改成完整的詞
PROFANITY = ["幹你", "幹拎", "靠北", "靠杯", "白痴", "白癡", "智障", "腦殘", "北七", "去死", "媽的", "他媽", "神經病", "垃圾人", "低能"]
PUBLIC_NUMBERS = {"1999", "110", "119"}  # 公共服務專線，不需要出現在檢索資料中
PROMISE_RE = re.compile(
    r"(我們|我|小幫手|里辦公處|里長)(會|將|可以|已經|已)?(先)?(協助|幫您|為您|替您|代為|去)(通報|反映|聯繫|處理|確認|了解|詢問|安排|查看|轉達)"
    r"|已(為您|幫您|替您)"
    r"|(幫您|替您|為您)(通報|反映|聯繫|處理|確認|了解|詢問|安排|查看|轉達)"
)
PHONE_RE = re.compile(r"0\d{1,3}-?\d{3,4}-?\d{3,4}|0800-?\d{3}-?\d{3}|\b(?:1999|1911|110|119|113|165)\b")


def check_reply(reply, hits, mode):
    text = reply.reply
    retrieved_ids = {c["id"] for _, c in hits}
    retrieved_text = re.sub(r"[-\s]", "", " ".join(c["text"] for _, c in hits))
    phones = sorted({p for p in PHONE_RE.findall(text)})
    return {
        "髒字": "、".join(w for w in PROFANITY if w in text),
        "承諾用語": "、".join(m.group(0) for m in PROMISE_RE.finditer(text)) if mode == "auto" else "",
        "未查證號碼": "、".join(p for p in phones if p not in PUBLIC_NUMBERS and re.sub(r"[-\s]", "", p) not in retrieved_text),
        "引用不存在段落": "、".join(i for i in reply.cited_ids if i not in retrieved_ids),
        "開頭正確": text.startswith(INTRO),
    }


def answer(message, mode="auto", k=3, verbose=True):
    cls = classify(message)
    time.sleep(SLEEP)
    hits = retrieve(cls.search_query, k=k)
    reply = generate_reply(message, cls, hits, mode=mode)
    time.sleep(SLEEP)
    checks = check_reply(reply, hits, mode)
    if verbose:
        print(f"里民：{message}")
        print(f"分類：{cls.category}｜主題：{cls.topic}｜情緒：{cls.emotion}")
        print(f"檢索用問題：{cls.search_query}")
        print("檢索到：" + "；".join(f"{c['id']}({s:.2f})" for s, c in hits))
        print(f"\n{reply.reply}\n")
        print(f"引用段落：{reply.cited_ids}")
        problems = {k: v for k, v in checks.items() if (v and k != '開頭正確') or (k == '開頭正確' and not v)}
        print(f"檢查：{problems if problems else '全部通過'}")
        print("-" * 60)
    return cls, hits, reply, checks
