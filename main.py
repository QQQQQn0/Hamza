import asyncio, json, logging, os
from pathlib import Path
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from dotenv import load_dotenv
from bot_extractor.github_api import GitHubClient, GitHubError
from bot_extractor.analyzer import inspect_zip
from bot_extractor.telegram_public import inspect_public_bot, analyze_visible_content
from bot_extractor.database import UserDatabase
from bot_extractor.userbot import explore

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("ضع BOT_TOKEN داخل ملف .env")
OWNER_IDS = {int(x) for x in os.getenv("OWNER_IDS", "").replace(" ", "").split(",") if x.isdigit()}
MAX_ZIP_MB = int(os.getenv("MAX_ZIP_MB", "15"))
WORK = Path(os.getenv("WORK_DIR", "work")).resolve()
WORK.mkdir(parents=True, exist_ok=True)
WELCOME_VIDEO = "https://files.catbox.moe/xvxan0.mp4"
FORCE_SUB_FILE = BASE / "force_sub_channels.json"
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("extractor")
bot = Bot(TOKEN)
dp = Dispatcher()
gh = GitHubClient(os.getenv("GITHUB_TOKEN", "").strip())
database = UserDatabase(BASE / "data" / "extractor.sqlite3")

class InputState(StatesGroup):
    search = State()
    repository = State()
    telegram = State()
    telegram_collect = State()
    add_channel = State()

def load_force_sub():
    try:
        data = json.loads(FORCE_SUB_FILE.read_text(encoding="utf-8"))
        return {"enabled": bool(data.get("enabled", False)),
                "channels": data.get("channels", []) if isinstance(data.get("channels", []), list) else []}
    except (OSError, ValueError, TypeError):
        return {"enabled": False, "channels": []}

force_sub = load_force_sub()

def save_force_sub():
    FORCE_SUB_FILE.write_text(json.dumps(force_sub, ensure_ascii=False, indent=2), encoding="utf-8")

def btn(text, callback_data, style="success", icon_id=None):
    kwargs = {"text": text, "callback_data": callback_data, "style": style}
    if icon_id:
        kwargs["icon_custom_emoji_id"] = icon_id
    return InlineKeyboardButton(**kwargs)

