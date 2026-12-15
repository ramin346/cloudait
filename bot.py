import os
import json
from pathlib import Path
from anthropic import AsyncAnthropic
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters

OWNER = int(os.environ["OWNER_ID"])
TOKEN = os.environ["BOT_TOKEN"]
BASE = os.environ["ANTHROPIC_BASE_URL"]
KEYS = json.loads(os.environ["CLAUDE_KEYS"])
MODEL = os.environ["CLAUDE_MODEL"]
active = next(iter(KEYS))
history = []
def allowed(u):
    return u.effective_user.id == OWNER and u.effective_chat.type == "private"

async def start(u,c):
    if not allowed(u): return
    await u.message.reply_text("به Cloud AI خوش آمدید", reply_markup=InlineKeyboardMarkup([
        [InlineKeyboardButton("انتخاب API",callback_data="keys"),InlineKeyboardButton("مکالمه جدید",callback_data="new")],
        [InlineKeyboardButton("مدل فعال",callback_data="model")]]))

async def buttons(u,c):
    global active
    if not allowed(u): return
    q=u.callback_query
    await q.answer()
    if q.data=="keys":
        await q.edit_message_text("API را انتخاب کنید",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(n,callback_data="k:"+str(i))] for i,n in enumerate(KEYS)]))
    elif q.data.startswith("k:"):
        active=list(KEYS)[int(q.data[2:])]
        history.clear()
        await q.edit_message_text("API فعال: "+active)
    elif q.data=="new":
        history.clear()
        await q.edit_message_text("مکالمه جدید شروع شد")
    elif q.data=="model":
        await q.edit_message_text(MODEL)

async def chat(u,c):
    if not allowed(u): return
    messages=history[-20:]+[{"role":"user","content":u.message.text}]
    try:
        async with AsyncAnthropic(base_url=BASE,auth_token=KEYS[active]) as client:
            r=await client.messages.create(model=MODEL,max_tokens=4096,messages=messages)
        answer="\n".join(b.text for b in r.content if b.type=="text")
        if not answer: return await u.message.reply_text("پاسخ متنی دریافت نشد")
        history.extend([messages[-1],{"role":"assistant","content":answer}])
        del history[:-20]
        for i in range(0,len(answer),3500):
            await u.message.reply_text(answer[i:i+3500])
    except Exception:
        await u.message.reply_text("خطای API؛ تنظیمات و اعتبار را بررسی کنید.")

app=Application.builder().token(TOKEN).build()
app.add_handler(CommandHandler("start",start))
app.add_handler(CallbackQueryHandler(buttons))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,chat))
if __name__=="__main__":
    app.run_polling()
