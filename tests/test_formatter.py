from types import SimpleNamespace
from typing import cast

from src.formatter import DiscordMessageFormatter, FormatterConfig, FormatterPreset
from src.formatter.formatter import MentionContext


def test_presets_are_full_configs():
    minimal = FormatterPreset.MINIMAL.build()
    complete = FormatterPreset.COMPLETE.build()
    assert not minimal.timestamp.enabled
    assert complete.author.user_id


def test_formatter_config_is_copied():
    config = FormatterConfig()
    formatter = DiscordMessageFormatter(config=config)
    config.author.user_id = True
    assert not formatter.config.author.user_id


def test_content_indentation_preserves_multiline():
    formatter = DiscordMessageFormatter(preset=FormatterPreset.MINIMAL)
    assert formatter._indent("first\nsecond") == "  first\n  second"


def test_custom_emoji_is_rendered_as_name():
    formatter = DiscordMessageFormatter()
    assert formatter._decode_emojis("<:blob:123>") == ":blob:"
    assert formatter._decode_emojis("<a:dance:456>") == ":dance:"


def test_unicode_emoji_can_be_demojized():
    config = FormatterConfig()
    config.emoji.unicode = False
    formatter = DiscordMessageFormatter(config=config)
    assert ":grinning_face:" in formatter._decode_emojis("😀")


def test_mentions_resolve_from_message_collections():
    formatter = DiscordMessageFormatter()
    member = SimpleNamespace(id=42, display_name="Omena")
    role = SimpleNamespace(id=99, name="Developers")
    channel = SimpleNamespace(id=77, name="general")
    message = cast(MentionContext, SimpleNamespace(
        guild=None,
        mentions=[member],
        role_mentions=[role],
        channel_mentions=[channel],
    ))
    result = formatter._decode_mentions(
        "Hi <@42>, <@&99> in <#77>", message
    )
    assert result == "Hi @Omena, @Developers in #general"


def test_everyone_and_here_can_be_disabled():
    config = FormatterConfig()
    config.mentions.everyone_here = False
    formatter = DiscordMessageFormatter(config=config)
    message = cast(MentionContext, SimpleNamespace(
        guild=None, mentions=[], role_mentions=[], channel_mentions=[]
    ))
    assert formatter._decode_mentions("@everyone @here", message) == "everyone here"



def test_normalize_text_decodes_mentions_and_emojis():
    from types import SimpleNamespace

    formatter = DiscordMessageFormatter()
    member = SimpleNamespace(id=42, display_name="Omena")
    message = cast(MentionContext, SimpleNamespace(
        guild=None, mentions=[member], role_mentions=[], channel_mentions=[]
    ))
    assert formatter._normalize_text("Hi <@42> <:blob:123>", message) == "Hi @Omena :blob:"
