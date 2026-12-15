import os, json, uuid
from pathlib import Path
from urllib.parse import urlparse
from anthropic import AsyncAnthropic
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters

OWNER=int(os.environ["OWNER_ID"])
TOKEN=os.environ["BOT_TOKEN"]
folder=Path.home()/".cloudait"
folder.mkdir(mode=0o700,exist_ok=True)
path=folder/"settings.json"
def save():
    tmp=folder/"settings.tmp"
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,"w") as f: json.dump(state,f)
    tmp.replace(path)
state=json.loads(path.read_text()) if path.exists() else {"apis":{},"active":None}
if not path.exists():
    for name,key in json.loads(os.getenv("CLAUDE_KEYS","{}")).items():
        i=uuid.uuid4().hex
        state["apis"][i]={"name":name,"key":key,"url":os.getenv("ANTHROPIC_BASE_URL",""),"model":os.getenv("CLAUDE_MODEL","")}
        state["active"]=i
    save()
history=[]
def allowed(u):
    return u.effective_user and u.effective_user.id==OWNER and u.effective_chat.type=="private"
def menu():
    return M([[B("➕ افزودن API",callback_data="add"),B("📋 API ها",callback_data="keys")],[B("🟢 تست اتصال",callback_data="test"),B("مکالمه جدید",callback_data="new")],[B("🔄 نسخه جدید",callback_data="version")]])
async def start(u,c):
    if not allowed(u): return
    c.user_data.clear()
    await u.message.reply_text("Cloud AI",reply_markup=menu())
async def request(messages):
    k=state["apis"][state["active"]]
    async with AsyncAnthropic(base_url=k["url"],auth_token=k["key"],timeout=90,max_retries=0) as client:
        r=await client.messages.create(model=k["model"],max_tokens=4096,messages=messages)
    return "\n".join(b.text for b in r.content if b.type=="text")
async def buttons(u,c):
    if not allowed(u): return
    q=u.callback_query
    await q.answer()
    d=q.data
    if d=="add":
        c.user_data["draft"]={}
        await q.message.reply_text("نام API را بفرستید. /start برای لغو")
    elif d=="keys":
        rows=[[B(("✓ " if i==state["active"] else "")+k["name"],callback_data="use:"+i),B("حذف",callback_data="del:"+i)] for i,k in state["apis"].items()]
        await q.message.reply_text("API ها",reply_markup=M(rows) if rows else menu())
    elif d.startswith("use:"):
        i=d[4:]
        if i in state["apis"]:
            state["active"]=i; save(); history.clear()
            await q.message.reply_text("فعال شد",reply_markup=menu())
    elif d.startswith("del:"):
        i=d[4:]
        state["apis"].pop(i,None)
        if state["active"]==i: state["active"]=next(iter(state["apis"]),None)
        save(); history.clear()
        await q.message.reply_text("حذف شد",reply_markup=menu())
    elif d=="new":
        history.clear()
        await q.message.reply_text("مکالمه جدید",reply_markup=menu())
    elif d=="version":
        await q.message.reply_text("نسخه 0.2 — دریافت نسخه جدید از GitHub با git pull و راه‌اندازی مجدد. آپدیت خودکار فعال نیست.")
    elif d=="test":
        try:
            await request([{"role":"user","content":"Reply OK"}])
            await q.message.reply_text("اتصال موفق")
        except Exception as e:
            await q.message.reply_text("خطای اتصال: "+type(e).__name__)
async def chat(u,c):
    if not allowed(u): return
    t=u.message.text.strip()
    if "draft" in c.user_data:
        draft=c.user_data["draft"]
        if "name" not in draft:
            draft["name"]=t[:40]; await u.message.reply_text("Base URL را بفرستید (HTTPS)")
        elif "url" not in draft:
            p=urlparse(t)
            if p.scheme!="https" or not p.hostname or p.username or p.password:
                return await u.message.reply_text("آدرس HTTPS معتبر وارد کنید")
            draft["url"]=t; await u.message.reply_text("شناسه دقیق مدل را بفرستید")
        elif "model" not in draft:
            draft["model"]=t; await u.message.reply_text("کلید API را بفرستید. پیام در صورت امکان حذف می‌شود؛ تلگرام محل ذخیره امن کلید نیست.")
        else:
            draft["key"]=t
            try: await u.message.delete()
            except Exception: pass
            i=uuid.uuid4().hex
            state["apis"][i]=draft; state["active"]=i; save()
            c.user_data.pop("draft"); history.clear()
            await c.bot.send_message(u.effective_chat.id,"API ذخیره شد",reply_markup=menu())
        return
    if not state["active"]: return await u.message.reply_text("ابتدا API اضافه کنید",reply_markup=menu())
    messages=history[-20:]+[{"role":"user","content":t}]
    try:
        answer=await request(messages)
        if not answer: return await u.message.reply_text("پاسخ متنی دریافت نشد")
        history.extend([messages[-1],{"role":"assistant","content":answer}]); del history[:-20]
        for i in range(0,len(answer),3500): await u.message.reply_text(answer[i:i+3500])
    except Exception as e:
        await u.message.reply_text("خطای API: "+type(e).__name__)
app=Application.builder().token(TOKEN).build()
app.add_handler(CommandHandler("start",start))
app.add_handler(CallbackQueryHandler(buttons))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,chat))
if __name__=="__main__": app.run_polling()
