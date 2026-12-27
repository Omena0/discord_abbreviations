"""TETR.IO-inspired target selection: RANDOM, EVEN, ELIMS, PAYBACK."""
from __future__ import annotations
from random import Random
from collections.abc import Sequence
from .models import GamePlayer, TargetMode


def choose_target(attacker: GamePlayer, players: Sequence[GamePlayer],
                  rng: Random | None = None) -> GamePlayer | None:
    candidates = [p for p in players if p.alive and p.user_id != attacker.user_id]
    if not candidates:
        return None
    rng = rng if rng is not None else Random()
    mode = attacker.targeting
    if mode is TargetMode.PAYBACK:
        payback = [p for p in candidates if p.user_id == attacker.last_attacker_id]
        if payback:
            return payback[0]
        mode = TargetMode.RANDOM
    if mode is TargetMode.EVEN:
        # Prefer players who have received the least damage this match.
        minimum = min(p.damage_received for p in candidates)
        pool = [p for p in candidates if p.damage_received == minimum]
        return rng.choice(pool)
    if mode is TargetMode.ELIMS:
        # Prefer the lowest remaining HP (closest to elimination).
        minimum = min(p.hp for p in candidates)
        pool = [p for p in candidates if p.hp == minimum]
        return rng.choice(pool)
    return rng.choice(candidates)
