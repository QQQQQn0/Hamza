import re, stat, zipfile
from pathlib import PurePosixPath
MAX_FILES=2500
MAX_TOTAL=150*1024*1024
MAX_TEXT=512*1024
TEXT_EXT={".py",".js",".ts",".php",".go",".rs",".java",".kt",".md",".txt",".json",".yml",".yaml",".toml"}
COMMAND_PATTERNS=[
 re.compile(r"""Command\(\s*["']/?([A-Za-z][\w-]*)"""),
 re.compile(r"""commands?\s*[:=]\s*["']/?([A-Za-z][\w-]*)"""),
 re.compile(r"""(?<!\w)(/[A-Za-z][\w-]*)""")]
BUTTON_PATTERN=re.compile(r"""text\s*=\s*["']([^"']{1,80})["']""")

def inspect_zip(path):
 try:
  with zipfile.ZipFile(path) as z:
   infos=z.infolist()
   if len(infos)>MAX_FILES: return "مرفوض: عدد الملفات أكبر من الحد."
   if sum(i.file_size for i in infos)>MAX_TOTAL: return "مرفوض: الحجم بعد فك الضغط أكبر من الحد."
   paths=[]; commands=set(); buttons=set(); readmes=[]
   for item in infos:
    name=item.filename.replace("\\","/")
    p=PurePosixPath(name); mode=item.external_attr>>16
    if p.is_absolute() or ".." in p.parts or (mode and stat.S_ISLNK(mode)):
     return "مرفوض: الأرشيف يحتوي مساراً غير آمن أو رابطاً رمزياً."
    if item.is_dir(): continue
    paths.append(name)
    if p.suffix.lower() not in TEXT_EXT or item.file_size>MAX_TEXT: continue
    try: source=z.read(item).decode("utf-8","ignore")
    except (OSError,RuntimeError,zipfile.BadZipFile): continue
    for pattern in COMMAND_PATTERNS: commands.update(m.group(1) for m in pattern.finditer(source))
    buttons.update(m.group(1) for m in BUTTON_PATTERN.finditer(source))
    if p.name.lower() in {"readme.md","readme.txt"}: readmes.append(source[:3000])
   out=["نتيجة فحص ZIP",f"عدد الملفات: {len(paths)}","","هيكل المشروع:",*(paths[:100] or ["لا توجد ملفات."]),
        "","أوامر محتملة:",*(sorted(commands)[:80] or ["لم يتم العثور على أوامر واضحة."]),
        "","نصوص أزرار محتملة:",*(sorted(buttons)[:60] or ["لم يتم العثور على أزرار واضحة."])]
   if readmes: out += ["","README:",readmes[0]]
   out += ["","ملاحظة: التحليل تقريبي ولا يشغّل الملفات."]
   return "\n".join(out)
 except (zipfile.BadZipFile,OSError): return "الملف ليس ZIP صالحاً أو تعذرت قراءته."
