# Discord message formatter

The formatter converts discord.py `Message` objects into readable plain text suitable for LLM context, logs, or other consumers.

```python
from src.formatter import DiscordMessageFormatter, FormatterPreset

formatter = DiscordMessageFormatter(preset=FormatterPreset.STANDARD)
prompt_context = formatter.format_messages(messages)
```

Every message's content is indented by two spaces by default. Multiline content keeps its line breaks and each line receives the same indentation.

## Presets

- `MINIMAL`: author and content, with optional metadata domains disabled.
- `STANDARD`: useful general-purpose representation.
- `COMPLETE`: includes IDs, edited timestamps, embed footers, and additional metadata.

Presets create independent `FormatterConfig` instances. Passing a custom config clones it, so a formatter cannot mutate the caller's configuration.

## Configuration domains

| Class | Controls |
|---|---|
| `AuthorConfig` | Author display name, username, and ID |
| `TimestampConfig` | Creation and edit timestamps and format |
| `ContentConfig` | Content inclusion, indentation, multiline handling |
| `MentionsConfig` | User, role, channel, and everyone/here mentions |
| `EmojiConfig` | Unicode emoji and custom emoji names |
| `ReplyConfig` | Referenced message author and content |
| `AttachmentConfig` | Filename, alt text, content type, and URL |
| `EmbedConfig` | Embed title, description, URL, fields, and footer |
| `ReactionConfig` | Reactions and counts |
| `MiscConfig` | Stickers, thread/channel metadata, message IDs, system messages |

## Custom configuration

```python
from src.formatter import (
    DiscordMessageFormatter,
    FormatterConfig,
)

config = FormatterConfig()
config.author.user_id = True
config.timestamp.enabled = False
config.mentions.channels = False
config.emoji.unicode = False
config.attachments.content_type = True

formatter = DiscordMessageFormatter(config=config)
text = formatter.format_message(message)
```

## Output example

```text
Display Name (username)
2026-12-27 19:30:00
  Hey @AnotherPlayer, check #general :sparkles:
  second line
Attachment: image.png
  A small purple cat
  https://cdn.example/image.png
```

Mention IDs are resolved through the message's mention collections and guild cache. Unresolved IDs remain identifiable rather than silently disappearing. Custom emoji become `:name:`; standard emoji can stay Unicode or be demojized.
