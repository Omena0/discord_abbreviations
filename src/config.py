"""Environment-backed application configuration."""
from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass(frozen=True, slots=True)
class Settings:
    discord_token: str
    channel_ids: tuple[int, ...]
    ignore_bots: bool
    include_bots_in_context: bool
    history_tokens: int
    ai_base_url: str
    ai_api_key: str
    ai_model: str
    ai_host: str
    ai_port: int
    ai_timeout_seconds: float
    ai_temperature: float
    ai_max_tokens: int
    database_path: Path
    starting_hp: float
    combo_step: float
    overkill_carry_multiplier: float
    next_turn_carry_multiplier: float
    default_targeting: str
    evaluation_debounce_seconds: float
    max_pending_evaluation_seconds: float
    default_elo: float
    elo_k: float
    admin_user_ids: frozenset[int]
    weights: dict[str, float]
    base_damage: float
    max_context_messages: int

    @classmethod
    def from_env(cls, env_file: str | Path = ".env") -> "Settings":
        load_dotenv(env_file)
        channels = tuple(int(x.strip()) for x in os.getenv("DISCORD_CHANNEL_IDS", "").split(",") if x.strip())
        admins = frozenset(int(x.strip()) for x in os.getenv("ADMIN_USER_IDS", "").split(",") if x.strip())
        ai_host = os.getenv("AI_HOST", "127.0.0.1")
        ai_port = _int("AI_PORT", 8080)
        return cls(
            discord_token=os.getenv("DISCORD_TOKEN", ""),
            channel_ids=channels,
            ignore_bots=_bool("IGNORE_BOTS", True),
            include_bots_in_context=_bool("INCLUDE_BOTS_IN_CONTEXT", True),
            history_tokens=_int("HISTORY_TOKENS", 300),
            ai_base_url=os.getenv("AI_BASE_URL", f"http://{ai_host}:{ai_port}/v1"),
            ai_api_key=os.getenv("AI_API_KEY", "local"),
            ai_model=os.getenv("AI_MODEL", "qwen"),
            ai_host=ai_host,
            ai_port=ai_port,
            ai_timeout_seconds=_float("AI_TIMEOUT_SECONDS", 120),
            ai_temperature=_float("AI_TEMPERATURE", 0),
            ai_max_tokens=_int("AI_MAX_TOKENS", 500),
            database_path=Path(os.getenv("DATABASE_PATH", "data/game.sqlite3")),
            starting_hp=_float("STARTING_HP", 250),
            combo_step=_float("COMBO_STEP", 0.1),
            overkill_carry_multiplier=_float("OVERKILL_CARRY_MULTIPLIER", 1.5),
            next_turn_carry_multiplier=_float("NEXT_TURN_CARRY_MULTIPLIER", 1.1),
            default_targeting=os.getenv("DEFAULT_TARGETING", "RANDOM").upper(),
            evaluation_debounce_seconds=_float("EVALUATION_DEBOUNCE_SECONDS", 1.0),
            max_pending_evaluation_seconds=_float("MAX_PENDING_EVALUATION_SECONDS", 30),
            default_elo=_float("DEFAULT_ELO", 1000),
            elo_k=_float("ELO_K", 32),
            admin_user_ids=admins,
            weights={
                "grammar": _float("WEIGHT_GRAMMAR", 0.35),
                "relevance": _float("WEIGHT_RELEVANCE", 0.20),
                "creativity": _float("WEIGHT_CREATIVITY", 0.15),
                "fun": _float("WEIGHT_FUN", 0.15),
                "rarity": _float("WEIGHT_RARITY", 0.15),
            },
            base_damage=_float("BASE_DAMAGE", 10),
            max_context_messages=_int("MAX_CONTEXT_MESSAGES", 100),
        )
