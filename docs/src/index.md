# Discord Abbreviations

A Discord free-for-all where players turn ordinary chat into reverse acronyms and deal damage with the results.

An attack is a message containing exactly this structure:

```text
(shorthand) = (expansion)
```

For example:

```text
BRUH = Bro Ran Under Here
EXAMPLE = EXistential Analysis Moved People Later Esoterically
```

The shorthand is chosen first. Every expansion word consumes one or more consecutive characters from the shorthand, in order. No word is filler.

## Project map

| Module | Responsibility |
|---|---|
| [Formatter](formatter/index.md) | Convert discord.py messages into configurable plain text |
| [Engine](engine/index.md) | Parse attacks, evaluate them, calculate damage, resolve matches, persist stats |
| [Bot](bot/index.md) | Watch configured channels, coordinate turns, expose slash commands |
| [Configuration](configuration.md) | Environment variables and local AI endpoint |

## Quick start

1. Install Python 3.12 or newer.
2. Install the project with `uv sync --extra dev` or `pip install -e ".[dev]"`.
3. Copy `.env.example` to `.env` and configure the Discord bot and local AI server.
4. Enable Message Content Intent in the Discord Developer Portal.
5. Run `python -m src.main`.

See [Getting started](getting-started.md) for the full setup.

## Design principles

- The engine's parsing and damage rules are deterministic and independently testable.
- AI handles subjective judgements: grammar, relevance, creativity, humour, rarity, and special effects.
- The AI endpoint uses the OpenAI-compatible chat-completions API, so inference can stay local.
- Configuration is environment-based; the formatter has separate reusable configuration classes and presets.
- Each configured Discord channel has an independent free-for-all match.
