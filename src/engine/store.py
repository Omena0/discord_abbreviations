"""SQLite persistence for active matches and cross-match player statistics."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiosqlite

from .game import Match
from .models import Evaluation


class GameStore:
    def __init__(self, path: Path | str) -> None:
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
            # Match state is in memory; close records left active by a previous process.
            await db.execute(
                "UPDATE matches SET active=0,ended_at=CURRENT_TIMESTAMP WHERE active=1"
            )
            await db.commit()

    async def _active_match_id(self, db: aiosqlite.Connection, channel_id: int) -> int:
        cur = await db.execute(
            "SELECT id FROM matches WHERE channel_id=? AND active=1 ORDER BY id DESC LIMIT 1",
            (channel_id,),
        )
        row = await cur.fetchone()
        if row is not None:
            return int(row[0])
        cur = await db.execute("INSERT INTO matches(channel_id) VALUES(?)", (channel_id,))
        match_id = cur.lastrowid
        if match_id is None:
            raise RuntimeError("SQLite did not return an ID for the new match.")
        return match_id

    async def record_attack(self, *, channel_id: int, attacker_id: int, username: str,
                            target_id: int | None, message_id: int, shorthand: str,
                            expansion: str, damage: float, evaluation: Evaluation,
                            turn_damage: float = 0.0) -> None:
        async with aiosqlite.connect(self.path) as db:
            match_id = await self._active_match_id(db, channel_id)
            await db.execute(
                """INSERT INTO attacks(match_id,channel_id,attacker_id,target_id,message_id,
                   shorthand,expansion,damage,evaluation_json) VALUES(?,?,?,?,?,?,?,?,?)""",
                (match_id, channel_id, attacker_id, target_id, message_id, shorthand,
                 expansion, damage, json.dumps({
                     **evaluation.scores,
                     "effects": [effect.value for effect in evaluation.active_effects],
                     "reverse_coverage": evaluation.reverse_coverage,
                 })),
            )
            await db.execute(
                """INSERT INTO player_stats(user_id,username,damage,attacks,biggest_turn)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,
                   damage=damage+excluded.damage, attacks=attacks+1,
                   biggest_turn=MAX(biggest_turn,excluded.biggest_turn)""",
                (attacker_id, username, damage, 1, turn_damage),
            )
            await db.commit()

    async def finish_match(self, match: Match, elo_k: float = 32.0) -> None:
        winner = next((p for p in match.players.values() if p.alive), None)
        placements = match.placements
        async with aiosqlite.connect(self.path) as db:
            match_id = await self._active_match_id(db, match.channel_id)
            await db.execute(
                """UPDATE matches SET active=0,ended_at=CURRENT_TIMESTAMP,winner_id=?,
                   placements_json=? WHERE id=?""",
                (winner.user_id if winner else None, json.dumps(placements), match_id),
            )
            # Ensure all participants have a global row before applying match deltas.
            for player in match.players.values():
                await db.execute(
                    "INSERT INTO player_stats(user_id,username) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET username=excluded.username",
                    (player.user_id, player.username),
                )
                await db.execute(
                    """INSERT OR REPLACE INTO match_players(
                       match_id,user_id,username,hp,alive,kills,damage_dealt,damage_received,
                       attacks,elo,targeting,last_attacker_id)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (match_id, player.user_id, player.username, player.hp, int(player.alive),
                     player.kills, player.damage_dealt, player.damage_received,
                     player.total_attacks, player.elo, player.targeting.value,
                     player.last_attacker_id),
                )
            # Pairwise Elo update: winner gains against each eliminated player.
            if winner:
                for opponent in match.players.values():
                    if opponent.user_id == winner.user_id:
                        continue
                    expected = 1.0 / (1.0 + 10 ** ((opponent.elo - winner.elo) / 400.0))
                    delta = elo_k * (1.0 - expected)
                    await db.execute("UPDATE player_stats SET elo=elo+? WHERE user_id=?",
                                     (delta, winner.user_id))
                    await db.execute("UPDATE player_stats SET elo=elo-? WHERE user_id=?",
                                     (delta, opponent.user_id))
            for player in match.players.values():
                await db.execute(
                    """UPDATE player_stats SET eliminations=eliminations+?,
                       biggest_turn=MAX(biggest_turn,?) WHERE user_id=?""",
                    (player.kills, max(player.biggest_turn_damage, player.turn_damage), player.user_id),
                )
            if winner:
                await db.execute("UPDATE player_stats SET victories=victories+1 WHERE user_id=?",
                                 (winner.user_id,))
            await db.commit()

    async def abort_match(self, match: Match) -> None:
        """Close a match without awarding a winner (AI failure or admin reset)."""
        async with aiosqlite.connect(self.path) as db:
            match_id = await self._active_match_id(db, match.channel_id)
            await db.execute(
                """UPDATE matches SET active=0,ended_at=CURRENT_TIMESTAMP,winner_id=NULL,
                   placements_json=? WHERE id=?""",
                (json.dumps(match.placements), match_id),
            )
            for player in match.players.values():
                await db.execute(
                    """INSERT INTO player_stats(user_id,username) VALUES(?,?)
                       ON CONFLICT(user_id) DO UPDATE SET username=excluded.username""",
                    (player.user_id, player.username),
                )
                await db.execute(
                    """INSERT OR REPLACE INTO match_players(
                       match_id,user_id,username,hp,alive,kills,damage_dealt,damage_received,
                       attacks,elo,targeting,last_attacker_id)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (match_id, player.user_id, player.username, player.hp, int(player.alive),
                     player.kills, player.damage_dealt, player.damage_received,
                     player.total_attacks, player.elo, player.targeting.value,
                     player.last_attacker_id),
                )
            await db.commit()

    async def get_elo(self, user_id: int, default: float = 1000.0) -> float:
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute("SELECT elo FROM player_stats WHERE user_id=?", (user_id,))
            row = await cur.fetchone()
            return float(row[0]) if row else default

    async def leaderboard(self, metric: str, limit: int = 10) -> list[dict[str, Any]]:
        allowed = {"elo", "eliminations", "damage", "attacks", "victories", "biggest_turn"}
        if metric not in allowed:
            raise ValueError("Unsupported leaderboard metric.")
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                f"SELECT user_id,username,{metric} AS value FROM player_stats ORDER BY value DESC LIMIT ?",
                (limit,),
            )
            return [dict(row) for row in await cur.fetchall()]
