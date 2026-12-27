# Configuration

All runtime settings are loaded from `.env` by `Settings.from_env()`. Values below show the defaults.

## Discord

| Variable | Default | Description |
|---|---:|---|
| `DISCORD_TOKEN` | required | Bot token |
| `DISCORD_CHANNEL_IDS` | required | Comma-separated channel IDs |
| `INCLUDE_BOTS_IN_CONTEXT` | `true` | Include bot messages in AI context; bot messages never attack |
| `HISTORY_TOKENS` | `300` | Approximate context character budget in tokens; currently converted to a 4-characters-per-token slice |
| `MAX_CONTEXT_MESSAGES` | `100` | Maximum retained messages per channel |
| `ADMIN_USER_IDS` | empty | Comma-separated user IDs allowed to use admin commands |

## Local AI server

| Variable | Default | Description |
|---|---:|---|
| `AI_HOST` | `127.0.0.1` | Inference server host |
| `AI_PORT` | `8080` | Inference server port |
| `AI_BASE_URL` | derived from host/port | OpenAI-compatible API base URL |
| `AI_API_KEY` | `local` | API key sent to the server |
| `AI_MODEL` | `qwen` | Model identifier |
| `AI_TIMEOUT_SECONDS` | `120` | HTTP client timeout |
| `AI_TEMPERATURE` | `0` | Sampling temperature |
| `AI_MAX_TOKENS` | `500` | Maximum judge response tokens |
| `EVALUATION_DEBOUNCE_SECONDS` | `1.0` | Wait for same-player follow-up attacks before evaluating |
| `MAX_PENDING_EVALUATION_SECONDS` | `30` | Maximum time for an entire pending batch |

If the AI call fails or times out, the active match is ended. The game does not silently substitute guessed scores.

## Match rules

| Variable | Default | Description |
|---|---:|---|
| `DATABASE_PATH` | `data/game.sqlite3` | SQLite database |
| `STARTING_HP` | `250` | Starting health per player |
| `COMBO_STEP` | `0.1` | Additional combo multiplier per attack |
| `OVERKILL_CARRY_MULTIPLIER` | `1.5` | One-time multiplier on excess damage transferred after an elimination |
| `NEXT_TURN_CARRY_MULTIPLIER` | `1.1` | Bonus on the attacker's next turn after a successful overkill carry |
| `DEFAULT_TARGETING` | `RANDOM` | Initial targeting mode |
| `DEFAULT_ELO` | `1000` | Initial ELO |
| `ELO_K` | `32` | ELO update factor |
| `BASE_DAMAGE` | `10` | Base damage before quality and length |
| `WEIGHT_GRAMMAR` | `0.35` | Grammar score weight |
| `WEIGHT_RELEVANCE` | `0.20` | Relevance score weight |
| `WEIGHT_CREATIVITY` | `0.15` | Creativity score weight |
| `WEIGHT_FUN` | `0.15` | Fun score weight |
| `WEIGHT_RARITY` | `0.15` | Rarity score weight |

Weights are normalized by the scoring function. Their relative proportions matter, not their sum.

## Example

```dotenv
DISCORD_TOKEN=your-token
DISCORD_CHANNEL_IDS=123456789012345678,234567890123456789

AI_HOST=127.0.0.1
AI_PORT=8080
AI_MODEL=qwen

STARTING_HP=250
DATABASE_PATH=data/game.sqlite3
```
