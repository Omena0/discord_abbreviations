# Discord Abbreviations

A free-for-all Discord game in which messages of the form `shorthand = expansion` become attacks. The repository is split into reusable formatter, engine, and Discord bot modules.

## Run

1. Use Python 3.12+.
2. Install: `python -m pip install -e ".[dev]"`
3. Copy `.env.example` to `.env` and configure the bot token, channel IDs, and local AI endpoint.
4. Enable the Discord Message Content intent in the Developer Portal.
5. Start your OpenAI-compatible local inference server.
6. Run from the repository root: `python -m src.main`
7. Run tests: `python -m pytest` (or `python tests/run.py`).

The AI service is required. If it fails, the active game in that channel is ended rather than silently awarding partial damage.

## Modules

- `src/formatter`: reusable discord.py message-to-plain-text formatter with per-domain configuration and presets.
- `src/engine`: Discord-independent parsing, alignment, AI judging, damage resolution, targeting, SQLite persistence, and statistics.
- `src/bot`: Discord events, slash commands, evaluation debounce, embeds, and message lifecycle.
- `src/main.py`: application entry point.

## Game rules

- Every configured channel has an independent FFA match.
- A player joins the match by sending a valid `abbreviation = expansion` message.
- The first valid attack queues damage; damage is applied once a second player has joined.
- Players can attack repeatedly. The combo is a consecutive sequence of attacks by the same player; another player's attack resets it. Ordinary chat does not reset combos.
- Combo multiplier is applied to the sum of the player's attacks in that combo: `1 + 0.1 * (attack_count - 1)`.
- Excess damage carries to the next target at 1.5x; carry into the next turn receives 1.1x. The carry multiplier does not recursively stack.
- AI judges grammar, relevance, creativity, fun, and special effects. Acronym alignment is validated deterministically.
- TETR.IO-inspired target modes: RANDOM, EVEN, ELIMS, PAYBACK. PAYBACK prefers players who attacked you; otherwise it falls back to RANDOM.
- Critical effects: brutal attacks (1.5x), self-glazing (converts part of damage to healing), and reverse-abbreviating a previous opponent message. Partial reverse-message coverage deals 1.1x; full coverage deals 1.5x. Special effects are AI-detected.
- Reaching 0 HP eliminates a player. A winner and final placement order are recorded.

## Notes

The formatter's presets are full configuration objects and every output domain can be configured independently. See module docstrings and tests for usage.
