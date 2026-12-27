"""Convert discord.py message objects to readable, indented plain text."""
from __future__ import annotations

import re
from typing import Any

import discord

from .config import FormatterConfig, FormatterPreset


class DiscordMessageFormatter:
    def __init__(self, config: FormatterConfig | None = None,
                 preset: FormatterPreset | str = FormatterPreset.STANDARD):
        self.config = config.clone() if config else FormatterPreset(preset).build()

    @staticmethod
    def _name(obj: Any, fallback: str) -> str:
        return str(getattr(obj, "display_name", None) or getattr(obj, "name", None)
                   or getattr(obj, "global_name", None) or fallback)

    def _decode_mentions(self, text: str, message: discord.Message) -> str:
        cfg = self.config.mentions
        if not cfg.enabled:
            return text

        def user(match: re.Match[str]) -> str:
            if not cfg.users:
                return match.group(0)
            raw = match.group(1)
            obj = message.guild.get_member(int(raw)) if message.guild else None
            obj = obj or message.guild.get_member_named(raw) if message.guild else obj
            return f"@{self._name(obj, raw)}" if obj else (f"@{raw}" if cfg.unresolved_ids else match.group(0))

        def role(match: re.Match[str]) -> str:
            if not cfg.roles:
                return match.group(0)
            raw = match.group(1)
            obj = message.guild.get_role(int(raw)) if message.guild else None
            return f"@{obj.name}" if obj else (f"@role-{raw}" if cfg.unresolved_ids else match.group(0))

        def channel(match: re.Match[str]) -> str:
            if not cfg.channels:
                return match.group(0)
            raw = match.group(1)
            obj = message.guild.get_channel(int(raw)) if message.guild else None
            return f"#{getattr(obj, 'name', raw)}" if obj else (f"#channel-{raw}" if cfg.unresolved_ids else match.group(0))

        text = re.sub(r"<@!?(\d+)>", user, text)
        text = re.sub(r"<@&(\d+)>", role, text)
        text = re.sub(r"<#(\d+)>", channel, text)
        if cfg.everyone_here:
            text = text.replace("@everyone", "@everyone").replace("@here", "@here")
        return text

    def _decode_emojis(self, text: str) -> str:
        if not self.config.emoji.enabled:
            return text
        # Discord.py commonly resolves unicode emoji directly in message.content.
        # Custom emoji markup is reduced to its human-readable name.
        if self.config.emoji.custom_names:
            text = re.sub(r"<a?:(\w+):\d+>", lambda m: f":{m.group(1)}:", text)
        return text

    def _indent(self, content: str) -> str:
        indent = self.config.content.indent
        lines = content.splitlines() if self.config.content.preserve_multiline else [content.replace("\n", " ")]
        return "\n".join(indent + line for line in lines) if lines else indent

    def format_message(self, message: discord.Message) -> str:
        c = self.config
        lines: list[str] = []
        if c.author.enabled:
            author = self._name(message.author, str(message.author))
            if c.author.username and getattr(message.author, "name", None):
                author = str(message.author)
            if c.author.display_name and getattr(message.author, "display_name", None):
                author = message.author.display_name
            if c.author.user_id:
                author += f" (id={message.author.id})"
            lines.append(author)
        if c.timestamp.enabled:
            lines.append(message.created_at.strftime(c.timestamp.format))
        if c.misc.channel:
            lines.append(f"Channel: #{getattr(message.channel, 'name', message.channel.id)}")
        if c.misc.thread and isinstance(message.channel, discord.Thread):
            lines.append(f"Thread: {message.channel.name}")
        if c.misc.message_id:
            lines.append(f"Message ID: {message.id}")
        if c.timestamp.edited and message.edited_at:
            lines.append(f"Edited: {message.edited_at.strftime(c.timestamp.format)}")

        if c.reply.enabled and message.reference and message.reference.message_id:
            ref = message.reference.resolved
            if isinstance(ref, discord.Message):
                author = self._name(ref.author, str(ref.author)) if c.reply.include_author else "message"
                lines.append(f"Replying to {author}:")
                if c.reply.include_content and ref.content:
                    lines.append(self._indent(self._decode_emojis(self._decode_mentions(ref.content, ref))))
            else:
                lines.append(f"Replying to message {message.reference.message_id}")

        if c.content.enabled and message.content:
            content = self._decode_emojis(self._decode_mentions(message.content, message))
            lines.append(self._indent(content))

        if c.attachments.enabled:
            for attachment in message.attachments:
                parts = ["Attachment"]
                if c.attachments.filename:
                    parts.append(attachment.filename)
                if c.attachments.content_type and attachment.content_type:
                    parts.append(attachment.content_type)
                lines.append(": ".join([parts[0], ", ".join(parts[1:])]) if len(parts) > 1 else parts[0])
                if c.attachments.alt_text and attachment.description:
                    lines.append(self._indent(attachment.description))
                if c.attachments.url:
                    lines.append(self._indent(attachment.url))

        if c.embeds.enabled:
            for embed in message.embeds:
                if c.embeds.title and embed.title:
                    lines.append(f"Embed: {embed.title}")
                if c.embeds.description and embed.description:
                    lines.append(self._indent(embed.description))
                if c.embeds.url and embed.url:
                    lines.append(self._indent(embed.url))
                if c.embeds.fields:
                    for field in embed.fields:
                        lines.append(self._indent(f"{field.name}: {field.value}"))
                if c.embeds.footer and embed.footer.text:
                    lines.append(self._indent(f"Footer: {embed.footer.text}"))

        if c.reactions.enabled and message.reactions:
            lines.append("Reactions: " + " ".join(
                f"{str(r.emoji)} ×{r.count}" for r in message.reactions
            ))
        if c.misc.stickers and message.stickers:
            lines.append("Stickers: " + ", ".join(s.name for s in message.stickers))
        if c.misc.system_message and message.type is not discord.MessageType.default and not message.content:
            lines.append(f"System message: {message.type.name}")
        return "\n".join(lines)

    def format_messages(self, messages: list[discord.Message]) -> str:
        return "\n\n".join(self.format_message(m) for m in messages)
