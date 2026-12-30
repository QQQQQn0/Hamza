from bot_extractor.reporting import build_report, render_html, render_markdown


def test_report_contains_visible_evidence_and_formats():
    data = build_report("sample_bot", ["القائمة الرئيسية\n/ban\nقفل الروابط"], "صفحة عامة")
    assert data["bot"]["username"] == "sample_bot"
    assert "/ban" in data["commands_and_shortcuts"]
    assert "قفل الروابط" in data["button_and_menu_text_candidates"]
    assert "صفحة عامة" in render_markdown(data)
    assert "صفحة عامة" in render_html(data)
    assert "<html" in render_html(data)


def test_html_escapes_untrusted_content():
    data = build_report("sample_bot", ["<script>alert(1)</script>"])
    page = render_html(data)
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page
