"""
Line OA AI Auto-Reply Bot (นอกเวลางาน)
ใช้ Google Gemini API (ฟรี) สำหรับตอบแชทอัตโนมัติ
"""

import os
from datetime import datetime, time
import pytz
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent
import google.generativeai as genai

app = Flask(__name__)

# =============================
# การตั้งค่า
# =============================
LINE_CHANNEL_SECRET       = os.environ.get("LINE_CHANNEL_SECRET", "YOUR_CHANNEL_SECRET")
LINE_CHANNEL_ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "YOUR_ACCESS_TOKEN")
GEMINI_API_KEY            = os.environ.get("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY")

# เวลาทำการ
WORK_START = time(10, 0)         # 10:00
WORK_END   = time(23, 59)        # 24:00 (เที่ยงคืน)
WORK_DAYS  = [0, 1, 2, 3, 4, 5, 6]  # ทุกวัน
TIMEZONE   = "Asia/Bangkok"

# บุคลิกของ AI (ปรับตามธุรกิจ)
SYSTEM_PROMPT = """คุณคือผู้ช่วยตอบแชทอัตโนมัติของร้าน NongCare ตอบภาษาไทยเท่านั้น

กฎการตอบ:
1. ตอบสุภาพ กระชับ และเป็นมิตร ลงท้ายด้วย "ค่ะ"
2. แจ้งเสมอว่าขณะนี้อยู่นอกเวลาทำการ
3. บอกว่าทีมงานจะติดต่อกลับในเวลาทำการ ทุกวัน 10:00-24:00 น.
4. ถ้าถามราคา/สินค้า ให้บอกว่าจะแจ้งรายละเอียดในเวลาทำการ
5. ถ้ามีเรื่องเร่งด่วน แนะนำให้ส่งข้อความกลับมาในเวลาทำการ ทุกวัน 10:00-24:00 น.
"""

# =============================
# ตรวจสอบเวลาทำการ
# =============================
def is_outside_working_hours() -> bool:
    tz  = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    if now.weekday() not in WORK_DAYS:
        return True
    if not (WORK_START <= now.time() <= WORK_END):
        return True
    return False

# =============================
# เรียก Gemini AI
# =============================
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel(
    model_name="gemini-1.5-flash",
    system_instruction=SYSTEM_PROMPT,
)

def get_ai_reply(user_message: str) -> str:
    try:
        response = model.generate_content(user_message)
        return response.text
    except Exception as e:
        print(f"Gemini API Error: {e}")
        return "ขออภัยค่ะ ระบบขัดข้องชั่วคราว กรุณาติดต่อใหม่ในเวลาทำการ ทุกวัน 10:00-24:00 น. ค่ะ"

# =============================
# Line Webhook
# =============================
configuration = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN)
handler       = WebhookHandler(LINE_CHANNEL_SECRET)


@app.route("/webhook", methods=["POST"])
def webhook():
    signature = request.headers.get("X-Line-Signature", "")
    body      = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"


@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event: MessageEvent):
    if not is_outside_working_hours():
        return  # ในเวลาทำการ → ให้ทีมงานตอบเอง

    reply_text = get_ai_reply(event.message.text.strip())

    with ApiClient(configuration) as api_client:
        MessagingApi(api_client).reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply_text)],
            )
        )


@app.route("/", methods=["GET"])
def health_check():
    tz      = pytz.timezone(TIMEZONE)
    now     = datetime.now(tz)
    outside = is_outside_working_hours()
    return {
        "status":       "running",
        "current_time": now.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "ai_active":    outside,
        "message":      "AI กำลังทำงาน" if outside else "ในเวลาทำการ (ทีมงานตอบเอง)",
    }


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
