import zipfile
from bot_extractor.analyzer import inspect_zip

def test_inspect_zip(tmp_path):
 p=tmp_path/"sample.zip"
 with zipfile.ZipFile(p,"w") as z: z.writestr("main.py",'Command("start")\nInlineKeyboardButton(text="قائمة")')
 report=inspect_zip(p)
 assert "main.py" in report and "start" in report and "قائمة" in report

def test_reject_parent_path(tmp_path):
 p=tmp_path/"bad.zip"
 with zipfile.ZipFile(p,"w") as z: z.writestr("../escape.py","bad")
 assert "مساراً غير آمن" in inspect_zip(p)
