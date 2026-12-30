"""استكشاف بوت تيليگرام بحسابك الشخصي: الأوامر والأزرار والشاشات."""
import asyncio, json, os, re
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.functions.users import GetFullUserRequest

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")
SESSION = BASE / "data" / "account"

# أزرار وأوامر ما ننفذها تلقائياً لأنها ممكن تصرف أو تحذف أو تغيّر شي
DANGER = re.compile(
    r"حذف|مسح|دفع|شراء|اشتري|سحب|تحويل|شحن|تأكيد|تاكيد|موافق|إرسال للكل|اذاعة|إذاعة|حظر|"
    r"delete|remove|pay|buy|purchase|withdraw|transfer|confirm|broadcast|ban|⭐️?\s*\d", re.I)


def make_client():
    api_id, api_hash = os.getenv("API_ID", "").strip(), os.getenv("API_HASH", "").strip()
    if not api_id.isdigit() or not api_hash:
        raise RuntimeError("ضع API_ID و API_HASH داخل .env (من my.telegram.org)")
    SESSION.parent.mkdir(parents=True, exist_ok=True)
    return TelegramClient(str(SESSION), int(api_id), api_hash)


def describe(msg):
    buttons = []
    for row_no, row in enumerate(msg.buttons or []):
        for col_no, b in enumerate(row):
            buttons.append({"text": b.text, "type": type(b.button).__name__.replace("KeyboardButton", "") or "Reply",
                            "row": row_no, "col": col_no, "url": getattr(b.button, "url", None)})
    media = type(msg.media).__name__.replace("MessageMedia", "") if msg.media else None
    return {"text": msg.raw_text or "", "media": media, "buttons": buttons}


def signature(screen):
    return (screen["text"], screen["media"], tuple((b["text"], b["type"]) for b in screen["buttons"]))


class Explorer:
    def __init__(self, client, bot, delay=2.0, max_runs=60, max_depth=3):
        self.client, self.bot = client, bot
        self.delay, self.max_runs, self.max_depth = delay, max_runs, max_depth
        self.screens, self.skipped, self.errors = [], [], []
        self.seen = set()

    async def _recent(self):
        messages = await self.client.get_messages(self.bot, limit=15)
        return {m.id: m for m in messages if not m.out}

    async def _act(self, action):
        """ينفذ إجراء ويرجع الرسائل الجديدة أو المعدلة، مع نص التنبيه المنبثق."""
        before = {i: signature(describe(m)) for i, m in (await self._recent()).items()}
        answer = await action()
        changed, previous = [], None
        for _ in range(5):
            await asyncio.sleep(self.delay)
            now = await self._recent()
            changed = [m for i, m in sorted(now.items()) if before.get(i) != signature(describe(m))]
            current = [(m.id, signature(describe(m))) for m in changed]
            if changed and current == previous:
                break
            previous = current
        return changed, getattr(answer, "message", None) if not hasattr(answer, "id") else None

    async def _replay(self, path):
        """يعيد المسار من أوله لأن البوتات تعدل رسائلها."""
        messages, alert = await self._act(lambda: self.client.send_message(self.bot, path[0]))
        for kind, label in path[1:]:
            if kind == "send":
                messages, alert = await self._act(lambda: self.client.send_message(self.bot, label))
                continue
            found = next(((m, b["row"], b["col"]) for m in reversed(messages)
                          for b in describe(m)["buttons"] if b["text"] == label), None)
            if not found:
                raise LookupError(f"الزر اختفى: {label}")
            m, row, col = found
            messages, alert = await self._act(lambda: m.click(row, col))
        return messages, alert

    async def crawl(self, commands):
        queue = [["/start"]]
        for name in commands:
            if DANGER.search(name):
                self.skipped.append(f"/{name}")
            elif name != "start":
                queue.append([f"/{name}"])
        runs = 0
        while queue and runs < self.max_runs:
            path = queue.pop(0)
            label = " ← ".join([path[0]] + [step[1] for step in path[1:]])
            runs += 1
            try:
                messages, alert = await self._replay(path)
            except FloodWaitError as e:
                self.errors.append(f"تيليگرام طلب انتظار {e.seconds} ثانية، توقف الفحص.")
                break
            except Exception as e:
                self.errors.append(f"{label}: {type(e).__name__}: {e}")
                continue
            if not messages:
                self.screens.append({"path": label, "text": "", "media": None, "buttons": [], "alert": alert})
            for m in messages:
                screen = describe(m)
                key = signature(screen)
                if key in self.seen:
                    self.screens.append({"path": label, "same": True, "text": screen["text"][:80],
                                         "media": None, "buttons": [], "alert": alert})
                    continue
                self.seen.add(key)
                self.screens.append({"path": label, "alert": alert, **screen})
                if len(path) > self.max_depth:
                    continue
                for b in screen["buttons"]:
                    if DANGER.search(b["text"]) or b["type"] not in ("Callback", "Reply"):
                        self.skipped.append(f"{label} ← {b['text']} ({b['type']})")
                    else:
                        kind = "click" if b["type"] == "Callback" else "send"
                        queue.append(path + [(kind, b["text"])])
        if queue:
            self.errors.append(f"بقى {len(queue)} مسار ما انفحص (وصلنا الحد).")