def menu(user_id=None):
    rows = [
        [btn("البحث عن مشاريع", "search", "success", "5231012545799666522"),
         btn("فحص مستودع GitHub", "repo", "success", "5282843764451195532")],
        [btn("فحص ملف ZIP", "zip", "success", "5305265301917549162"),
         btn("استكشاف بوت تيليگرام", "telegram", "success", "5443038326535759644")],
        [btn("إدارة الاستضافة", "hosting", "success", "5341715473882955310")]
    ]
    if user_id in OWNER_IDS:
        rows.append([btn("لوحة المطوّر", "devpanel", "success")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def force_sub_keyboard():
    rows = []
    for i, channel in enumerate(force_sub["channels"]):
        url = channel.get("url")
        if url:
            rows.append([InlineKeyboardButton(text=f"اشترك في {channel.get('title') or 'القناة'}", url=url, style="success")])
    rows.append([btn("تحقّق من الاشتراك", "sub_check", "success")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def subscribed(user_id: int) -> bool:
    if not force_sub["enabled"] or not force_sub["channels"]:
        return True
    for channel in force_sub["channels"]:
        try:
            member = await bot.get_chat_member(channel["chat_id"], user_id)
            if member.status in {"creator", "administrator", "member"}:
                continue
            if member.status == "restricted" and getattr(member, "is_member", False):
                continue
            return False
        except Exception:
            log.exception("Subscription check failed for chat %s", channel.get("chat_id"))
            return False
    return True

async def require_subscription_message(message: Message) -> bool:
    if await subscribed(message.from_user.id):
        return True
    await message.answer("🔒 لازم تشترك بكل قنوات الاشتراك الإجباري، وبعدها اضغط «تحقّق من الاشتراك».",
                         reply_markup=force_sub_keyboard())
    return False

async def require_subscription_callback(callback: CallbackQuery) -> bool:
    if await subscribed(callback.from_user.id):
        return True
    await callback.answer("اشترك بكل القنوات أولاً ثم أعد التحقق.", show_alert=True)
    return False

async def send_welcome(message: Message):
    caption = ("<b>Bot Extractor Pro</b>\n\n"
               "أداة للبحث عن مشاريع تيليگرام مفتوحة المصدر وفحص مستودعات GitHub "
               "وتحليل ملفات ZIP دون تشغيلها.\n\n"
               "اختر الخدمة المطلوبة من الأزرار بالأسفل.")
    try:
        await message.answer_video(video=WELCOME_VIDEO, caption=caption,
                                   parse_mode="HTML", reply_markup=menu(message.from_user.id))
    except Exception:
        log.exception("Welcome video send failed; using text fallback")
        await message.answer(caption, parse_mode="HTML", reply_markup=menu(message.from_user.id))

def developer_panel():
    status = "مفعّل" if force_sub["enabled"] else "معطّل"
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn("إضافة قناة", "fs_add", "success"), btn("قائمة القنوات", "fs_list", "success")],
        [btn("إحصائيات المستخدمين والفحوصات", "dev_stats", "success")],
        [btn("تعطيل الاشتراك" if force_sub["enabled"] else "تفعيل الاشتراك", "fs_toggle", "danger" if force_sub["enabled"] else "success")],
        [btn("رجوع للقائمة", "back_menu", "success")]
    ])

@dp.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    database.register(m.from_user)
    if not await require_subscription_message(m):
        return
    await send_welcome(m)

explore_lock = asyncio.Lock()

@dp.message(Command("deep"))
async def deep(m: Message, command: CommandObject, state: FSMContext):
    # يستخدم حسابك الشخصي، لذلك للمالك فقط وبالخاص
    if m.from_user.id not in OWNER_IDS or m.chat.type != "private":
        await m.answer("هذا الأمر للمطوّر فقط.")
        return
    await state.clear()
    if not command.args:
        await m.answer("اكتب: /deep @username_bot")
        return
    if explore_lock.locked():
        await m.answer("أكو فحص شغال، انتظر يخلص.")
        return
    async with explore_lock:
        await m.answer("⏳ أدوس ستارت وأستكشف البوت، ممكن ياخذ عدة دقائق...")
        try:
            for path in await explore(command.args, WORK / "reports"):
                await m.answer_document(FSInputFile(path))
        except Exception as e:
            log.exception("Deep exploration failed")
            await m.answer(f"تعذر الفحص: {e}")

@dp.callback_query(F.data == "sub_check")
async def sub_check(c: CallbackQuery, state: FSMContext):
    if await subscribed(c.from_user.id):
        await c.answer("تم التحقق من اشتراكك.")
        await state.clear()
        await send_welcome(c.message)
    else:
        await c.answer("بعدك مو مشترك بكل القنوات المطلوبة.", show_alert=True)

@dp.callback_query(F.data == "devpanel")
async def devpanel(c: CallbackQuery):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("هذه اللوحة للمطوّر فقط.", show_alert=True)
        return
    status = "مفعّل" if force_sub["enabled"] else "معطّل"
    await c.message.answer(f"⚙️ لوحة المطوّر\nحالة الاشتراك الإجباري: {status}\nعدد القنوات: {len(force_sub['channels'])}",
                           reply_markup=developer_panel())
    await c.answer()

@dp.callback_query(F.data == "dev_stats")
async def dev_stats(c: CallbackQuery):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("هذه الإحصائيات للمطوّر فقط.", show_alert=True)
        return
    users, active, scans, kinds = database.stats()
    labels = {"github_search":"بحث GitHub","repository":"فحص مستودع","telegram_public":"استكشاف بوت","zip":"فحص ZIP"}
    details = "\\n".join(f"• {labels.get(kind, kind)}: {count}" for kind,count in kinds) or "لا توجد فحوصات بعد."
    await c.message.answer(f"📊 إحصائيات المطوّر\\nالمستخدمون المسجلون: {users}\\nالنشطون آخر 7 أيام: {active}\\nإجمالي الفحوصات: {scans}\\n\\n{details}")
    await c.answer()

@dp.callback_query(F.data == "fs_toggle")
async def fs_toggle(c: CallbackQuery):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("غير مسموح.", show_alert=True); return
    force_sub["enabled"] = not force_sub["enabled"]
    save_force_sub()
    status = "مفعّل" if force_sub["enabled"] else "معطّل"
    await c.message.edit_text(f"⚙️ لوحة المطوّر\nحالة الاشتراك الإجباري: {status}\nعدد القنوات: {len(force_sub['channels'])}",
                              reply_markup=developer_panel())
    await c.answer("تم تحديث الحالة.")

@dp.callback_query(F.data == "fs_add")
async def fs_add(c: CallbackQuery, state: FSMContext):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("غير مسموح.", show_alert=True); return
    await state.set_state(InputState.add_channel)
    await c.message.answer("أرسل معرف القناة العامة مثل @channel أو رقم Chat ID. لازم البوت يكون مشرف بالقناة، والقناة لازم تكون قابلة للوصول للبوت.")
    await c.answer()

@dp.message(InputState.add_channel)
async def fs_add_channel(m: Message, state: FSMContext):
    if m.from_user.id not in OWNER_IDS:
        await state.clear()
        await m.answer("هذه الخاصية للمطوّر فقط.")
        return
    raw = (m.text or "").strip()
    if "t.me/" in raw:
        raw = "@" + raw.split("t.me/", 1)[1].strip("/").split("?", 1)[0]
    try:
        chat = await bot.get_chat(raw)
        if any(str(x.get("chat_id")) == str(chat.id) for x in force_sub["channels"]):
            await m.answer("هذه القناة مضافة مسبقاً.")
            await state.clear()
            return
        me = await bot.get_me()
        bot_member = await bot.get_chat_member(chat.id, me.id)
        if bot_member.status not in {"administrator", "creator"}:
            await m.answer("ما أگدر أتحقق من الأعضاء: ارفع البوت مشرف بالقناة أولاً، وبعدها أعد الإضافة.")
            await state.clear()
            return
        username = getattr(chat, "username", None)
        url = f"https://t.me/{username}" if username else getattr(chat, "invite_link", None)
        if not url:
            try:
                url = await bot.export_chat_invite_link(chat.id)
            except Exception:
                url = None
        if not url:
            await m.answer("ما قدرت أحصل رابط دعوة للقناة. تأكد أن البوت مشرف وعنده صلاحية إنشاء روابط الدعوة.")
            await state.clear()
            return
        force_sub["channels"].append({"chat_id": chat.id, "title": chat.title or str(chat.id), "url": url})
        save_force_sub()
        await m.answer(f"تمت إضافة القناة: {chat.title or chat.id}\nعدد القنوات: {len(force_sub['channels'])}",
                       reply_markup=developer_panel())
    except Exception as e:
        log.exception("Could not add force-sub channel")
        await m.answer("تعذرت إضافة القناة. تأكد من المعرف وأن البوت مشرف فيها، ثم جرّب مرة ثانية.")
    finally:
        await state.clear()

@dp.callback_query(F.data == "fs_list")
async def fs_list(c: CallbackQuery):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("غير مسموح.", show_alert=True); return
    if not force_sub["channels"]:
        await c.message.answer("ماكو قنوات مضافة حالياً.", reply_markup=developer_panel())
    else:
        rows = []
        for channel in force_sub["channels"]:
            rows.append([btn(f"حذف: {channel.get('title', 'قناة')}"[:60], f"fs_del:{channel['chat_id']}", "danger")])
        rows.append([btn("رجوع", "devpanel", "success")])
        await c.message.answer("قنوات الاشتراك الإجباري:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await c.answer()

@dp.callback_query(F.data.startswith("fs_del:"))
async def fs_delete(c: CallbackQuery):
    if c.from_user.id not in OWNER_IDS:
        await c.answer("غير مسموح.", show_alert=True); return
    chat_id = c.data.split(":", 1)[1]
    old = len(force_sub["channels"])
    force_sub["channels"] = [x for x in force_sub["channels"] if str(x.get("chat_id")) != chat_id]
    save_force_sub()
    await c.answer("تم حذف القناة." if len(force_sub["channels"]) < old else "القناة غير موجودة.")
    await c.message.answer("تم تحديث قائمة القنوات.", reply_markup=developer_panel())

@dp.callback_query(F.data == "back_menu")
async def back_menu(c: CallbackQuery):
    await c.message.answer("القائمة الرئيسية:", reply_markup=menu(c.from_user.id))
    await c.answer()

@dp.callback_query(F.data.in_({"search", "repo", "zip", "telegram"}))
async def choose(c: CallbackQuery, state: FSMContext):
    if not await require_subscription_callback(c):
        return
    states = {
        "search": (InputState.search, "أرسل وصف المشروع للبحث عنه في GitHub."),
        "repo": (InputState.repository, "أرسل اسم المستودع بصيغة owner/repository."),
        "telegram": (InputState.telegram, "أرسل رابط البوت مثل https://t.me/example_bot أو @username حتى أفحص معلوماته العامة."),
        "zip": (None, f"أرسل ملف ZIP. الحد الأقصى {MAX_ZIP_MB} MB.")
    }
    target, prompt = states[c.data]
    if target:
        await state.set_state(target)
    else:
        await state.clear()
    await c.message.answer(prompt)
    await c.answer()

@dp.callback_query(F.data == "hosting")
async def hosting(c: CallbackQuery):
    if not await require_subscription_callback(c):
        return
    if c.from_user.id not in OWNER_IDS:
        await c.answer("هذه الخدمة للمطوّر فقط.", show_alert=True)
        return
    await c.message.answer("إدارة الاستضافة\nالفحص السابق أكد توفر Python وpip وvenv وGit. نشر وتشغيل مشاريع خارجية يحتاج مشغّلاً معزولاً ومستخدماً محدود الصلاحيات. لا يتم تشغيل ZIP مجهول تلقائياً.")
    await c.answer()

@dp.message(InputState.search)
async def search(m: Message, state: FSMContext):
    if not await require_subscription_message(m):
        return
    q = (m.text or "").strip()
    database.record_scan(m.from_user, "github_search")
    await state.clear()
    try:
        items = await gh.search_repositories(q)
        if not items:
            await m.answer("ما لقيت نتائج مطابقة.")
            return
        lines = ["نتائج GitHub:"]
        for x in items[:8]:
            lines.append(f"\n• {x.get('full_name')} | ⭐ {x.get('stargazers_count', 0)}\n{x.get('html_url')}\n{x.get('description') or 'بدون وصف'}")
        await m.answer("\n".join(lines)[:3900], disable_web_page_preview=True)
    except GitHubError as e:
        await m.answer(f"تعذر البحث: {e}")

@dp.message(InputState.repository)
async def repository(m: Message, state: FSMContext):
    if not await require_subscription_message(m):
        return
    name = (m.text or "").strip()
    database.record_scan(m.from_user, "repository")
    await state.clear()
    try:
        await m.answer((await gh.inspect_repository(name))[:3900], disable_web_page_preview=True)
    except GitHubError as e:
        await m.answer(f"تعذر الفحص: {e}")

@dp.message(InputState.telegram)
async def telegram_info(m: Message, state: FSMContext):
    if not await require_subscription_message(m):
        return
    value = (m.text or "").strip()
    database.record_scan(m.from_user, "telegram_public")
    await state.clear()
    status = await m.answer("⏳ أفحص صفحة البوت العامة وأجمع المعلومات المنشورة...")
    report = await inspect_public_bot(value)
    await status.edit_text(report, disable_web_page_preview=True)
    try:
        from bot_extractor.telegram_public import parse_bot_reference
        username = parse_bot_reference(value)
    except ValueError:
        return
    await state.update_data(target=username, visible_parts=[])
    await state.set_state(InputState.telegram_collect)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [btn("إنهاء التحليل وإصدار التقرير", "telegram_done", "success")],
        [btn("إلغاء الفحص", "telegram_cancel", "danger")]
    ])
    await m.answer(
        "📥 <b>المرحلة الثانية: تحليل المحتوى الظاهر</b>\n"
        "افتح البوت المستهدف بنفسك وأرسل هنا رسائله أو انسخ نصوص القوائم والأزرار.\n"
        "أرسل أكثر من رسالة إذا تحتاج، ثم اضغط «إنهاء التحليل».\n"
        "مجرد اليوزر يكشف المعلومات العامة فقط، ولا يكشف القوائم الداخلية تلقائياً.",
        parse_mode="HTML", reply_markup=keyboard
    )

