from src.engine.game import Match
from src.engine.models import Evaluation, SpecialEffect
from src.engine.scoring import DamageBreakdown


def test_combo_multiplier_increments_per_attack():
    match = Match(1)
    match.join(1, "one")
    match.join(2, "two")
    evaluation = Evaluation(.5, .5, .5, .5)
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    first = match.apply_attack(1, breakdown, evaluation, {})
    second = match.apply_attack(1, breakdown, evaluation, {})
    assert first.combo_multiplier == 1.0
    assert second.combo_multiplier == 1.1


def test_brutal_crit_multiplier():
    match = Match(1)
    match.join(1, "one")
    match.join(2, "two")
    evaluation = Evaluation(.5, .5, .5, .5, SpecialEffect.BRUTAL)
    breakdown = DamageBreakdown(10, .5, .5, 0, 10, {})
    result = match.apply_attack(1, breakdown, evaluation, {})
    assert result.critical_multiplier == 1.5
