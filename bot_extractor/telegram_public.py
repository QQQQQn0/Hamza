import re
from html.parser import HTMLParser
from urllib.parse import urlparse
import httpx

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")
COMMAND_RE = re.compile(r"(?<![A-Za-z0-9_])\/([A-Za-z][A-Za-z0-9_]{0,31})")

class _MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.title_parts = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            value = attrs.get("content", "").strip()
            if key and value:
                self.meta[key] = value
        elif tag.lower() == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title and data.strip():
            self.title_parts.append(data.strip())

def parse_bot_reference(value):
    value = (value or "").strip()
    if not value:
        raise ValueError("أرسل رابط البوت أو @username.")
    if value.startswith("@"):
        username = value[1:]
    elif "://" in value:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}:
            raise ValueError("الرابط المقبول يكون من t.me فقط، أو أرسل @username.")
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            raise ValueError("الرابط لا يحتوي اسم مستخدم.")
        username = parts[0]
    else:
        username = value
    if not USERNAME_RE.fullmatch(username):
        raise ValueError("اسم المستخدم غير صالح. أرسل رابطاً عاماً مثل https://t.me/example_bot")
    return username

def extract_public_metadata(html):
    parser = _MetaParser()
    parser.feed(html[:1_000_000])
    title = parser.meta.get("og:title") or ( " ".join(parser.title_parts) if parser.title_parts else "")
    description = (parser.meta.get("og:description") or parser.meta.get("description")
                   or parser.meta.get("twitter:description") or "")
    image = parser.meta.get("og:image", "")
    return title[:300], description[:1500], image[:1000]

async def inspect_public_bot(value):
    try:
        username = parse_bot_reference(value)
    except ValueError as exc:
        return f"تعذر بدء الفحص: {exc}"

    url = f"https://t.me/{username}"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; BotExtractorPro/1.0)", "Accept": "text/html"}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=headers) as client:
            async with client.stream("GET", url) as response:
                if response.url.host not in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}:
                    return "أوقف الفحص لأن رابط تيليگرام حوّل إلى نطاق خارجي."
                if response.status_code == 404:
                    return "لم يتم العثور على صفحة عامة لهذا المستخدم."
                if response.status_code >= 400:
                    return f"تعذر جلب صفحة البوت: HTTP {response.status_code}."
                chunks = []
                size = 0
                async for chunk in response.aiter_bytes():
                    remaining = 1_000_000 - size
                    if remaining <= 0:
                        break
                    chunks.append(chunk[:remaining])
                    size += min(len(chunk), remaining)
                    if size >= 1_000_000:
                        break
                html = b"".join(chunks).decode("utf-8", "replace")
    except httpx.TimeoutException:
        return "انتهت مهلة الاتصال بصفحة تيليگرام. جرّب مرة ثانية."
    except httpx.HTTPError:
        return "تعذر الاتصال بصفحة تيليگرام حالياً."

    title, description, image = extract_public_metadata(html)
    text = "\n".join([title, description])
    commands = sorted(set(COMMAND_RE.findall(text)))
    lines = [
        "تقرير استكشاف بوت تيليگرام",
        f"المعرف: @{username}",
        f"الرابط العام: {url}",
        f"عنوان الصفحة: {title or 'غير متاح'}",
        "",
        "الوصف والمعلومات المنشورة:",
        description or "لم تنشر صفحة تيليگرام وصفاً يمكن قراءته.",
        "",
        "الأوامر الظاهرة في المعلومات العامة:",
        *([f"/{command}" for command in commands] if commands else ["لم تظهر أوامر في الصفحة العامة."]),
        "",
        "حدود الفحص:",
        "- هذا فحص لصفحة تيليگرام العامة فقط؛ لا يتصل بحسابك ولا يرسل رسائل إلى البوت الآخر.",
        "- تيليگرام لا يتيح لبوتك فتح محادثة بوت آخر أو الضغط على أزراره تلقائياً.",
        "- لا يمكن تأكيد الوظائف الداخلية أو الأوامر المخفية من الرابط وحده.",
        "- لفحص كل الأوامر بدقة، أرسل سورس المشروع أو ملف ZIP أو قائمة الأوامر المنشورة.",
    ]
    if image:
        lines.insert(4, f"صورة الصفحة: {image}")
    return "\n".join(lines)[:3900]


def analyze_visible_content(content):
    """Summarize only text explicitly supplied by the user from a public bot conversation."""
    content = (content or "")[:20000]
    commands = sorted(set(COMMAND_RE.findall(content)))
    lines = [line.strip(" \\t-•") for line in content.splitlines() if line.strip()]
    unique_lines = list(dict.fromkeys(lines))
    groups = {
        "الحماية والإدارة": ("حظر", "كتم", "طرد", "رفع", "تنزيل", "قفل", "فتح", "تحذير", "منع", "ادمن", "مشرف", "ban", "mute", "kick", "admin", "lock", "warn"),
        "الترفيه والألعاب": ("لعبة", "لعب", "سؤال", "تحدي", "نكتة", "شعر", "اغنية", "game", "quiz", "fun", "joke"),
        "المعلومات والملفات الشخصية": ("ايدي", "معلومات", "رتبة", "صورة", "ملف شخصي", "id", "info", "profile", "photo"),
        "الخدمات والأدوات": ("بحث", "ترجمة", "طقس", "وقت", "رابط", "تحميل", "تحويل", "search", "translate", "download", "weather"),
    }
    categorized = {name: [] for name in groups}
    for line in unique_lines:
        lower = line.lower()
        for name, keywords in groups.items():
            if any(word in lower for word in keywords):
                categorized[name].append(line[:180])
    output = [
        "الأوامر الصريحة التي ظهرت بالنص:",
        *([f"/{cmd}" for cmd in commands] if commands else ["لم تظهر أوامر بصيغة /command."]),
        "",
        "تصنيف الميزات حسب النصوص المستلمة:"
    ]
    found = False
    for name, entries in categorized.items():
        if entries:
            found = True
            output.append(f"\\n{name}:")
            output.extend(f"• {entry}" for entry in entries[:12])
    if not found:
        output.append("لم أجد كلمات كافية لتصنيف الميزات؛ أرسل نصوص قوائم أكثر.")
    output += [
        "",
        f"عدد الأسطر النصية المستلمة: {len(unique_lines)}",
        "",
        "حدود الدقة:",
        "• هذا تحليل للنصوص التي أرسلتها أنت فقط، وليس كشفاً تلقائياً لكل وظائف البوت.",
        "• لا أعتبر الأوامر أو الأزرار غير الظاهرة موجودة أو غير موجودة دون دليل.",
        "• الصور لا تُحلّل حالياً؛ أرسل نص الرسالة أو انسخ أسماء الأزرار."
    ]
    return "\\n".join(output)[:3400]
