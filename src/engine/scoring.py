"""Deterministic damage math around AI-provided quality dimensions."""
from __future__ import annotations
from dataclasses import dataclass
from .acronym import validate_expansion
from .models import Evaluation


@dataclass(slots=True)
class DamageBreakdown:
    base: float
    quality_score: float
    length_score: float
    rarity_score: float
    raw_damage: float
    dimensions: dict[str, float]


def score_attack(shorthand: str, expansion: str, evaluation: Evaluation,
                 *, weights: dict[str, float], base_damage: float = 10.0) -> DamageBreakdown:
    parsed = validate_expansion(shorthand, expansion)
    if not parsed.valid:
        raise ValueError(parsed.error or "Invalid reverse acronym.")
    total_weight = sum(weights.values()) or 1.0
    quality = sum(evaluation.scores[k] * weights.get(k, 0.0)
                  for k in evaluation.scores) / total_weight
    words = [w for w in expansion.split() if w]
    chars = sum(ch.isalnum() for ch in expansion)
    length_value = chars + len(words) * 2.5
    # Soft saturation prevents absurdly long expansions from dominating everything.
    length_score = length_value / (length_value + 30.0)
    # Rarity is intentionally an AI feature until a frequency corpus is selected;
    # the judge's creativity/grammar scores carry the initial quality evaluation.
    rarity_score = 0.0
    raw = base_damage * quality * (1.0 + length_score)
    return DamageBreakdown(base_damage, quality, length_score, rarity_score, raw,
                           {**evaluation.scores, "length": length_score, "rarity": rarity_score})
