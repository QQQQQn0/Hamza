import re
import zipfile
from pathlib import PurePosixPath

MAX_FILES = 2500
MAX_TOTAL = 150 * 1024 * 1024
MAX_TEXT = 512 * 1024
TEXT_EXT = {".py", ".js", ".ts", ".php", ".go", ".rs", ".java", ".kt", ".md", ".txt", ".json", ".yml", ".yaml", ".toml"}

COMMAND_PATTERNS = [
    re.compile(r"""Command\(\s*["']/?([A-Za-z][\w-]*)"""),
    re.compile(r"""commands?\s*[:=]\s*["']/?([A-Za-z][\w-]*)"""),
    re.compile(r"""(?<!\w)(/[A-Za-z][\w-]*)"""),
]
BUTTON_PATTERN = re.compile(r"""text\s*=\s*["']([^"']{1,80})["']""")

def inspect_zip(path):
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_FILES:
                return "الملف يحتوي عدداً كبيراً جداً من العناصر."
            if sum(item.file_size for item in infos) > MAX_TOTAL:
                return "الحجم بعد فك الضغط يتجاوز الحد المسموح."

            paths, commands, buttons, readmes = [], set(), set(), []
            for item in infos:
                entry = PurePosixPath(item.filename)
                if entry.is_absolute() or ".." in entry.parts:
                    return "تم رفض الأرشيف لاحتوائه على مسار غير آمن."
                if item.is_dir():
                    continue

                paths.append(item.filename)
                if entry.suffix.lower() not in TEXT_EXT or item.file_size > MAX_TEXT:
                    continue

                try:
                    source = archive.read(item).decode("utf-8", "ignore")
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    continue

                for pattern in COMMAND_PATTERNS:
                    commands.update(match.group(1) for match in pattern.finditer(source))
                buttons.update(match.group(1) for match in BUTTON_PATTERN.finditer(source))

                if entry.name.lower() in {"readme.md", "readme.txt"}:
                    readmes.append(source[:3500])

            output = [
                "نتيجة فحص ZIP",
                f"عدد الملفات: {len(paths)}",
                "",
                "هيكل المشروع:",
                *paths[:120],
                "",
                "أوامر محتملة:",
                *(sorted(commands)[:100] or ["لم يتم العثور على أوامر واضحة"]),
                "",
                "نصوص أزرار محتملة:",
                *(sorted(buttons)[:80] or ["لم يتم العثور على نصوص أزرار واضحة"]),
            ]
            if readmes:
                output += ["", "README:", readmes[0]]
            output += ["", "ملاحظة: التحليل ثابت وتقريبي؛ لا يتم تشغيل الملفات."]
            return "\n".join(output)
    except zipfile.BadZipFile:
        return "الملف ليس ZIP صالحاً."
