"""SQLite persistence for active matches and cross-match player statistics."""
from __future__ import annotations
import json
from pathlib import Path
import aiosqlite


class GameStore:
    def __init__(self, path: Path | str):
        self.path = str(path)

    async def initialize(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS matches (
              id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER NOT NULL,
              started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, ended_at TEXT,
              winner_id INTEGER, placements_json TEXT NOT NULL DEFAULT '[]', active INTEGER NOT NULL DEFAULT 1
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_match_per_channel
              ON matches(channel_id) WHERE active=1;
            CREATE TABLE IF NOT EXISTS match_players (
              match_id INTEGER NOT NULL, user_id INTEGER NOT NULL, username TEXT NOT NULL,
              hp REAL NOT NULL, alive INTEGER NOT NULL DEFAULT 1, kills INTEGER NOT NULL DEFAULT 0,
              damage_dealt REAL NOT NULL DEFAULT 0, damage_received REAL NOT NULL DEFAULT 0,
              attacks INTEGER NOT NULL DEFAULT 0, elo REAL NOT NULL DEFAULT 1000,
              targeting TEXT NOT NULL DEFAULT 'RANDOM', last_attacker_id INTEGER,
              PRIMARY KEY(match_id,user_id)
            );
            CREATE TABLE IF NOT EXISTS player_stats (
              user_id INTEGER PRIMARY KEY, username TEXT NOT NULL, elo REAL NOT NULL DEFAULT 1000,
              eliminations INTEGER NOT NULL DEFAULT 0, damage REAL NOT NULL DEFAULT 0,
              attacks INTEGER NOT NULL DEFAULT 0, victories INTEGER NOT NULL DEFAULT 0,
              biggest_turn REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS attacks (
              id INTEGER PRIMARY KEY AUTOINCREMENT, match_id INTEGER NOT NULL, channel_id INTEGER NOT NULL,
              attacker_id INTEGER NOT NULL, target_id INTEGER, message_id INTEGER NOT NULL,
              shorthand TEXT NOT NULL, expansion TEXT NOT NULL, damage REAL NOT NULL,
              evaluation_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """)
            await db.commit()

    async def leaderboard(self, metric: str, limit: int = 10) -> list[dict]:
        allowed = {"elo", "eliminations", "damage", "attacks", "victories", "biggest_turn"}
        if metric not in allowed:
            raise ValueError("Unsupported leaderboard metric.")
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(f"SELECT user_id,username,{metric} AS value FROM player_stats ORDER BY value DESC LIMIT ?", (limit,))
            return [dict(row) for row in await cur.fetchall()]
