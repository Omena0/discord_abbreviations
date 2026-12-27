"""Per-domain formatter settings and complete presets."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


@dataclass(slots=True)
class AuthorConfig:
    enabled: bool = True
    username: bool = True
    display_name: bool = True
    user_id: bool = False


@dataclass(slots=True)
class TimestampConfig:
    enabled: bool = True
    edited: bool = False
    format: str = "%Y-%m-%d %H:%M:%S"


@dataclass(slots=True)
class ContentConfig:
    enabled: bool = True
    indent: str = "  "
    preserve_multiline: bool = True


@dataclass(slots=True)
class MentionsConfig:
    enabled: bool = True
    users: bool = True
    roles: bool = True
    channels: bool = True
    everyone_here: bool = True
    unresolved_ids: bool = True


@dataclass(slots=True)
class EmojiConfig:
    enabled: bool = True
    unicode: bool = True
    custom_names: bool = True
    fallback_name: bool = True


@dataclass(slots=True)
class ReplyConfig:
    enabled: bool = True
    include_author: bool = True
    include_content: bool = True


@dataclass(slots=True)
class AttachmentConfig:
    enabled: bool = True
    alt_text: bool = True
    url: bool = True
    filename: bool = True
    content_type: bool = False


@dataclass(slots=True)
class EmbedConfig:
    enabled: bool = True
    title: bool = True
    description: bool = True
    url: bool = True
    fields: bool = True
    footer: bool = False


@dataclass(slots=True)
class ReactionConfig:
    enabled: bool = True


@dataclass(slots=True)
class MiscConfig:
    stickers: bool = True
    thread: bool = True
    channel: bool = False
    message_id: bool = False
    system_message: bool = True


@dataclass(slots=True)
class FormatterConfig:
    author: AuthorConfig = field(default_factory=AuthorConfig)
    timestamp: TimestampConfig = field(default_factory=TimestampConfig)
    content: ContentConfig = field(default_factory=ContentConfig)
    mentions: MentionsConfig = field(default_factory=MentionsConfig)
    emoji: EmojiConfig = field(default_factory=EmojiConfig)
    reply: ReplyConfig = field(default_factory=ReplyConfig)
    attachments: AttachmentConfig = field(default_factory=AttachmentConfig)
    embeds: EmbedConfig = field(default_factory=EmbedConfig)
    reactions: ReactionConfig = field(default_factory=ReactionConfig)
    misc: MiscConfig = field(default_factory=MiscConfig)

    def clone(self) -> "FormatterConfig":
        from copy import deepcopy
        return deepcopy(self)


class FormatterPreset(str, Enum):
    MINIMAL = "minimal"
    STANDARD = "standard"
    COMPLETE = "complete"

    def build(self) -> FormatterConfig:
        config = FormatterConfig()
        if self is FormatterPreset.MINIMAL:
            config.timestamp.enabled = False
            config.reply.enabled = False
            config.attachments.enabled = False
            config.embeds.enabled = False
            config.reactions.enabled = False
            config.misc = MiscConfig(stickers=False, thread=False, channel=False,
                                     message_id=False, system_message=False)
        elif self is FormatterPreset.COMPLETE:
            config.author.user_id = True
            config.timestamp.edited = True
            config.mentions.unresolved_ids = True
            config.reply.include_content = True
            config.attachments.content_type = True
            config.embeds.footer = True
            config.misc.channel = True
            config.misc.message_id = True
        return config
