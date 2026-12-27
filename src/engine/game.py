"""Match orchestration and damage application."""
from __future__ import annotations
from dataclasses import dataclass, field
from .models import Evaluation, GamePlayer, SpecialEffect, TargetMode
from .scoring import DamageBreakdown, score_attack
from .targeting import choose_target


@dataclass(slots=True)
class AttackResult:
    attacker_id: int
    target_id: int | None
    damage: float
    healing: float
    combo_count: int
    combo_multiplier: float
    critical_multiplier: float
    eliminated: list[int] = field(default_factory=list)
    breakdown: DamageBreakdown | None = None
    evaluation: Evaluation | None = None


class Match:
    def __init__(self, channel_id: int, starting_hp: float = 250,
                 combo_step: float = 0.1, overkill_multiplier: float = 1.5,
                 carry_multiplier: float = 1.1):
        self.channel_id = channel_id
        self.starting_hp = starting_hp
        self.combo_step = combo_step
        self.overkill_multiplier = overkill_multiplier
        self.carry_multiplier = carry_multiplier
        self.players: dict[int, GamePlayer] = {}
        self.combo_owner: int | None = None
        self.combo_count = 0
        self.pending_damage: dict[int, float] = {}
        self.placements: list[int] = []
        self.finished = False

    def join(self, user_id: int, username: str, elo: float = 1000,
             targeting: TargetMode = TargetMode.RANDOM) -> GamePlayer:
        player = self.players.get(user_id)
        if player:
            player.username = username
            return player
        player = GamePlayer(user_id, username, self.starting_hp, elo=elo, targeting=targeting)
        self.players[user_id] = player
        return player

    def set_targeting(self, user_id: int, mode: TargetMode) -> None:
        self.players[user_id].targeting = mode

    def apply_attack(self, attacker_id: int, breakdown: DamageBreakdown,
                     evaluation: Evaluation, weights: dict[str, float]) -> AttackResult:
        if self.finished:
            raise RuntimeError("Match has ended.")
        attacker = self.players[attacker_id]
        if not attacker.alive:
            raise RuntimeError("Eliminated players cannot attack.")
        if self.combo_owner == attacker_id:
            self.combo_count += 1
        else:
            self.combo_owner, self.combo_count = attacker_id, 1
        combo_multiplier = 1.0 + self.combo_step * (self.combo_count - 1)
        raw = breakdown.raw_damage
        # Combo is applied to this attack's contribution; bot coalesces same-turn
        # pending notifications and reports the aggregate combo total.
        damage = raw * combo_multiplier
        critical_multiplier = 1.0
        if evaluation.effect is SpecialEffect.BRUTAL:
            critical_multiplier = 1.5
        elif evaluation.effect is SpecialEffect.PARTIAL_REVERSE_CRIT:
            critical_multiplier = 1.1
        elif evaluation.effect is SpecialEffect.REVERSE_CRIT:
            critical_multiplier = 1.5
        damage *= critical_multiplier
        healing = 0.0
        if evaluation.effect is SpecialEffect.SELF_GLAZE:
            healing = min(self.starting_hp - attacker.hp, damage * evaluation.self_heal_fraction)
            attacker.hp += healing
            damage -= healing

        target = choose_target(attacker, list(self.players.values()))
        eliminated: list[int] = []
        actual_damage = 0.0
        if target and damage > 0:
            target.last_attacker_id = attacker_id
            remaining = damage
            carry_factor = self.overkill_multiplier
            while target and remaining > 0:
                dealt = min(target.hp, remaining)
                target.hp -= dealt
                target.damage_received += dealt
                attacker.damage_dealt += dealt
                actual_damage += dealt
                remaining -= dealt
                if target.hp <= 0:
                    target.alive = False
                    eliminated.append(target.user_id)
                    attacker.kills += 1
                    self.placements.insert(0, target.user_id)
                    candidates = [p for p in self.players.values() if p.alive and p.user_id != attacker_id]
                    if not candidates:
                        target = None
                        break
                    target = choose_target(attacker, candidates)
                    remaining *= carry_factor
                    carry_factor = 1.0  # 1.5x applies once, never recursively.
                    if target:
                        target.last_attacker_id = attacker_id
                else:
                    break
        attacker.total_attacks += 1
        attacker.turn_damage += actual_damage
        result = AttackResult(attacker_id, target.user_id if target else None, actual_damage,
                              healing, self.combo_count, combo_multiplier,
                              critical_multiplier, eliminated, breakdown, evaluation)
        alive = [p for p in self.players.values() if p.alive]
        if len(alive) <= 1 and len(self.players) >= 2:
            self.finished = True
            if alive:
                self.placements.insert(0, alive[0].user_id)
        return result

    def ordered_results(self) -> list[GamePlayer]:
        return [self.players[user_id] for user_id in self.placements if user_id in self.players]
