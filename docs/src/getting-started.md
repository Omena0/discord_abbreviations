# Getting started

## Requirements

- Python 3.12 or newer (3.15 is supported; CI also checks 3.15 free-threaded)
- A Discord application and bot token
- A local inference server exposing an OpenAI-compatible chat-completions endpoint
- Git (for development)

## 1. Install

```bash
uv sync --extra dev
```

Or with pip:

```bash
python -m pip install -e ".[dev]"
```

## 2. Create the environment file

```bash
cp .env.example .env
```

Set at least:

- `DISCORD_TOKEN`: bot token from the Discord Developer Portal.
- `DISCORD_CHANNEL_IDS`: comma-separated channel IDs the bot should watch.
- `AI_HOST` and `AI_PORT`: host and port of your local inference server.
- `AI_MODEL`: model identifier expected by that server.

The complete list is in [Configuration](configuration.md).

## 3. Configure Discord

In the Developer Portal, enable **Message Content Intent**. The bot also needs permission to:

- View channels and read message history.
- Send messages and embeds.
- Read message content.
- Manage its own messages (needed to replace the previous combo notification).
- Use application commands.

Invite it with the relevant bot and application-command scopes. Keep the token private.

## 4. Start local inference

Start a model that can follow structured scoring instructions and return JSON. The bot calls the OpenAI-compatible `/v1/chat/completions` endpoint.

For example, with llama.cpp server:

```bash
llama-server -m /path/to/model.gguf --host 127.0.0.1 --port 8080
```

Then set `AI_HOST=127.0.0.1`, `AI_PORT=8080`, and `AI_MODEL` to the server's model identifier. The model must support the requested JSON response format. Model quality matters most for grammar, relevance, humour, and critical-effect classification.

## 5. Run

From the repository root:

```bash
python -m src.main
```

The bot syncs slash commands on startup. Each configured channel maintains its own match state.

## 6. Run tests

```bash
python tests/run.py
```

Or:

```bash
python -m pytest
```

For development, run the type checker and linter too:

```bash
basedpyright
ruff check src tests
```

## Troubleshooting

| Symptom | Check |
|---|---|
| Bot does not see messages | Message Content Intent is enabled in the Developer Portal and in code |
| No slash commands | Bot was invited with `applications.commands`; check startup logs |
| AI evaluation fails | Verify the endpoint, model name, JSON mode support, and server logs |
| Bot cannot replace an embed | Grant it permission to manage its own messages |
| No game starts | Ensure the channel ID is in `DISCORD_CHANNEL_IDS` and send a valid attack |
