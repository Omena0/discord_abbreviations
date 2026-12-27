"""Per-channel Discord game coordination and debounced AI evaluation."""
from __future__ import annotations
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Sequence
import discord
from ..config import Settings
from ..engine.acronym import parse_attack
from ..engine.game import AttackResult, Match
from ..engine.judge import AIJudge
from ..engine.models import AttackParse, Evaluation, TargetMode
from ..engine.scoring import DamageBreakdown, score_attack
from ..engine.store import GameStore
from ..formatter import DiscordMessageFormatter, FormatterPreset

log = logging.getLogger(__name__)


@dataclass(slots=True)
class ChannelState:
    match: Match | None = None
    history: list[discord.Message] = field(default_factory=list)
    tasks: dict[int, asyncio.Task[None]] = field(default_factory=dict)
    revisions: dict[int, int] = field(default_factory=dict)
    pending_attacks: dict[int, list[tuple[discord.Message, AttackParse]]] = field(default_factory=dict)
    notifications: dict[int, discord.Message] = field(default_factory=dict)
    event_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    apply_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    current_attacker_id: int | None = None
    finish_notified: bool = False


class ReasoningView(discord.ui.View):
    def __init__(self, reasoning: str) -> None:
        super().__init__(timeout=300)
        self.reasoning = reasoning or "No explanation returned by the judge."

    @discord.ui.button(label="AI evaluation details", style=discord.ButtonStyle.secondary)
    async def show_reasoning(self, interaction: discord.Interaction,
                             button: discord.ui.Button) -> None:
        await interaction.response.send_message(self.reasoning[:1900], ephemeral=True)