def to_markdown(report):
    out = [f"# تقرير البوت @{report['username']}", f"الاسم: {report['name']}",
           f"التاريخ: {report['date']}", "", "## النبذة", report["about"] or "-",
           "", "## الوصف", report["description"] or "-", "", "## الأوامر المعلنة"]
    out += [f"- /{c['command']} : {c['description']}" for c in report["commands"]] or ["- ماكو"]
    out += ["", "## الشاشات"]
    for s in report["screens"]:
        out += ["", f"### {s['path']}"]
        if s.get("same"):
            out.append(f"(نفس شاشة سابقة: {s['text']})")
        else:
            out.append(s["text"] or "(بدون نص)")
        if s.get("media"):
            out.append(f"وسائط: {s['media']}")
        if s.get("alert"):
            out.append(f"تنبيه منبثق: {s['alert']}")
        out += [f"- زر [صف {b['row'] + 1}] {b['text']} | {b['type']}" + (f" | {b['url']}" if b["url"] else "")
                for b in s["buttons"]]
    out += ["", "## ما انضغط (افحصه يدوياً)"] + [f"- {x}" for x in dict.fromkeys(report["skipped"])]
    out += ["", "## ملاحظات وأخطاء"] + [f"- {x}" for x in report["errors"]]
    return "\n".join(out) + "\n"


async def explore(username, out_dir):
    username = username.strip().split("?")[0].rstrip("/").split("/")[-1].lstrip("@")
    if not re.fullmatch(r"[A-Za-z]\w{2,31}", username):
        raise ValueError("يوزر غير صالح")
    client = make_client()
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("سجل الدخول أولاً: python login.py")
        bot = await client.get_entity(username)
        if not getattr(bot, "bot", False):
            raise ValueError("هذا اليوزر مو بوت")
        full = (await client(GetFullUserRequest(bot))).full_user
        info = full.bot_info
        commands = [{"command": c.command, "description": c.description}
                    for c in (getattr(info, "commands", None) or [])]
        explorer = Explorer(client, bot)
        await explorer.crawl([c["command"] for c in commands])
        report = {"username": username, "name": bot.first_name, "date": datetime.now().isoformat(timespec="minutes"),
                  "about": full.about, "description": getattr(info, "description", None), "commands": commands,
                  "screens": explorer.screens, "skipped": explorer.skipped, "errors": explorer.errors}
    finally:
        await client.disconnect()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md, js = out / f"{username}.md", out / f"{username}.json"
    md.write_text(to_markdown(report), encoding="utf-8")
    js.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return md, js
