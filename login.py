"""تسجيل دخول حسابك الشخصي (مرة واحدة) عن طريق QR أو رقم الهاتف."""
import asyncio, getpass, os
import qrcode
from telethon.errors import SessionPasswordNeededError
from bot_extractor.userbot import make_client, SESSION


async def login_qr(client):
    qr = await client.qr_login()
    while True:
        print("\nمن تلفونك: الإعدادات ← الأجهزة ← ربط جهاز، وامسح الكود:\n")
        code = qrcode.QRCode(border=2)
        code.add_data(qr.url)
        code.print_ascii(invert=True)
        try:
            await qr.wait(timeout=30)
            return
        except asyncio.TimeoutError:
            await qr.recreate()
        except SessionPasswordNeededError:
            await client.sign_in(password=getpass.getpass("رمز التحقق بخطوتين: "))
            return


async def main():
    client = make_client()
    await client.connect()
    try:
        if not await client.is_user_authorized():
            choice = input("1) باركود QR\n2) رقم الهاتف\nاختر: ").strip()
            if choice == "1":
                await login_qr(client)
            else:
                await client.start(
                    phone=lambda: input("الرقم مع رمز الدولة (+964...): "),
                    code_callback=lambda: input("الكود: "),
                    password=lambda: getpass.getpass("رمز التحقق بخطوتين: "))
        me = await client.get_me()
        print(f"تم الدخول: {me.first_name} ({me.id})")
        path = SESSION.with_suffix(".session")
        if path.exists():
            os.chmod(path, 0o600)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
