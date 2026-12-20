"""LINE 官方帳號的接收與回覆。

LINE 把里民的訊息送到 /callback，這裡先驗證簽章（確認真的是 LINE 傳來的），
立刻回 200，再在背景產生回覆，最後用 reply API 傳回給里民。
需要 Space Secrets：LINE_CHANNEL_SECRET、LINE_CHANNEL_ACCESS_TOKEN。
"""
import logging
import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from linebot.v3 import WebhookParser
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    ApiClient, Configuration, MessagingApi, PushMessageRequest,
    ReplyMessageRequest, ShowLoadingAnimationRequest, TextMessage,
)
from linebot.v3.webhooks import FollowEvent, MessageEvent, TextMessageContent

from conversation import get_turns, reply_in_conversation, save_turn
from pipeline import DailyQuotaError

log = logging.getLogger("line_bot")

CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "")
ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")
ENABLED = bool(CHANNEL_SECRET and ACCESS_TOKEN)

MAX_LEN = 300
ERROR_TEXT = "小幫手暫時無法回覆，請稍後再試，或直接撥打 1999 臺中市民一碼通。"
NOT_TEXT = "小幫手目前只看得懂文字訊息，請用文字描述您想詢問的事情。"
TOO_LONG = f"訊息有點長，請在 {MAX_LEN} 字以內描述您的問題。"
WELCOME = (
    "您好，我是北屯區里民服務小幫手。\n"
    "里內的大小事，例如路燈、垃圾清運、噪音、停車、活動中心借用，都可以直接傳訊息問我，"
    "我會告訴您可以找哪個單位、怎麼辦理。\n\n"
    "這是生成式 AI 課程的期末專案，回覆僅供參考，實際規定請以里辦公處及市府公告為準。"
    "請不要傳身分證字號、電話、地址等個人資料。"
)

router = APIRouter()
parser = WebhookParser(CHANNEL_SECRET) if ENABLED else None
config = Configuration(access_token=ACCESS_TOKEN)


def send(reply_token, to, text):
    """先用 reply（免費、不占訊息額度）；reply token 過期時改用 push。"""
    with ApiClient(config) as client:
        api = MessagingApi(client)
        try:
            api.reply_message(ReplyMessageRequest(reply_token=reply_token, messages=[TextMessage(text=text)]))
        except Exception as e:
            log.warning("reply 失敗，改用 push：%s", e)
            if to:
                api.push_message(PushMessageRequest(to=to, messages=[TextMessage(text=text)]))


def show_loading(user_id):
    """在聊天室顯示「輸入中」動畫（只在一對一聊天有效，失敗就算了）。"""
    try:
        with ApiClient(config) as client:
            MessagingApi(client).show_loading_animation(ShowLoadingAnimationRequest(chatId=user_id, loadingSeconds=20))
    except Exception:
        pass


def conversation_id(event):
    s = event.source
    return getattr(s, "group_id", None) or getattr(s, "room_id", None) or s.user_id


def handle_text(event):
    conv = conversation_id(event)
    message = event.message.text.strip()
    if len(message) > MAX_LEN:
        send(event.reply_token, conv, TOO_LONG)
        return
    if event.source.type == "user":
        show_loading(event.source.user_id)
    try:
        turns = get_turns(conv)
        text = reply_in_conversation(message, turns)
        save_turn(conv, message, text)
    except DailyQuotaError:
        text = "今天的 AI 額度已經用完了，請明天再試，或直接撥打 1999 臺中市民一碼通。"
    except Exception:
        log.exception("產生回覆失敗")
        text = ERROR_TEXT
    send(event.reply_token, conv, text)


def handle_event(event):
    if isinstance(event, FollowEvent):
        send(event.reply_token, None, WELCOME)
    elif isinstance(event, MessageEvent):
        if isinstance(event.message, TextMessageContent):
            handle_text(event)
        else:
            send(event.reply_token, None, NOT_TEXT)


@router.post("/callback")
async def callback(request: Request, background: BackgroundTasks):
    if not ENABLED:
        raise HTTPException(status_code=503, detail="LINE 金鑰尚未設定")
    signature = request.headers.get("X-Line-Signature", "")
    body = (await request.body()).decode("utf-8")
    try:
        events = parser.parse(body, signature)
    except InvalidSignatureError:
        raise HTTPException(status_code=400, detail="簽章錯誤")
    for event in events:
        background.add_task(handle_event, event)  # 先回 200，背景再產生回覆
    return "OK"