class GameService:
    def __init__(self, client: discord.Client, settings: Settings) -> None:
        self.client, self.settings = client, settings
        self.store = GameStore(settings.database_path)
        self.judge = AIJudge(settings.ai_base_url, settings.ai_api_key, settings.ai_model,
                             settings.ai_timeout_seconds, settings.ai_temperature,
                             settings.ai_max_tokens)
        self.formatter = DiscordMessageFormatter(preset=FormatterPreset.STANDARD)
        self.channels: dict[int, ChannelState] = {}

    async def initialize(self) -> None:
        await self.store.initialize()

    def state(self, channel_id: int) -> ChannelState:
        return self.channels.setdefault(channel_id, ChannelState())

    async def on_message(self, message: discord.Message) -> None:
        if message.channel.id not in self.settings.channel_ids:
            return
        state = self.state(message.channel.id)
        async with state.event_lock:
            if message.author.bot:
                if self.settings.include_bots_in_context:
                    state.history.append(message)
                    state.history = state.history[-self.settings.max_context_messages:]
                return

            parsed = parse_attack(message.content)
            if parsed is None:
                state.history.append(message)
                state.history = state.history[-self.settings.max_context_messages:]
                return
            if not parsed.valid:
                state.history.append(message)
                state.history = state.history[-self.settings.max_context_messages:]
                await self._invalid(message, parsed.error or "Invalid acronym alignment.")
                return

            if state.match is None or state.match.finished:
                state.match = Match(
                    message.channel.id, self.settings.starting_hp, self.settings.combo_step,
                    self.settings.overkill_carry_multiplier,
                    self.settings.next_turn_carry_multiplier,
                )
                state.pending_attacks.clear()
                state.current_attacker_id = None
                state.notifications.clear()
                state.finish_notified = False

            elo = await self.store.get_elo(message.author.id, self.settings.default_elo)
            async with state.apply_lock:
                is_new_player = message.author.id not in state.match.players
                player = state.match.join(message.author.id, message.author.display_name, elo)
                if is_new_player:
                    try:
                        player.targeting = TargetMode(self.settings.default_targeting)
                    except ValueError:
                        player.targeting = TargetMode.RANDOM
                elif not player.alive:
                    await self._invalid(message, "You have been eliminated from this match.")
                    return

            previous_attacker = state.current_attacker_id
            if previous_attacker is not None and previous_attacker != message.author.id:
                # Flush before appending the new attack, so the prior judge sees
                # only messages that actually preceded its attack.
                await self._force_flush(message.channel, previous_attacker, state)
                if state.match and state.match.finished:
                    return

            state.history.append(message)
            state.history = state.history[-self.settings.max_context_messages:]
            state.current_attacker_id = message.author.id
            async with state.apply_lock:
                state.pending_attacks.setdefault(message.author.id, []).append((message, parsed))
                if sum(p.alive for p in state.match.players.values()) >= 2:
                    self._restart_evaluation(message.channel, message.author.id, state)

    def _restart_evaluation(self, channel: discord.abc.Messageable,
                            user_id: int, state: ChannelState) -> None:
        old = state.tasks.get(user_id)
        if old and not old.done():
            old.cancel()
        state.revisions[user_id] = state.revisions.get(user_id, 0) + 1
        revision = state.revisions[user_id]
        state.tasks[user_id] = asyncio.create_task(
            self._evaluate_batch(channel, user_id, state, revision,
                                 self.settings.evaluation_debounce_seconds)
        )

    async def _force_flush(self, channel: discord.abc.Messageable,
                           user_id: int, state: ChannelState) -> None:
        async with state.apply_lock:
            has_pending = bool(state.pending_attacks.get(user_id))
        if not has_pending:
            return
        # Wait for any in-flight state mutation before cancelling/restarting it.
        async with state.apply_lock:
            pass
        old = state.tasks.pop(user_id, None)
        if old and not old.done():
            old.cancel()
            await asyncio.gather(old, return_exceptions=True)
        state.revisions[user_id] = state.revisions.get(user_id, 0) + 1
        await self._evaluate_batch(channel, user_id, state,
                                   state.revisions[user_id], delay=0)

    async def _evaluate_batch(self, channel: discord.abc.Messageable, user_id: int,
                              state: ChannelState, revision: int, delay: float) -> None:
        try:
            if delay:
                await asyncio.sleep(delay)
            batch: list[tuple[discord.Message, AttackParse]] = list(
                state.pending_attacks.get(user_id, ())
            )
            if not batch:
                return
            batch_ids = {message.id for message, _ in batch}
            context_messages = list(state.history[-self.settings.max_context_messages:])
            context = self._context_text([m for m in context_messages if m.id not in batch_ids])
            previous: list[dict[str, str]] = [
                {"author": m.author.display_name, "content": m.content}
                for m in context_messages
                if not m.author.bot and m.author.id != user_id and m.id not in batch_ids
            ]

            # Complete AI calls before changing game state so cancellation/restarts
            # never leave half a combo applied.
            evaluated: list[tuple[discord.Message, AttackParse, Evaluation, DamageBreakdown]] = []
            async with asyncio.timeout(self.settings.max_pending_evaluation_seconds):
                for message, parsed in batch:
                    evaluation = await self.judge.evaluate(
                        context=context, author=message.author.display_name,
                        shorthand=parsed.shorthand, expansion=parsed.expansion,
                        previous_messages=previous)
                    breakdown = score_attack(
                        parsed.shorthand, parsed.expansion, evaluation,
                        weights=self.settings.weights, base_damage=self.settings.base_damage)
                    evaluated.append((message, parsed, evaluation, breakdown))

            async with state.apply_lock:
                if state.revisions.get(user_id) != revision:
                    return
                if len(state.pending_attacks.get(user_id, ())) != len(batch):
                    return
                results: list[tuple[discord.Message, AttackParse, AttackResult]] = []
                for message, parsed, evaluation, breakdown in evaluated:
                    if state.match is None or state.match.finished:
                        break
                    result = state.match.apply_attack(
                        user_id, breakdown, evaluation)
                    results.append((message, parsed, result))
                state.pending_attacks.pop(user_id, None)
                if results:
                    match = state.match
                    assert match is not None
                    await self._notify(channel, results, state)
                    for message, parsed, result in results:
                        evaluation = result.evaluation
                        assert evaluation is not None
                        await self.store.record_attack(
                            channel_id=message.channel.id, attacker_id=user_id,
                            username=message.author.display_name, target_id=result.target_id,
                            message_id=message.id, shorthand=parsed.shorthand,
                            expansion=parsed.expansion, damage=result.damage,
                            evaluation=evaluation,
                            turn_damage=match.players[user_id].turn_damage)
                if state.match and state.match.finished and not state.finish_notified:
                    state.finish_notified = True
                    await self._finish(channel, state)
        except asyncio.CancelledError:
            return
        except Exception:
            log.exception("Attack evaluation or resolution failed")
            current = asyncio.current_task()
            for task in list(state.tasks.values()):
                if task is not current and not task.done():
                    task.cancel()
            if state.match:
                state.match.finished = True
                try:
                    await self.store.abort_match(state.match)
                except Exception:
                    log.exception("Failed to persist aborted match")
            state.pending_attacks.clear()
            state.current_attacker_id = None
            await channel.send(
                "Game ended: attack processing failed. Check the bot logs and local AI server.")
        finally:
            if state.revisions.get(user_id) == revision:
                state.tasks.pop(user_id, None)

    def _context_text(self, messages: Sequence[discord.Message]) -> str:
        return self.formatter.format_messages(messages)[-self.settings.history_tokens * 4:]

    async def _invalid(self, message: discord.Message, reason: str) -> None:
        await message.channel.send(embed=discord.Embed(
            title="Invalid reverse acronym", description=reason, color=discord.Color.red()))

    async def _notify(self, channel: discord.abc.Messageable, results: Sequence[tuple[discord.Message, AttackParse, AttackResult]],
                      state: ChannelState) -> None:
        _, parsed, result = results[-1]
        match = state.match
        assert match is not None
        attacker = match.players[result.attacker_id]
        target = match.players.get(result.target_id) if result.target_id else None
        previous = state.notifications.get(result.attacker_id)
        if previous:
            try:
                await previous.delete()
            except discord.NotFound:
                pass
            except discord.Forbidden:
                log.warning("Cannot delete previous attack notification in channel %s",
                            getattr(channel, "id", "unknown"))
        embed = discord.Embed(title=f"{attacker.username} attacked!",
                              description=f"**{parsed.shorthand}** = {parsed.expansion}",
                              color=discord.Color.orange())
        embed.add_field(name="Damage dealt this turn", value=f"**{attacker.turn_damage:.2f}**", inline=True)
        embed.add_field(name="Combo", value=f"**×{result.combo_multiplier:.2f}**", inline=True)
        embed.add_field(name="Turn bonus", value=f"**×{result.turn_bonus_multiplier:.2f}**", inline=True)
        embed.add_field(name="Critical", value=f"**×{result.critical_multiplier:.2f}**", inline=True)
        if result.healing:
            embed.add_field(name="Healing", value=f"**+{result.healing:.2f} HP**", inline=True)
        if target:
            embed.add_field(name="Target", value=target.username, inline=True)
            embed.add_field(name="Target HP", value=f"**{target.hp:.2f} / {match.starting_hp:.0f}**", inline=True)
        if result.breakdown:
            dimensions = ", ".join(f"{key}: {value:.2f}"
                                   for key, value in result.breakdown.dimensions.items())
            embed.set_footer(text=dimensions[:2048])
        sent = await channel.send(embed=embed, view=ReasoningView(result.evaluation.reasoning if result.evaluation else ""))
        state.notifications[result.attacker_id] = sent
        for _, _, attack_result in results:
            for eliminated_id in attack_result.eliminated:
                await channel.send(embed=discord.Embed(
                    title=f"{match.players[eliminated_id].username} was eliminated!",
                    color=discord.Color.dark_red()))

    async def _finish(self, channel: discord.abc.Messageable, state: ChannelState) -> None:
        match = state.match
        if not match:
            return
        current = asyncio.current_task()
        for task in list(state.tasks.values()):
            if task is not current and not task.done():
                task.cancel()
        state.pending_attacks.clear()
        winner = next((p for p in match.players.values() if p.alive), None)
        placements = "\n".join(
            f"{i}. {match.players[user_id].username}"
            for i, user_id in enumerate(match.placements, 1))
        await channel.send(embed=discord.Embed(
            title=f"{winner.username} wins!" if winner else "Game over",
            description=placements or "No placement data.", color=discord.Color.gold()))
        await self.store.finish_match(match, self.settings.elo_k)

    async def set_targeting(self, channel_id: int, user_id: int, mode: TargetMode) -> None:
        state = self.state(channel_id)
        if not state.match or user_id not in state.match.players:
            raise ValueError("You are not in an active game.")
        state.match.set_targeting(user_id, mode)
