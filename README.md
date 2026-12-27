# Discord Abbreviations

[![Tests](https://github.com/Omena0/discord_abbreviations/actions/workflows/tests.yml/badge.svg)](https://github.com/Omena0/discord_abbreviations/actions/workflows/tests.yml)
[![Docs](https://github.com/Omena0/discord_abbreviations/actions/workflows/pages.yml/badge.svg)](https://github.com/Omena0/discord_abbreviations/actions/workflows/pages.yml)

A free-for-all Discord game in which messages of the form `shorthand = expansion` become attacks. The repository is split into reusable formatter, engine, and Discord bot modules.

## Run

1. Use Python 3.12+ (including 3.15).
2. Install: `python -m pip install -e ".[dev]"`
3. Copy `.env.example` to `.env`; set the Discord token, channel IDs, and local AI host/port.
4. Enable the Discord Message Content intent in the Developer Portal.
5. Start an OpenAI-compatible local inference server (for example llama.cpp server).
6. Run from the repository root: `python -m src.main`.
7. Run all tests: `python tests/run.py` or `python -m pytest`.

The AI service is required. If it fails or exceeds `MAX_PENDING_EVALUATION_SECONDS`, the active channel game ends rather than awarding partial damage.

## Modules

- `src/formatter`: reusable discord.py message-to-plain-text formatter with independent domain configuration classes and full presets.
- `src/engine`: Discord-independent parsing, alignment, AI judging, damage resolution, targeting, SQLite persistence, and statistics.
- `src/bot`: Discord events, slash commands, evaluation debounce, embeds, and message lifecycle.
- `src/main.py`: application entry point.

## Game rules

- Every configured channel has an independent FFA match.
- A player joins by sending a valid `abbreviation = expansion` message. The first player's attack waits until a second distinct player joins.
- Each valid attack by another player closes the previous player's combo. Ordinary chat does not reset combos.
- Same-player attacks are grouped while evaluation is pending. The bot evaluates the batch, then replaces that player's previous result message with the updated combo total.
- Combo multiplier is applied to cumulative combo damage: `1 + 0.1 * (attack_count - 1)`.
- Excess damage carries to the next target at 1.5x once. A successful overkill carry grants 1.1x on the attacker's next turn.
- AI judges grammar, relevance, creativity, fun, rarity, and special effects. Acronym alignment and damage arithmetic are deterministic.
- Targeting modes mirror TETR.IO multiplayer: RANDOM, EVEN (least damage received), ELIMS (lowest remaining HP), and PAYBACK (last attacker, otherwise random).
- Critical effects stack: brutal roast (1.5x), full reverse-message abbreviation (1.5x), and partial reverse-message abbreviation (1.1x). Self-glazing converts a judged portion of damage into healing.
- Reaching 0 HP eliminates a player. The winner and elimination order are announced and recorded.

## Commands

- `/game stats`, `/game players`, `/game leaderboard`, `/game placements`
- `/leaderboard` for global ELO, eliminations, damage, attacks, victories, and biggest combo turn.
- `/target` to change targeting mode.
- `/admin reset` and `/admin status`.

## Formatter example

```python
from src.formatter import DiscordMessageFormatter, FormatterConfig, FormatterPreset

formatter = DiscordMessageFormatter(preset=FormatterPreset.STANDARD)
text = formatter.format_messages(discord_messages)

config = FormatterConfig()
config.author.user_id = True
config.mentions.channels = False
custom = DiscordMessageFormatter(config=config)
```

Formatter presets are complete independent configurations. Each domain (author, timestamp, content, mentions, emoji, replies, attachments, embeds, reactions, and miscellaneous metadata) can be configured separately.

## Development checks

The test matrix covers Python 3.12–3.15 and the Python 3.15 free-threaded build (`3.15t`). Run the quality checks locally with:

```bash
basedpyright
ruff check src tests
python tests/run.py
```

Basedpyright uses its `basic` type-checking mode, with both application code and tests included in the configured analysis.
