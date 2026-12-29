from bot_extractor.analyzer import inspect_zip


def test_module_imports():
    assert callable(inspect_zip)
