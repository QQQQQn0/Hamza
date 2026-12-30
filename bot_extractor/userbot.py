"""Compatibility guard: personal-account automation is intentionally unavailable.

The original root-level login.py and userbot.py files are preserved unchanged.
This module only keeps imports stable and refuses to start a personal session.
"""
from pathlib import Path

SESSION = Path(__file__).resolve().parent.parent / "data" / "account"


def make_client(*args, **kwargs):
    raise RuntimeError(
        "تسجيل جلسة حساب شخصي والتحكم الآلي ببوتات أخرى غير متاح داخل هذا المشروع."
    )


async def explore(*args, **kwargs):
    raise RuntimeError(
        "الفحص العميق بالحساب الشخصي غير مفعّل. استخدم فحص GitHub أو ZIP "
        "أو أرسل نصوص القوائم الظاهرة للتحليل."
    )
