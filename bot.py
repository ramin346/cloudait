import os, json, uuid, shutil, base64, httpx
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
history=state.setdefault('history',[])
state.setdefault('usage',{'input':0,'output':0})
state.setdefault('projects',{})
state.setdefault('project','default')
def allowed(u):
    return u.effective_user and u.effective_user.id==OWNER and u.effective_chat.type=="private"
def menu():
    return M([[B("➕ افزودن API",callback_data="add"),B("📋 API ها",callback_data="keys")],[B("🟢 تست اتصال",callback_data="test"),B("مکالمه جدید",callback_data="new")],[B("🧠 مدل‌ها",callback_data="models"),B("📊 مصرف",callback_data="usage")],[B("📁 پروژه‌ها",callback_data="projects"),B("🎬 سناریوی ویدیو",callback_data="video")],[B("🖥 وضعیت سرور",callback_data="server"),B("🔄 نسخه جدید",callback_data="version")]])
async def start(u,c):
    if not allowed(u): return
    c.user_data.clear()
    await u.message.reply_text("Cloud AI",reply_markup=menu())
async def request(messages):
    k=state["apis"][state["active"]]
    async with AsyncAnthropic(base_url=k["url"],auth_token=k["key"],timeout=90,max_retries=0) as client:
        r=await client.messages.create(model=k["model"],max_tokens=4096,messages=messages)
    state["usage"]["input"]+=r.usage.input_tokens
    state["usage"]["output"]+=r.usage.output_tokens
    save()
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
            state["active"]=i; save(); history.clear(); save()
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
    elif d=="models":
        if not state["active"]: return await q.message.reply_text("ابتدا API اضافه کنید")
        k=state["apis"][state["active"]]
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                r=await client.get(k["url"].rstrip("/")+"/v1/models",headers={"Authorization":"Bearer "+k["key"]})
                r.raise_for_status()
            models=[m["id"] for m in r.json()["data"]][:80]
            c.user_data["models"]=models
            c.user_data["model_api"]=state["active"]
            await q.message.reply_text("مدل را انتخاب کنید",reply_markup=M([[B(m,callback_data="model:"+str(i))] for i,m in enumerate(models)]))
        except Exception as e: await q.message.reply_text("خطا: "+type(e).__name__)
    elif d.startswith("model:"):
        if c.user_data.get("model_api")!=state["active"]: return
        models=c.user_data.get("models",[])
        i=int(d.split(":")[1])
        if i>=len(models): return
        state["apis"][state["active"]]["model"]=models[i]; save()
        await q.message.reply_text("مدل فعال: "+models[i])
    elif d=="usage":
        await q.message.reply_text("توکن ورودی: "+str(state["usage"]["input"])+"\nتوکن خروجی: "+str(state["usage"]["output"]))
    elif d=="server":
        disk=shutil.disk_usage("/")
        mem=Path("/proc/meminfo").read_text().splitlines()[:3]
        await q.message.reply_text("CPU: "+str(os.cpu_count())+"\n"+"\n".join(mem)+"\nFree disk GB: "+str(round(disk.free/1024**3,2)))
    elif d=="projects":
        await q.message.reply_text("پروژه فعال: "+state["project"]+"\n/project NAME برای انتخاب یا ایجاد پروژه\n"+ "\n".join(state["projects"]))
    elif d=="video":
        c.user_data["video"]=True
        await q.message.reply_text("موضوع ویدیو، مدت و سبک را بفرستید تا سناریو، شات‌لیست و پرامپت تولید شود. این بخش فایل ویدیو رندر نمی‌کند.")
    elif d=="version":
        await q.message.reply_text("نسخه 0.3 — دریافت نسخه جدید از GitHub با git pull و راه‌اندازی مجدد. آپدیت خودکار فعال نیست.")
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
    if c.user_data.pop("video",False): t="Create a video production plan, shot list, dialogue and generation prompts in Persian: "+t
    messages=history[-20:]+[{"role":"user","content":t}]
    try:
        answer=await request(messages)
        if not answer: return await u.message.reply_text("پاسخ متنی دریافت نشد")
        history.extend([messages[-1],{"role":"assistant","content":answer}]); del history[:-20]; save()
        for i in range(0,len(answer),3500): await u.message.reply_text(answer[i:i+3500])
    except Exception as e:
        await u.message.reply_text("خطای API: "+type(e).__name__)
async def project(u,c):
    if not allowed(u): return
    name=" ".join(c.args).strip()[:80]
    if not name: return await u.message.reply_text("/project NAME")
    state["projects"][state["project"]]=list(history)
    history[:]=state["projects"].get(name,[])
    state["project"]=name
    save()
    await u.message.reply_text("پروژه فعال: "+name)
app=Application.builder().token(TOKEN).build()
app.add_handler(CommandHandler("start",start))
app.add_handler(CommandHandler("project",project))
app.add_handler(CallbackQueryHandler(buttons))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,chat))
if __name__=="__main__": app.run_polling()
