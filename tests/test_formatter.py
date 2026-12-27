from src.formatter import FormatterPreset


def test_presets_are_full_configs():
    minimal = FormatterPreset.MINIMAL.build()
    complete = FormatterPreset.COMPLETE.build()
    assert not minimal.timestamp.enabled
    assert complete.author.user_id
