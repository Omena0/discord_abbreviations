import aiosqlite
import pytest

from src.engine.game import Match
from src.engine.models import Evaluation, SpecialEffect, TargetMode
from src.engine.scoring import DamageBreakdown
from src.engine.store import GameStore


def test_combo_multiplier_increments_per_attack():
    match = Match(1)
    match.join(1, "one")
    match.join(2, "two")
    evaluation = Evaluation(.5, .5, .5, .5)
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    first = match.apply_attack(1, breakdown, evaluation)
    second = match.apply_attack(1, breakdown, evaluation)
    assert first.combo_multiplier == 1.0
    assert second.combo_multiplier == 1.1


def test_brutal_crit_multiplier():
    match = Match(1)
    match.join(1, "one")
    match.join(2, "two")
    evaluation = Evaluation(.5, .5, .5, .5, effect=SpecialEffect.BRUTAL)
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    result = match.apply_attack(1, breakdown, evaluation)
    assert result.critical_multiplier == 1.5



def test_stacked_critical_effects_multiply():
    match = Match(1)
    match.join(1, "one")
    match.join(2, "two")
    evaluation = Evaluation(
        .5, .5, .5, .5,
        effects=[SpecialEffect.BRUTAL, SpecialEffect.REVERSE_CRIT],
    )
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    result = match.apply_attack(1, breakdown, evaluation)
    assert result.critical_multiplier == 2.25


def test_self_glaze_heals_and_reduces_damage():
    match = Match(1)
    attacker = match.join(1, "one")
    match.join(2, "two")
    attacker.hp = 200
    evaluation = Evaluation(.5, .5, .5, .5, effects=[SpecialEffect.SELF_GLAZE],
                            self_heal_fraction=.5)
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    result = match.apply_attack(1, breakdown, evaluation)
    assert result.healing == 5
    assert attacker.hp == 205
    assert result.combo_total_damage == 5

@pytest.mark.asyncio
async def test_abort_match_closes_active_database_record(tmp_path):
    store = GameStore(tmp_path / "game.sqlite3")
    await store.initialize()
    match = Match(123)
    match.join(1, "one")
    match.join(2, "two")
    await store.abort_match(match)

    async with aiosqlite.connect(store.path) as db:
        cursor = await db.execute(
            "SELECT active, winner_id FROM matches WHERE channel_id=?", (123,)
        )
        row = await cursor.fetchone()

    assert row == (0, None)



def test_biggest_turn_damage_tracks_actual_damage():
    match = Match(1)
    attacker = match.join(1, "attacker")
    target = match.join(2, "target")
    match.join(3, "next target")
    target.hp = 5
    attacker.targeting = TargetMode.ELIMS
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    evaluation = Evaluation(.5, .5, .5, .5)

    result = match.apply_attack(1, breakdown, evaluation)

    assert result.damage == 12.5
    assert attacker.turn_damage == 12.5
    assert attacker.biggest_turn_damage == 12.5



@pytest.mark.asyncio
async def test_initialize_closes_stale_active_matches(tmp_path):
    store = GameStore(tmp_path / "game.sqlite3")
    await store.initialize()
    async with aiosqlite.connect(store.path) as db:
        await db.execute("INSERT INTO matches(channel_id) VALUES(?)", (456,))
        await db.commit()

    await store.initialize()

    async with aiosqlite.connect(store.path) as db:
        cursor = await db.execute(
            "SELECT active FROM matches WHERE channel_id=?", (456,)
        )
        row = await cursor.fetchone()

    assert row == (0,)
