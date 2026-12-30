import html
from datetime import datetime, timezone


def _unique_lines(text):
    return list(dict.fromkeys(line.strip(" \\t-•") for line in (text or "").splitlines() if line.strip()))


def build_report(username, text_parts, page_report=""):
    lines = _unique_lines("\\n\\n".join(text_parts or []))
    commands = sorted({word.strip(".,:;()[]") for line in lines for word in line.split() if word.startswith("/") and len(word) > 1})
    buttons = [line[:160] for line in lines if len(line) <= 160 and not line.startswith("/")][:120]
    groups = {
        "الحماية والإدارة": ("حظر", "كتم", "طرد", "رفع", "تنزيل", "قفل", "فتح", "تحذير", "منع", "ادمن", "مشرف", "ban", "mute", "kick", "admin", "lock", "warn"),
        "الترفيه والألعاب": ("لعبة", "لعب", "سؤال", "تحدي", "نكتة", "شعر", "اغنية", "game", "quiz", "fun", "joke"),
        "المعلومات والملف الشخصي": ("ايدي", "معلومات", "رتبة", "صورة", "ملف شخصي", "id", "info", "profile", "photo"),
        "الخدمات والأدوات": ("بحث", "ترجمة", "طقس", "وقت", "رابط", "تحميل", "تحويل", "search", "translate", "download", "weather"),
    }
    categorized = {name: [line for line in lines if any(k in line.lower() for k in keys)] for name, keys in groups.items()}
    return {
        "report_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "bot": {"username": username, "public_url": f"https://t.me/{username}", "public_page_observation": page_report},
        "evidence": {"source": "user_supplied_visible_text", "message_count": len(text_parts or []), "line_count": len(lines)},
        "commands_and_shortcuts": commands,
        "button_and_menu_text_candidates": buttons,
        "feature_categories": categorized,
        "raw_text_parts": text_parts or [],
        "project_structure": {"status": "not_observed_without_source", "note": "ارفع سورس البوت أو ZIP حتى يمكن تحليل الملفات والهيكل البرمجي."},
        "limitations": [
            "التقرير مبني على صفحة عامة ونصوص مرئية زوّدنا بها المستخدم فقط.",
            "الأسطر المرشحة ليست إثباتاً بأنها أزرار فعلية أو قابلة للضغط.",
            "لا يمكن استكشاف القوائم المخفية أو callbacks تلقائياً من خلال Bot API.",
            "لا يتم استخدام جلسة حساب تيليگرام شخصي أو الضغط الآلي على بوتات أخرى.",
            "تحليل الصور وOCR غير متاح في هذا المسار."
        ]
    }


def render_markdown(data):
    bot = data["bot"]
    out = [
        f"# تقرير بوت تيليگرام: @{bot['username']}", "",
        f"- الرابط: {bot['public_url']}",
        f"- وقت الإنشاء: {data['generated_at']}",
        f"- عدد المقاطع: {data['evidence']['message_count']}",
        f"- عدد الأسطر: {data['evidence']['line_count']}", "",
        "## معلومات الصفحة العامة", bot.get("public_page_observation") or "لم تتوفر معلومات إضافية.", "",
        "## الأوامر والاختصارات",
        *([f"- {x}" for x in data["commands_and_shortcuts"]] or ["- لم تظهر أوامر صريحة."]), "",
        "## نصوص القوائم والأزرار المرشحة",
        *([f"- {x}" for x in data["button_and_menu_text_candidates"]] or ["- لم تظهر نصوص مرشحة."]), "",
        "## تصنيف الميزات"
    ]
    for name, entries in data["feature_categories"].items():
        out += [f"### {name}", *([f"- {x}" for x in entries] or ["- لا توجد أدلة نصية كافية."]), ""]
    out += ["## الهيكل البرمجي", data["project_structure"]["note"], "", "## النصوص الأصلية"]
    for i, part in enumerate(data["raw_text_parts"], 1):
        out += [f"### المقطع {i}", part, ""]
    out += ["## حدود التقرير", *[f"- {x}" for x in data["limitations"]]]
    return "\\n".join(out) + "\\n"


def render_html(data):
    def esc(value):
        return html.escape(str(value), quote=True)
    bot = data["bot"]
    sections = [
        ("هوية البوت", f"<p><b>@{esc(bot['username'])}</b></p><p><a href='{esc(bot['public_url'])}'>{esc(bot['public_url'])}</a></p>"),
        ("صفحة تيليگرام العامة", f"<pre>{esc(bot.get('public_page_observation') or 'غير متاح')}</pre>"),
        ("الأوامر والاختصارات", "<ul>" + "".join(f"<li><code>{esc(x)}</code></li>" for x in data["commands_and_shortcuts"]) + "</ul>"),
        ("نصوص القوائم والأزرار المرشحة", "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in data["button_and_menu_text_candidates"]) + "</ul>")
    ]
    for name, entries in data["feature_categories"].items():
        sections.append((name, "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in entries) + "</ul>"))
    sections.append(("الهيكل البرمجي", f"<p>{esc(data['project_structure']['note'])}</p>"))
    sections.append(("النصوص الأصلية", "".join(f"<details><summary>المقطع {i}</summary><pre>{esc(part)}</pre></details>" for i, part in enumerate(data["raw_text_parts"], 1))))
    sections.append(("حدود التقرير", "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in data["limitations"]) + "</ul>"))
    body = "".join(f"<section><h2>{title}</h2>{content}</section>" for title, content in sections)
    return f"<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>تقرير @{esc(bot['username'])}</title><style>body{{font-family:Tahoma,Arial,sans-serif;background:#101827;color:#e8eef8;margin:0;padding:24px;line-height:1.8}}main{{max-width:900px;margin:auto}}header,section{{background:#192638;border:1px solid #30435a;border-radius:14px;padding:18px;margin:14px 0}}h1,h2{{color:#8dc5ff}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#0e1724;padding:12px;border-radius:8px}}a{{color:#8dc5ff}}li{{margin:5px 0}}code{{direction:ltr;unicode-bidi:embed}}summary{{cursor:pointer}}</style></head><body><main><header><h1>تقرير بوت تيليگرام</h1><p>@{esc(bot['username'])}</p><p>تاريخ التقرير: {esc(data['generated_at'])}</p><p>المقاطع: {data['evidence']['message_count']} | الأسطر: {data['evidence']['line_count']}</p></header>{body}</main></body></html>"
