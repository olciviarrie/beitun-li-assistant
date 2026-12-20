"""北屯區里民服務小幫手：Gradio 網頁。

兩個分頁：
1. 回覆助手（草稿模式）：給里辦公處承辦人用，顯示分類、檢索到的段落和檢查結果，草稿可以修改後再送出。
2. 自動客服（自動模式）：里民直接對話，小幫手不會承諾代為通報或處理。
"""
import gradio as gr

from pipeline import DailyQuotaError, answer

MAX_LEN = 300  # 單則訊息字數上限，避免過長的輸入浪費額度

ERROR_TEXT = "小幫手暫時無法回覆，請稍後再試，或直接撥打 1999 臺中市民一碼通。"

ABOUT = """這是生成式 AI 應用課程的期末專案，回覆由 Gemini 模型產生，僅供參考，實際規定請以里辦公處、北屯區公所及市府公告為準。
請不要輸入身分證字號、電話、地址等個人資料。

程式與資料來源：https://github.com/olciviarrie/beitun-li-assistant"""

EXAMPLES_DRAFT = [
    "樓上小孩每天跑來跑去吵死了 里長可以去講一下嗎",
    "活動照片為什麼沒有拍到我？我明明有出席，這是不是行政上的刻意忽略？",
    "巷子裡常有車停在紅線上擋住出入，要怎麼檢舉？",
    "我家門口路燈壞一個禮拜了都沒人修，你們再不處理，我就去找議員！",
]
EXAMPLES_CHAT = [
    "家門口的路燈不亮好幾天了，要找誰修？",
    "我想借里活動中心辦社團活動，要怎麼申請？",
    "隔壁鄰居看到我都不打招呼，你可以去跟他講嗎？",
]


def check_message(message):
    message = (message or "").strip()
    if not message:
        raise gr.Error("請輸入里民的訊息。")
    if len(message) > MAX_LEN:
        raise gr.Error(f"訊息請在 {MAX_LEN} 字以內。")
    return message


def format_classification(cls):
    return (
        f"**類別**：{cls.category}　**主題**：{cls.topic}　**情緒**：{cls.emotion}\n\n"
        f"**真正需求**：{cls.real_need}\n\n"
        f"**判斷理由**：{cls.reason}\n\n"
        f"**檢索用問題**：{cls.search_query}"
    )


def format_hits(hits, cited):
    lines = []
    for score, c in hits:
        mark = "（回覆有引用）" if c["id"] in cited else ""
        text = c["text"] if len(c["text"]) <= 220 else c["text"][:220] + "…"
        lines.append(
            f"**[{c['id']}] {c['title']}｜{c['section']}**{mark}\n\n"
            f"相似度 {score:.3f}｜資料日期：{c['date']}｜[原始文件]({c['url']})\n\n> {text}"
        )
    return "\n\n---\n\n".join(lines)


def format_checks(checks):
    labels = {"髒字": "髒字", "承諾用語": "承諾用語", "未查證號碼": "檢索資料中沒有的號碼", "引用不存在段落": "引用了沒檢索到的段落"}
    problems = [f"- {labels[k]}：{v}" for k, v in checks.items() if k in labels and v]
    if not checks.get("開頭正確", True):
        problems.append("- 開頭沒有小幫手的自我介紹")
    return "**檢查結果**：全部通過" if not problems else "**檢查結果**：請人工確認\n" + "\n".join(problems)


def draft_reply(message):
    message = check_message(message)
    try:
        cls, hits, reply, checks = answer(message, mode="draft", verbose=False)
    except DailyQuotaError:
        raise gr.Error("今日 API 額度已用完，請明天再試。")
    except Exception:
        raise gr.Error(ERROR_TEXT)
    return reply.reply, format_classification(cls), format_hits(hits, reply.cited_ids), format_checks(checks)


def chat_reply(message, history):
    message = (message or "").strip()
    if not message:
        return "請輸入您想詢問的事情。"
    if len(message) > MAX_LEN:
        return f"訊息有點長，請在 {MAX_LEN} 字以內描述您的問題。"
    try:
        _, _, reply, _ = answer(message, mode="auto", verbose=False)
        return reply.reply
    except Exception:
        return ERROR_TEXT


with gr.Blocks(title="北屯區里民服務小幫手") as demo:
    gr.Markdown("# 北屯區里民服務小幫手")
    gr.Markdown(ABOUT)

    with gr.Tab("回覆助手（給承辦人）"):
        gr.Markdown("貼上里民的訊息，小幫手會產生回覆草稿，並列出分類、參考的規定和檢查結果。草稿可以直接修改，確認後再複製送出。")
        with gr.Row():
            with gr.Column(scale=1):
                msg_in = gr.Textbox(label="里民訊息", lines=4, placeholder="例如：樓上小孩每天跑來跑去很吵，里長可以去講一下嗎？")
                btn = gr.Button("產生草稿", variant="primary")
                gr.Examples(EXAMPLES_DRAFT, inputs=msg_in, label="範例訊息")
            with gr.Column(scale=1):
                draft_out = gr.Textbox(label="回覆草稿（可修改）", lines=8, buttons=["copy"])
                checks_out = gr.Markdown(label="檢查結果")
        with gr.Accordion("分類結果", open=True):
            cls_out = gr.Markdown()
        with gr.Accordion("檢索到的規定", open=False):
            hits_out = gr.Markdown()
        btn.click(draft_reply, inputs=msg_in, outputs=[draft_out, cls_out, hits_out, checks_out])
        msg_in.submit(draft_reply, inputs=msg_in, outputs=[draft_out, cls_out, hits_out, checks_out])

    with gr.Tab("自動客服（給里民）"):
        gr.Markdown("直接和小幫手對話。小幫手會告訴您可以找哪個單位、怎麼辦理，但不會代為通報或處理。")
        gr.ChatInterface(fn=chat_reply, examples=EXAMPLES_CHAT, cache_examples=False)

if __name__ == "__main__":
    demo.launch()
