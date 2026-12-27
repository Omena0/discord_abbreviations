"""Pure data models shared by engine and bot."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypeAlias

Alignment: TypeAlias = list[tuple[str, str]]


class TargetMode(StrEnum):
    RANDOM = "RANDOM"
    EVEN = "EVEN"
    ELIMS = "ELIMS"
    PAYBACK = "PAYBACK"


class SpecialEffect(StrEnum):
    NONE = "none"
    BRUTAL = "brutal"
    SELF_GLAZE = "self_glaze"
    REVERSE_CRIT = "reverse_crit"
    PARTIAL_REVERSE_CRIT = "partial_reverse_crit"


@dataclass(slots=True)
class AttackParse:
    shorthand: str
    expansion: str
    normalized_target: str
    normalized_expansion: str
    valid: bool
    consumed: int
    total: int
    alignment: Alignment = field(default_factory=list)
    error: str | None = None


@dataclass(slots=True)
class Evaluation:
    grammar: float
    relevance: float
    creativity: float
    fun: float
    rarity: float = 0.0
    effect: SpecialEffect = SpecialEffect.NONE
    effects: list[SpecialEffect] = field(default_factory=list)
    reverse_coverage: float = 0.0
    self_heal_fraction: float = 0.5
    reasoning: str = ""

    @property
    def active_effects(self) -> set[SpecialEffect]:
        result = set(self.effects)
        if self.effect is not SpecialEffect.NONE:
            result.add(self.effect)
        return result

    @property
    def scores(self) -> dict[str, float]:
        return {"grammar": self.grammar, "relevance": self.relevance,
                "creativity": self.creativity, "fun": self.fun, "rarity": self.rarity}


@dataclass(slots=True)
class GamePlayer:
    user_id: int
    username: str
    hp: float
    alive: bool = True
    kills: int = 0
    damage_dealt: float = 0.0
    damage_received: float = 0.0
    total_attacks: int = 0
    elo: float = 1000.0
    targeting: TargetMode = TargetMode.RANDOM
    last_attacker_id: int | None = None
    attacks_in_combo: int = 0
    turn_damage: float = 0.0
    biggest_turn_damage: float = 0.0
    next_turn_multiplier: float = 1.0
