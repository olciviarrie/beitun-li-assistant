"""多輪對話：讓小幫手接得上「那要錢嗎？」這類追問。

pipeline.answer() 一次只處理一則訊息（notebook 的 79 題測試也是這樣跑的）。
這裡把同一位里民最近幾輪的對話整理成上下文，連同最新訊息一起交給 answer()，
所以分類、檢索用問題和回覆都看得到前面聊過什麼。
對話只存在記憶體裡，Space 重新啟動就清空，不寫進任何檔案。
"""
import threading
import time

from pipeline import INTRO, answer

MAX_TURNS = 3          # 保留最近幾輪（一問一答算一輪）
REPLY_CLIP = 150       # 上下文裡小幫手的舊回覆只保留前面這些字，節省用量
EXPIRE_SECONDS = 30 * 60  # 超過 30 分鐘沒說話，就當作新的對話

_histories = {}  # 對話 id → {"turns": [(里民, 小幫手), ...], "last": 時間}
_lock = threading.Lock()


def build_message(message, turns):
    if not turns:
        return message
    lines = ["（先前的對話，只用來理解上下文）"]
    for user, bot in turns:
        bot = bot.removeprefix(INTRO)
        lines.append(f"里民：{user}")
        lines.append(f"小幫手：{bot[:REPLY_CLIP]}{'…' if len(bot) > REPLY_CLIP else ''}")
    lines.append("（最新訊息：請只針對這一則判斷類別並回覆）")
    lines.append(message)
    return "\n".join(lines)


def get_turns(conv_id):
    with _lock:
        h = _histories.get(conv_id)
        if not h or time.time() - h["last"] > EXPIRE_SECONDS:
            return []
        return list(h["turns"])


def save_turn(conv_id, message, reply):
    with _lock:
        h = _histories.get(conv_id)
        if not h or time.time() - h["last"] > EXPIRE_SECONDS:
            h = {"turns": []}
        h["turns"] = (h["turns"] + [(message, reply)])[-MAX_TURNS:]
        h["last"] = time.time()
        _histories[conv_id] = h


def reply_in_conversation(message, turns):
    """turns：先前的 (里民, 小幫手) 對話。回傳要送給里民的文字。"""
    _, _, reply, _ = answer(build_message(message, turns), mode="auto", verbose=False)
    text = reply.reply
    if turns:
        # 同一段對話裡，自我介紹只在第一則出現
        text = text.removeprefix(INTRO).lstrip() or text
    return text
