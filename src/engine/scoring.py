"""Deterministic damage math around AI-provided quality dimensions."""
from __future__ import annotations
from dataclasses import dataclass
from collections.abc import Mapping
from .acronym import validate_expansion
from .models import Evaluation


@dataclass(slots=True)
class DamageBreakdown:
    base: float
    quality_score: float
    length_value: float
    rarity_score: float
    raw_damage: float
    dimensions: dict[str, float]


def score_attack(shorthand: str, expansion: str, evaluation: Evaluation,
                 *, weights: Mapping[str, float], base_damage: float = 10.0) -> DamageBreakdown:
    parsed = validate_expansion(shorthand, expansion)
    if not parsed.valid:
        raise ValueError(parsed.error or "Invalid reverse acronym.")
    total_weight = sum(weights.values()) or 1.0
    quality = sum(evaluation.scores[key] * weights.get(key, 0.0)
                  for key in evaluation.scores) / total_weight
    words = [word for word in expansion.split() if word]
    chars = sum(char.isalnum() for char in expansion)
    length_value = chars + len(words) * 2.5
    length_multiplier = 1.0 + length_value / 100.0
    raw = base_damage * quality * length_multiplier
    return DamageBreakdown(
        base=base_damage, quality_score=quality, length_value=length_value,
        rarity_score=evaluation.rarity, raw_damage=raw,
        dimensions={**evaluation.scores, "length": length_value},
    )
