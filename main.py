import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from bot_extractor.github_api import GitHubClient
from bot_extractor.analyzer import inspect_zip

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "")
if not TOKEN:
    raise RuntimeError("ضع BOT_TOKEN داخل ملف .env")

bot = Bot(TOKEN)
dp = Dispatcher()
gh = GitHubClient(os.getenv("GITHUB_TOKEN", ""))
WORK = Path("work")
WORK.mkdir(exist_ok=True)

def menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="بحث عن بوتات GitHub", callback_data="search_help")],
        [InlineKeyboardButton(text="فحص مستودع GitHub", callback_data="repo_help")],
        [InlineKeyboardButton(text="فحص ملف ZIP", callback_data="zip_help")],
        [InlineKeyboardButton(text="فحص معلومات بوت تيليگرام", callback_data="tg_help")],
        [InlineKeyboardButton(text="إدارة الاستضافة", callback_data="hosting")],
    ])

@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(
        "【 Bot Extractor Pro 】\\n\\n"
        "أداة للبحث عن مشاريع بوتات تيليگرام مفتوحة المصدر وفحص ملفاتها وتحليل أوامرها وأزرارها.\\n"
        "تستطيع أيضاً فحص معلومات تيليگرام العامة وإدارة تجهيزات الاستضافة.",
        reply_markup=menu()
    )

@dp.callback_query(F.data == "search_help")
async def search_help(c: CallbackQuery):
    await c.message.answer("أرسل: بحث ثم وصف المشروع.\\nمثال: بحث بوت حماية مجموعات تيليگرام")
    await c.answer()

@dp.callback_query(F.data == "repo_help")
async def repo_help(c: CallbackQuery):
    await c.message.answer("أرسل: مستودع owner/repository\\nمثال: مستودع octocat/Hello-World")
    await c.answer()

@dp.callback_query(F.data == "zip_help")
async def zip_help(c: CallbackQuery):
    await c.message.answer("أرسل ملف ZIP للمشروع، وسأفحص بنيته ونصوص الأوامر والأزرار دون تشغيله.")
    await c.answer()

@dp.callback_query(F.data == "tg_help")
async def tg_help(c: CallbackQuery):
    await c.message.answer("أرسل: بوت @username\\nتنبيه: اسم المستخدم لا يتيح الوصول إلى السورس أو القوائم المخفية.")
    await c.answer()

@dp.callback_query(F.data == "hosting")
async def hosting(c: CallbackQuery):
    await c.message.answer(
        "إدارة الاستضافة المحلية\\n"
        "السيرفر الحالي يحتاج إعداد مدير تشغيل معزول قبل نشر مشاريع غير موثوقة.\\n"
        "الفحص الأولي الذي أجريته يثبت توفر Python وpip وvenv وGit، "
        "لكن لم يتم بعد إعداد خدمة النشر أو تشغيل أي مشروع."
    )
    await c.answer()

@dp.message(F.document)
async def zip_upload(m: Message):
    doc = m.document
    if not doc.file_name.lower().endswith(".zip"):
        await m.answer("ارسل ملف ZIP فقط.")
        return
    if doc.file_size and doc.file_size > int(os.getenv("MAX_ZIP_MB", "15")) * 1024 * 1024:
        await m.answer("حجم الملف أكبر من الحد المسموح.")
        return
    dest = WORK / f"upload_{m.from_user.id}.zip"
    await bot.download(doc, destination=dest)
    report = inspect_zip(dest)
    await m.answer(report[:3900])

@dp.message()
async def text_commands(m: Message):
    t = (m.text or "").strip()
    if t.startswith("بحث "):
        q = t[4:].strip()
        try:
            results = await gh.search_repositories(q)
            if not results:
                await m.answer("ما لقيت مستودعات مطابقة.")
            else:
                out = ["نتائج GitHub:"]
                for x in results[:8]:
                    out.append(f"• {x.get('full_name')} — ⭐ {x.get('stargazers_count',0)}\\n{x.get('html_url')}\\n{x.get('description') or 'بدون وصف'}")
                await m.answer("\\n\\n".join(out)[:3900])
        except Exception as e:
            await m.answer(f"تعذر البحث حالياً: {type(e).__name__}")
    elif t.startswith("مستودع "):
        name = t[8:].strip()
        try:
            data = await gh.inspect_repository(name)
            await m.answer(data[:3900])
        except Exception as e:
            await m.answer(f"تعذر الفحص: {type(e).__name__}")
    elif t.startswith("بوت @"):
        await m.answer("الفحص عبر اسم المستخدم يقتصر على المعلومات العامة التي يسمح Telegram Bot API بعرضها. لا يمكن استخراج السورس أو الأسرار أو القوائم المخفية من الاسم وحده.")
    else:
        await m.answer("استخدم الأزرار أو اكتب: بحث / مستودع / بوت @username")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
