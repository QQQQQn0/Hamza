from bot_extractor.telegram_public import parse_bot_reference, extract_public_metadata

def test_parse_bot_reference():
    assert parse_bot_reference("@Example_bot") == "Example_bot"
    assert parse_bot_reference("https://t.me/Example_bot?start=hello") == "Example_bot"

def test_reject_external_url():
    try:
        parse_bot_reference("https://example.com/bot")
    except ValueError:
        pass
    else:
        raise AssertionError("external URLs must be rejected")

def test_extract_public_metadata():
    html = '<html><head><meta property="og:title" content="Demo Bot"><meta name="description" content="Use /start and /help"><title>Fallback</title></head></html>'
    title, description, image = extract_public_metadata(html)
    assert title == "Demo Bot"
    assert description == "Use /start and /help"
    assert image == ""


from bot_extractor.telegram_public import analyze_visible_content

def test_analyze_visible_content_extracts_commands_and_categories():
    report = analyze_visible_content("استخدم /start\\nقفل الروابط\\nلعبة سؤال وجواب\\nايدي العضو")
    assert "/start" in report
    assert "الحماية والإدارة" in report
    assert "الترفيه والألعاب" in report
    assert "المعلومات والملفات الشخصية" in report
