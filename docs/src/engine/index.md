# Game engine

The engine contains the rules that do not require a live Discord connection. It is split into parsing, scoring, AI evaluation, target selection, match resolution, and persistence.

## Attack parsing

`parse_attack()` only recognizes messages containing `=`. It returns `None` for ordinary chat, and an `AttackParse` for a candidate attack.

`validate_expansion()` enforces sequential consumption:

- Only alphanumeric characters in the shorthand are considered.
- Punctuation and whitespace are ignored.
- Every expansion word must consume at least one next character.
- Words may consume multiple characters from their own beginning.
- Digits are literal and cannot be expanded into words.
- The complete shorthand must be consumed exactly.
- If more than one alignment is possible, the attack is rejected unless capitalization explicitly marks multi-character prefixes.

For example, `EXistential` can consume `EX` from `EXAMPLE`.

## Scoring

The deterministic scoring layer combines the AI's five quality dimensions using configurable weights:

- Grammar
- Relevance
- Creativity
- Fun
- Rarity

Length value is:

```text
alphanumeric character count + (word count × 2.5)
```

Damage is based on the weighted quality score, base damage, and a length multiplier. See `score_attack()` in `scoring.py`.

## AI judge

`AIJudge` calls a local OpenAI-compatible endpoint. It receives the attack, author, recent formatted chat, and previous messages by other players.

The judge scores subjective qualities and identifies effects. It is deliberately permissive about slang, fragments, surreal phrasing, and plausible invented words.

## Critical effects

Effects can stack:

| Effect | Multiplier / behavior |
|---|---|
| Brutal roast | ×1.5 |
| Full reverse-message abbreviation | ×1.5 |
| Partial reverse-message abbreviation | ×1.1 |
| Self-glaze | Converts a judged portion of attack power into healing |

A reverse-message crit must refer to one previous message by another player. The AI judges coverage and effect classification; deterministic acronym validation remains separate.

## Combo and match resolution

A turn is a consecutive group of attacks by one player. Ordinary chat does not end a combo. An attack from another player does.

Combo multiplier:

```text
1 + 0.1 × (attack count - 1)
```

The multiplier applies to cumulative combo damage, not separately to each attack. Excess damage after an elimination transfers once at ×1.5; a successful transfer grants ×1.1 on the next turn.

## Targeting

- `RANDOM`: random living opponent.
- `EVEN`: opponent who has received the least damage.
- `ELIMS`: opponent with the lowest remaining HP.
- `PAYBACK`: last attacker, falling back to random.

## Persistence

`GameStore` stores matches, participants, attacks, and cross-match player statistics in SQLite. Global leaderboards include ELO, eliminations, damage, attacks, victories, and biggest turn. Match state is held in memory; on process restart, any persisted active match is closed as interrupted rather than silently mixing its next session into the old record.
