"""Run with: python -m src.main"""
from __future__ import annotations
import logging
from .config import Settings
from .bot.client import AbbreviationBot, register_commands


def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()
    if not settings.discord_token:
        raise SystemExit("DISCORD_TOKEN is missing from .env")
    if not settings.channel_ids:
        raise SystemExit("DISCORD_CHANNEL_IDS must contain at least one channel ID")
    bot = AbbreviationBot(settings)
    register_commands(bot)
    bot.run(settings.discord_token)


if __name__ == "__main__":
    main()
