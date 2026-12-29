import asyncio, logging, os
from pathlib import Path
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv
from bot_extractor.github_api import GitHubClient, GitHubError
from bot_extractor.analyzer import inspect_zip

load_dotenv(Path(__file__).with_name(".env"))
TOKEN=os.getenv("BOT_TOKEN","").strip()
if not TOKEN: raise RuntimeError("ضع BOT_TOKEN داخل ملف .env")
OWNER_IDS={int(x) for x in os.getenv("OWNER_IDS","").replace(" ","").split(",") if x.isdigit()}
MAX_ZIP_MB=int(os.getenv("MAX_ZIP_MB","15"))
WORK=Path(os.getenv("WORK_DIR","work")).resolve(); WORK.mkdir(parents=True,exist_ok=True)
WELCOME_VIDEO="https://files.catbox.moe/xvxan0.mp4"
logging.basicConfig(level=logging.INFO)
log=logging.getLogger("extractor")
bot=Bot(TOKEN); dp=Dispatcher(); gh=GitHubClient(os.getenv("GITHUB_TOKEN","").strip())

class InputState(StatesGroup):
    search=State()
    repository=State()
    telegram=State()

# 3MH TECHNOLOGIES | t.me/j49_c | 3mh.pages.dev
def btn(text, callback_data, style, icon_id):
    return InlineKeyboardButton(text=text, callback_data=callback_data,
                                style=style, icon_custom_emoji_id=icon_id)

def menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn("البحث عن مشاريع", "search", "primary", "5231012545799666522")],
        [btn("فحص مستودع GitHub", "repo", "primary", "5282843764451195532")],
        [btn("فحص ملف ZIP", "zip", "primary", "5305265301917549162")],
        [btn("معلومات بوت تيليگرام", "telegram", "primary", "5443038326535759644")],
        [btn("إدارة الاستضافة", "hosting", "primary", "5341715473882955310")]])

@dp.message(CommandStart())
async def start(m:Message,state:FSMContext):
    await state.clear()
    caption = ("<b>Bot Extractor Pro</b>\\n\\n"
               "أداة للبحث عن مشاريع تيليگرام مفتوحة المصدر وفحص مستودعات GitHub "
               "وتحليل ملفات ZIP دون تشغيلها.\\n\\n"
               "اختر الخدمة المطلوبة من الأزرار بالأسفل.")
    try:
        await m.answer_video(video=WELCOME_VIDEO, caption=caption,
                             parse_mode="HTML", reply_markup=menu())
    except Exception:
        log.exception("Welcome video send failed; using text fallback")
        await m.answer(caption, parse_mode="HTML", reply_markup=menu())

@dp.callback_query(F.data.in_({"search","repo","zip","telegram"}))
async def choose(c:CallbackQuery,state:FSMContext):
    states={"search":(InputState.search,"أرسل وصف المشروع للبحث عنه في GitHub."),
            "repo":(InputState.repository,"أرسل اسم المستودع بصيغة owner/repository."),
            "telegram":(InputState.telegram,"أرسل اسم المستخدم العام مثل @username."),
            "zip":(None,f"أرسل ملف ZIP. الحد الأقصى {MAX_ZIP_MB} MB.")}
    target,prompt=states[c.data]
    if target: await state.set_state(target)
    else: await state.clear()
    await c.message.answer(prompt); await c.answer()

@dp.callback_query(F.data=="hosting")
async def hosting(c:CallbackQuery):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("هذه الخدمة للمالك فقط.",show_alert=True); return
    await c.message.answer("إدارة الاستضافة\nالفحص السابق أكد توفر Python وpip وvenv وGit. نشر وتشغيل مشاريع خارجية يحتاج مشغّلاً معزولاً ومستخدماً محدود الصلاحيات. لا يتم تشغيل ZIP مجهول تلقائياً ولم يتم إجراء أي تغيير على السيرفر.")
    await c.answer()

@dp.message(InputState.search)
async def search(m:Message,state:FSMContext):
    q=(m.text or "").strip(); await state.clear()
    try:
        items=await gh.search_repositories(q)
        if not items: await m.answer("ما لقيت نتائج مطابقة."); return
        lines=["نتائج GitHub:"]
        for x in items[:8]: lines.append(f"\n• {x.get('full_name')} | ⭐ {x.get('stargazers_count',0)}\n{x.get('html_url')}\n{x.get('description') or 'بدون وصف'}")
        await m.answer("\n".join(lines)[:3900],disable_web_page_preview=True)
    except GitHubError as e: await m.answer(f"تعذر البحث: {e}")

@dp.message(InputState.repository)
async def repository(m:Message,state:FSMContext):
    name=(m.text or "").strip(); await state.clear()
    try: await m.answer((await gh.inspect_repository(name))[:3900],disable_web_page_preview=True)
    except GitHubError as e: await m.answer(f"تعذر الفحص: {e}")

@dp.message(InputState.telegram)
async def telegram_info(m:Message,state:FSMContext):
    await state.clear(); username=(m.text or "").strip().lstrip("@")
    if not username or not username.replace("_","").isalnum():
        await m.answer("اسم المستخدم غير صالح."); return
    await m.answer(f"@{username}\nلا يمكن استخراج سورس بوت خاص أو قواعد بياناته أو قوائمه المخفية من اسم المستخدم وحده.")

@dp.message(F.document)
async def zip_upload(m:Message):
    doc=m.document
    if not doc.file_name or not doc.file_name.lower().endswith(".zip"):
        await m.answer("أرسل ملف ZIP فقط."); return
    if doc.file_size and doc.file_size>MAX_ZIP_MB*1024*1024:
        await m.answer("حجم الملف أكبر من الحد المسموح."); return
    dest=WORK/f"upload_{m.from_user.id}_{doc.file_unique_id}.zip"
    try:
        await bot.download(doc,destination=dest)
        await m.answer(inspect_zip(dest)[:3900])
    except Exception:
        log.exception("ZIP inspection failed"); await m.answer("تعذر فحص الملف. تأكد أنه ZIP صالح.")
    finally: dest.unlink(missing_ok=True)

@dp.message()
async def fallback(m:Message,state:FSMContext):
    if await state.get_state(): await m.answer("أرسل النص المطلوب أو /start للإلغاء.")
    else: await m.answer("استخدم الأزرار أو /start لعرض القائمة.")

async def main():
    try: await dp.start_polling(bot)
    finally: await bot.session.close()

if __name__=="__main__": asyncio.run(main())
