"""Match rules and cumulative combo damage resolution."""
from __future__ import annotations
from dataclasses import dataclass, field
from .models import Evaluation, GamePlayer, SpecialEffect, TargetMode
from .scoring import DamageBreakdown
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
    combo_total_damage: float = 0.0
    turn_bonus_multiplier: float = 1.0
    eliminated: list[int] = field(default_factory=list)
    breakdown: DamageBreakdown | None = None
    evaluation: Evaluation | None = None


class Match:
    def __init__(self, channel_id: int, starting_hp: float = 250.0,
                 combo_step: float = 0.1, overkill_multiplier: float = 1.5,
                 carry_multiplier: float = 1.1) -> None:
        self.channel_id = channel_id
        self.starting_hp = starting_hp
        self.combo_step = combo_step
        self.overkill_multiplier = overkill_multiplier
        self.carry_multiplier = carry_multiplier
        self.players: dict[int, GamePlayer] = {}
        self.combo_owner: int | None = None
        self.combo_count = 0
        self.combo_base_damage = 0.0
        self.combo_applied_damage = 0.0
        self.combo_notification_damage = 0.0
        self.combo_turn_bonus = 1.0
        self.placements: list[int] = []
        self.finished = False

    def join(self, user_id: int, username: str, elo: float = 1000.0) -> GamePlayer:
        player = self.players.get(user_id)
        if player:
            player.username = username
            return player
        player = GamePlayer(user_id, username, self.starting_hp, elo=elo)
        self.players[user_id] = player
        return player

    def set_targeting(self, user_id: int, mode: TargetMode) -> None:
        self.players[user_id].targeting = mode

    @staticmethod
    def _critical_multiplier(evaluation: Evaluation) -> float:
        effects = evaluation.active_effects
        multiplier = 1.0
        if SpecialEffect.BRUTAL in effects:
            multiplier *= 1.5
        if SpecialEffect.REVERSE_CRIT in effects:
            multiplier *= 1.5
        if SpecialEffect.PARTIAL_REVERSE_CRIT in effects:
            multiplier *= 1.1
        return multiplier

    def apply_attack(self, attacker_id: int, breakdown: DamageBreakdown,
                     evaluation: Evaluation) -> AttackResult:
        """Apply incremental damage while basing combo bonus on cumulative damage."""
        if self.finished:
            raise RuntimeError("Match has ended.")
        attacker = self.players[attacker_id]
        if not attacker.alive:
            raise RuntimeError("Eliminated players cannot attack.")

        if self.combo_owner != attacker_id:
            self.combo_owner = attacker_id
            self.combo_count = 0
            self.combo_base_damage = 0.0
            self.combo_applied_damage = 0.0
            self.combo_notification_damage = 0.0
            self.combo_turn_bonus = attacker.next_turn_multiplier
            attacker.next_turn_multiplier = 1.0
            attacker.turn_damage = 0.0

        self.combo_count += 1
        combo_multiplier = 1.0 + self.combo_step * (self.combo_count - 1)
        critical_multiplier = self._critical_multiplier(evaluation)
        attack_power = breakdown.raw_damage * critical_multiplier * self.combo_turn_bonus
        healing = 0.0
        if SpecialEffect.SELF_GLAZE in evaluation.active_effects:
            potential_heal = attack_power * evaluation.self_heal_fraction
            healing = min(max(0.0, self.starting_hp - attacker.hp), potential_heal)
            attacker.hp += healing
            attack_power -= healing

        self.combo_base_damage += attack_power
        cumulative = self.combo_base_damage * combo_multiplier
        incremental = max(0.0, cumulative - self.combo_applied_damage)
        self.combo_applied_damage = cumulative
        self.combo_notification_damage = cumulative

        target = choose_target(attacker, list(self.players.values()))
        last_target_id: int | None = None
        eliminated: list[int] = []
        actual_damage = 0.0
        if target and incremental > 0:
            remaining = incremental
            carry_factor = self.overkill_multiplier
            while target is not None and remaining > 0:
                last_target_id = target.user_id
                target.last_attacker_id = attacker_id
                dealt = min(target.hp, remaining)
                target.hp = max(0.0, target.hp - dealt)
                target.damage_received += dealt
                attacker.damage_dealt += dealt
                actual_damage += dealt
                remaining -= dealt
                if target.hp > 0:
                    break
                target.alive = False
                eliminated.append(target.user_id)
                attacker.kills += 1
                self.placements.insert(0, target.user_id)
                candidates = [p for p in self.players.values()
                              if p.alive and p.user_id != attacker_id]
                if not candidates:
                    target = None
                    break
                # Excess damage transfers once at 1.5x; a successful carry
                # also grants the attacker 1.1x on their next combo/turn.
                if remaining <= 0:
                    target = None
                    break
                remaining *= carry_factor
                attacker.next_turn_multiplier = self.carry_multiplier
                carry_factor = 1.0
                target = choose_target(attacker, candidates)

        attacker.total_attacks += 1
        attacker.turn_damage += actual_damage
        attacker.biggest_turn_damage = max(
            attacker.biggest_turn_damage, attacker.turn_damage
        )
        result = AttackResult(
            attacker_id=attacker_id, target_id=last_target_id,
            damage=actual_damage, healing=healing, combo_count=self.combo_count,
            combo_multiplier=combo_multiplier, critical_multiplier=critical_multiplier,
            combo_total_damage=self.combo_notification_damage,
            turn_bonus_multiplier=self.combo_turn_bonus, eliminated=eliminated,
            breakdown=breakdown, evaluation=evaluation,
        )
        alive = [p for p in self.players.values() if p.alive]
        if len(alive) <= 1 and len(self.players) >= 2:
            self.finished = True
            if alive:
                self.placements.insert(0, alive[0].user_id)
        return result

    def ordered_results(self) -> list[GamePlayer]:
        return [self.players[user_id] for user_id in self.placements if user_id in self.players]