@dp.callback_query(F.data == "telegram_done")
async def telegram_done(c: CallbackQuery, state: FSMContext):
    if await state.get_state() != InputState.telegram_collect.state:
        await c.answer("ماكو فحص تفاعلي مفتوح.", show_alert=True)
        return
    data = await state.get_data()
    chunks = data.get("visible_parts", [])
    if not chunks:
        await c.answer("أرسل رسالة أو نص من البوت أولاً.", show_alert=True)
        return
    supplied_text = "\n\n".join(chunks)
    report = analyze_visible_content(supplied_text)
    username = data.get("target", "غير معروف")
    await state.clear()

    reports_dir = WORK / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    safe_username = "".join(ch for ch in username if ch.isalnum() or ch == "_")[:32] or "bot"
    stem = f"telegram_{safe_username}_{c.from_user.id}"
    md_path = reports_dir / f"{stem}.md"
    json_path = reports_dir / f"{stem}.json"
    markdown = (
        f"# تقرير تحليل بوت تيليگرام: @{username}\\n\\n"
        "## ملخص التحليل\\n\\n" + report +
        "\\n\\n## النصوص التي زوّدنا بها المستخدم\\n\\n" +
        "\\n\\n---\\n\\n".join(chunks) +
        "\\n\\n> هذا التقرير مبني على النصوص الظاهرة التي أرسلها المستخدم، "
        "ولا يدّعي كشف القوائم أو الوظائف المخفية."
    )
    payload = {
        "username": username,
        "source": "user_supplied_visible_text",
        "text_parts": chunks,
        "analysis": report,
        "limitations": [
            "Only user-supplied visible text was analyzed.",
            "Hidden menus and unprovided bot behavior are not inferred.",
            "No personal Telegram account session was used."
        ]
    }
    md_path.write_text(markdown, encoding="utf-8")
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    await c.message.answer(
        f"📋 اكتمل تحليل @{username}. أرفقت تقرير Markdown وJSON.",
        disable_web_page_preview=True
    )
    await c.message.answer_document(FSInputFile(md_path), caption="التقرير المقروء (Markdown)")
    await c.message.answer_document(FSInputFile(json_path), caption="البيانات المنظمة (JSON)")
    await c.answer("اكتمل التحليل.")

