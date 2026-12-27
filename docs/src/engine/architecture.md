# Engine architecture

The engine is designed to be importable without discord.py. It accepts plain values and returns typed result objects.

## Data flow

```text
Discord message
    |
    v
parse_attack() ---- ordinary chat / invalid attack
    |
    v
AIJudge.evaluate()
    |
    v
score_attack()
    |
    v
Match.apply_attack()
    |
    +---- target selection
    +---- combo accumulation
    +---- critical effects and healing
    +---- eliminations and carry damage
    |
    v
GameStore
```

## Modules

| File | Responsibility |
|---|---|
| `models.py` | Typed data models, scores, player state, target/effect enums |
| `acronym.py` | Message parsing and unique sequential alignment |
| `judge.py` | Async local model client and response validation |
| `scoring.py` | Weighted quality and length-based damage |
| `targeting.py` | TETR.IO-inspired target selection |
| `game.py` | Match state, combos, crits, damage, healing, elimination |
| `store.py` | SQLite persistence and global leaderboards |

## Deterministic vs. subjective

The engine does not ask an LLM to decide whether the shorthand structurally matches the expansion. That is a deterministic rule and must be exact.

The AI is used for judgements that depend on language and context: grammar, relevance, humour, creativity, rarity, roasts, self-glazing, and reverse-message crits.

## Extending the engine

Prefer adding new mechanics as typed fields or enums in `models.py`, then implementing their numerical effect in `game.py`. Keep prompt interpretation in `judge.py` and avoid importing Discord types into this package.
