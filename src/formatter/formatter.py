"""Convert discord.py message objects to readable, indented plain text."""
from __future__ import annotations

import re
from typing import Any, Protocol, Sequence

import emoji

import discord

from .config import FormatterConfig, FormatterPreset


class MentionContext(Protocol):
    @property
    def guild(self) -> discord.Guild | None: ...

    @property
    def mentions(self) -> Sequence[discord.User | discord.Member]: ...

    @property
    def role_mentions(self) -> Sequence[discord.Role]: ...

    @property
    def channel_mentions(self) -> Sequence[discord.abc.GuildChannel]: ...


class DiscordMessageFormatter:
    """Format discord.py messages for prompts, logs, or other plain-text consumers.

    Pass a full FormatterConfig or a named preset. Config objects are copied so
    mutating one formatter never changes another formatter's settings.
    """

    def __init__(self, config: FormatterConfig | None = None,
                 preset: FormatterPreset | str = FormatterPreset.STANDARD) -> None:
        self.config = config.clone() if config else FormatterPreset(preset).build()

    @staticmethod
    def _name(obj: Any, fallback: str) -> str:
        return str(getattr(obj, "display_name", None) or getattr(obj, "name", None)
                   or getattr(obj, "global_name", None) or fallback)

    def _decode_mentions(self, text: str, message: MentionContext) -> str:
        cfg = self.config.mentions
        if not cfg.enabled:
            return text
        guild = message.guild
        users = {user.id: user for user in message.mentions}
        roles = {role.id: role for role in message.role_mentions}
        channels = {channel.id: channel for channel in message.channel_mentions}

        def unresolved(kind: str, raw: str) -> str:
            return f"@{kind}-{raw}" if cfg.unresolved_ids else f"<{kind}:{raw}>"

        def user(match: re.Match[str]) -> str:
            if not cfg.users:
                return match.group(0)
            raw = match.group(1)
            obj = users.get(int(raw))
            if obj is None and guild:
                obj = guild.get_member(int(raw))
            return f"@{self._name(obj, raw)}" if obj else unresolved("user", raw)

        def role(match: re.Match[str]) -> str:
            if not cfg.roles:
                return match.group(0)
            raw = match.group(1)
            obj = roles.get(int(raw)) or (guild.get_role(int(raw)) if guild else None)
            return f"@{obj.name}" if obj else unresolved("role", raw)

        def channel(match: re.Match[str]) -> str:
            if not cfg.channels:
                return match.group(0)
            raw = match.group(1)
            obj = channels.get(int(raw))
            if obj is None and guild:
                obj = guild.get_channel(int(raw))
            return f"#{getattr(obj, 'name', raw)}" if obj else unresolved("channel", raw)

        text = re.sub(r"<@!?(\d+)>", user, text)
        text = re.sub(r"<@&(\d+)>", role, text)
        text = re.sub(r"<#(\d+)>", channel, text)
        if not cfg.everyone_here:
            text = text.replace("@everyone", "everyone").replace("@here", "here")
        return text

    def _decode_emojis(self, text: str) -> str:
        cfg = self.config.emoji
        if not cfg.enabled:
            return text
        if cfg.custom_names or cfg.fallback_name:
            text = re.sub(r"<a?:(\w+):\d+>", lambda match: f":{match.group(1)}:", text)
        if not cfg.unicode:
            text = emoji.demojize(text, language="en")
        return text

    def _normalize_text(self, text: str, message: MentionContext) -> str:
        """Resolve Discord-specific markup in any user-authored text field."""
        return self._decode_emojis(self._decode_mentions(text, message))

    def _indent(self, content: str) -> str:
        cfg = self.config.content
        lines = content.splitlines() if cfg.preserve_multiline else [content.replace("\n", " ")]
        return "\n".join(cfg.indent + line for line in lines) if lines else cfg.indent

    def format_message(self, message: discord.Message) -> str:
        cfg = self.config
        lines: list[str] = []
        if cfg.author.enabled:
            names: list[str] = []
            username = getattr(message.author, "name", None)
            display = getattr(message.author, "display_name", None)
            if cfg.author.display_name and display:
                names.append(str(display))
            if cfg.author.username and username and username not in names:
                names.append(str(username))
            author = " (".join(names) + (")" if len(names) > 1 else "")
            if not author:
                author = str(message.author)
            if cfg.author.user_id:
                author += f" [id={message.author.id}]"
            lines.append(author)

        if cfg.timestamp.enabled:
            lines.append(message.created_at.strftime(cfg.timestamp.format))
        if cfg.misc.channel:
            lines.append(f"Channel: #{getattr(message.channel, 'name', message.channel.id)}")
        if cfg.misc.thread and isinstance(message.channel, discord.Thread):
            lines.append(f"Thread: {message.channel.name}")
        if cfg.misc.message_id:
            lines.append(f"Message ID: {message.id}")
        if cfg.timestamp.edited and message.edited_at:
            lines.append(f"Edited: {message.edited_at.strftime(cfg.timestamp.format)}")

        if cfg.reply.enabled and message.reference and message.reference.message_id:
            referenced = message.reference.resolved
            if isinstance(referenced, discord.Message):
                reply_author = self._name(referenced.author, str(referenced.author)) if cfg.reply.include_author else "message"
                lines.append(f"Replying to {reply_author}:")
                if cfg.reply.include_content and referenced.content:
                    reply = self._normalize_text(referenced.content, referenced)
                    lines.append(self._indent(reply))
            else:
                lines.append(f"Replying to message {message.reference.message_id}")

        if cfg.content.enabled and message.content:
            content = self._normalize_text(message.content, message)
            lines.append(self._indent(content))

        if cfg.attachments.enabled:
            for attachment in message.attachments:
                metadata = ["Attachment"]
                if cfg.attachments.filename:
                    metadata.append(attachment.filename)
                if cfg.attachments.content_type and attachment.content_type:
                    metadata.append(attachment.content_type)
                lines.append(": ".join(metadata))
                if cfg.attachments.alt_text and attachment.description:
                    lines.append(self._indent(self._normalize_text(attachment.description, message)))
                if cfg.attachments.url:
                    lines.append(self._indent(attachment.url))

        if cfg.embeds.enabled:
            for embed in message.embeds:
                title = embed.title
                description = embed.description
                if cfg.embeds.title and title:
                    lines.append(f"Embed: {self._normalize_text(title, message)}")
                if cfg.embeds.description and description:
                    lines.append(self._indent(self._normalize_text(description, message)))
                if cfg.embeds.url and embed.url:
                    lines.append(self._indent(embed.url))
                if cfg.embeds.fields:
                    for embed_field in embed.fields:
                        field_name = embed_field.name
                        field_value = embed_field.value
                        if field_name is not None and field_value is not None:
                            normalized_name = self._normalize_text(field_name, message)
                            normalized_value = self._normalize_text(field_value, message)
                            lines.append(self._indent(f"{normalized_name}: {normalized_value}"))
                if cfg.embeds.footer and embed.footer.text:
                    footer = self._normalize_text(embed.footer.text, message)
                    lines.append(self._indent(f"Footer: {footer}"))

        if cfg.reactions.enabled and message.reactions:
            reaction_text = []
            for reaction in message.reactions:
                emoji = reaction.emoji
                label = f":{emoji.name}:" if isinstance(emoji, discord.PartialEmoji) else str(emoji)
                reaction_text.append(f"{label} ×{reaction.count}")
            lines.append("Reactions: " + " ".join(reaction_text))

        if cfg.misc.stickers and message.stickers:
            lines.append("Stickers: " + ", ".join(sticker.name for sticker in message.stickers))
        if cfg.misc.system_message and message.type is not discord.MessageType.default and not message.content:
            lines.append(f"System message: {message.type.name}")
        return "\n".join(lines)

    def format_messages(self, messages: Sequence[discord.Message]) -> str:
        return "\n\n".join(self.format_message(message) for message in messages)
