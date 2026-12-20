"""北屯區里民服務小幫手。

同一個 Hugging Face Space 提供兩個入口，用的是同一套分類、檢索、回覆流程（auto 模式，不承諾代辦）：
1. LINE 官方帳號：LINE 把訊息送到 /callback（見 line_bot.py）。
2. 網頁聊天：給沒有加 LINE 的人試用（例如助教）。
"""
import gradio as gr
import uvicorn
from fastapi import FastAPI

from conversation import reply_in_conversation
from line_bot import router as line_router

MAX_LEN = 300
ERROR_TEXT = "小幫手暫時無法回覆，請稍後再試，或直接撥打 1999 臺中市民一碼通。"

ABOUT = """里內的大小事，例如路燈、垃圾清運、噪音、停車、活動中心借用，都可以直接問小幫手，它會告訴您可以找哪個單位、怎麼辦理。

這是生成式 AI 應用課程的期末專案，回覆由 Gemini 模型產生，僅供參考，實際規定請以里辦公處、北屯區公所及市府公告為準。請不要輸入身分證字號、電話、地址等個人資料。

程式與資料來源：https://github.com/olciviarrie/beitun-li-assistant"""

EXAMPLES = [
    "家門口的路燈不亮好幾天了，要找誰修？",
    "家裡有一張舊沙發要丟，怎麼處理？",
    "巷子裡常有車停在紅線上擋住出入，要怎麼檢舉？",
    "樓上小孩每天跑來跑去吵死了，里長可以去講一下嗎？",
    "隔壁鄰居看到我都不打招呼，你可以去跟他講嗎？",
    "活動照片為什麼沒有拍到我？是不是故意忽略我？",
]


def history_to_turns(history):
    """把 Gradio 的對話紀錄（messages 格式）轉成 (里民, 小幫手) 的配對。"""
    turns, user = [], None
    for m in history or []:
        role = m["role"] if isinstance(m, dict) else m.role
        content = m["content"] if isinstance(m, dict) else m.content
        if isinstance(content, list):  # Gradio 6 可能把內容包成 [{"type": "text", "text": ...}]
            content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
        if role == "user":
            user = content
        elif role == "assistant" and user is not None:
            turns.append((user, content))
            user = None
    return turns[-3:]


def chat_reply(message, history):
    message = (message or "").strip()
    if not message:
        return "請輸入您想詢問的事情。"
    if len(message) > MAX_LEN:
        return f"訊息有點長，請在 {MAX_LEN} 字以內描述您的問題。"
    try:
        return reply_in_conversation(message, history_to_turns(history))
    except Exception:
        return ERROR_TEXT


with gr.Blocks(title="北屯區里民服務小幫手") as demo:
    gr.Markdown("# 北屯區里民服務小幫手")
    gr.Markdown(ABOUT)
    gr.ChatInterface(
        fn=chat_reply,
        examples=EXAMPLES,
        cache_examples=False,
        chatbot=gr.Chatbot(
            placeholder="您好，我是北屯區里民服務小幫手，請問有什麼可以幫您？",
            height=480,
        ),
    )

app = FastAPI()
app.include_router(line_router)
app = gr.mount_gradio_app(app, demo, path="/")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)