@dp.callback_query(F.data == "telegram_cancel")
async def telegram_cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("تم إلغاء الفحص التفاعلي.", reply_markup=menu(c.from_user.id))
    await c.answer("تم الإلغاء.")

@dp.message(InputState.telegram_collect)
async def telegram_collect_message(m: Message, state: FSMContext):
    if not await require_subscription_message(m):
        return
    text_part = (m.text or m.caption or "").strip()
    if not text_part:
        await m.answer("أرسل رسالة نصية من البوت أو انسخ نص القائمة. الصور وحدها حالياً ما تنقري.")
        return
    data = await state.get_data()
    parts = data.get("visible_parts", [])
    if len(parts) >= 30 or sum(len(x) for x in parts) + len(text_part) > 20000:
        await m.answer("وصلنا الحد المسموح للمحتوى. اضغط إنهاء التحليل لإصدار التقرير.")
        return
    parts.append(text_part[:4000])
    await state.update_data(visible_parts=parts)
    await m.answer(f"تم استلام النص ({len(parts)}/30). أرسل نصوصاً إضافية أو اضغط إنهاء التحليل.")

@dp.message(F.document)
async def zip_upload(m: Message):
    if not await require_subscription_message(m):
        return
    doc = m.document
    if not doc.file_name or not doc.file_name.lower().endswith(".zip"):
        await m.answer("أرسل ملف ZIP فقط.")
        return
    if doc.file_size and doc.file_size > MAX_ZIP_MB * 1024 * 1024:
        await m.answer("حجم الملف أكبر من الحد المسموح.")
        return
    database.record_scan(m.from_user, "zip")
    dest = WORK / f"upload_{m.from_user.id}_{doc.file_unique_id}.zip"
    try:
        await bot.download(doc, destination=dest)
        await m.answer(inspect_zip(dest)[:3900])
    except Exception:
        log.exception("ZIP inspection failed")
        await m.answer("تعذر فحص الملف. تأكد أنه ZIP صالح.")
    finally:
        dest.unlink(missing_ok=True)

@dp.message()
async def fallback(m: Message, state: FSMContext):
    if not await require_subscription_message(m):
        return
    if await state.get_state():
        await m.answer("أرسل النص المطلوب أو /start للإلغاء.")
    else:
        await m.answer("استخدم الأزرار أو /start لعرض القائمة.")

async def main():
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
