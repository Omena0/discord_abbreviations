"""Per-channel Discord game coordination and debounced AI evaluation."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

import discord

from ..config import Settings
from ..engine.acronym import parse_attack
from ..engine.game import Match
from ..engine.judge import AIJudge
from ..engine.models import Evaluation, TargetMode
from ..engine.scoring import score_attack
from ..engine.store import GameStore
from ..formatter import DiscordMessageFormatter, FormatterPreset

log = logging.getLogger(__name__)


@dataclass
class ChannelState:
    match: Match | None = None
    history: list[discord.Message] = field(default_factory=list)
    tasks: dict[int, asyncio.Task] = field(default_factory=dict)
    revisions: dict[int, int] = field(default_factory=dict)
    pending_attacks: dict[int, list[tuple[discord.Message, object]]] = field(default_factory=dict)
    notifications: dict[int, discord.Message] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ReasoningView(discord.ui.View):
    def __init__(self, reasoning: str):
        super().__init__(timeout=300)
        self.reasoning = reasoning or "No explanation returned by the judge."

    @discord.ui.button(label="AI evaluation details", style=discord.ButtonStyle.secondary)
    async def show_reasoning(self, interaction: discord.Interaction,
                             button: discord.ui.Button) -> None:
        await interaction.response.send_message(self.reasoning[:1900], ephemeral=True)


class GameService:
    def __init__(self, client: discord.Client, settings: Settings):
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
        if message.author.bot:
            if self.settings.include_bots_in_context:
                state.history.append(message)
                state.history = state.history[-self.settings.max_context_messages:]
            return

        state.history.append(message)
        state.history = state.history[-self.settings.max_context_messages:]
        parsed = parse_attack(message.content)
        if parsed is None:
            return
        if not parsed.valid:
            await self._invalid(message, parsed.error or "Invalid acronym alignment.")
            return

        async with state.lock:
            if state.match is None or state.match.finished:
                state.match = Match(
                    message.channel.id, self.settings.starting_hp, self.settings.combo_step,
                    self.settings.overkill_carry_multiplier,
                    self.settings.next_turn_carry_multiplier,
                )
                state.pending_attacks.clear()
            state.match.join(message.author.id, message.author.display_name,
                             self.settings.default_elo)
            state.pending_attacks.setdefault(message.author.id, []).append((message, parsed))

            alive_players = [p for p in state.match.players.values() if p.alive]
            if len(alive_players) < 2:
                # The opening attack is queued until a second distinct player joins.
                return
            # Every pending player's messages are evaluated together. New messages
            # from that player cancel/restart the task and are included in the batch.
            for player_id in tuple(state.pending_attacks):
                self._restart_evaluation(message.channel, player_id, state)

    def _restart_evaluation(self, channel: discord.abc.Messageable,
                            user_id: int, state: ChannelState) -> None:
        old = state.tasks.get(user_id)
        if old and not old.done():
            old.cancel()
        state.revisions[user_id] = state.revisions.get(user_id, 0) + 1
        revision = state.revisions[user_id]
        state.tasks[user_id] = asyncio.create_task(
            self._evaluate_batch(channel, user_id, state, revision)
        )

    async def _evaluate_batch(self, channel: discord.abc.Messageable, user_id: int,
                              state: ChannelState, revision: int) -> None:
        try:
            await asyncio.sleep(self.settings.evaluation_debounce_seconds)
            batch = list(state.pending_attacks.get(user_id, ()))
            if not batch:
                return
            context_messages = list(state.history[-self.settings.max_context_messages:])
            context = self._context_text(context_messages)
            previous = [
                {"author": m.author.display_name, "content": m.content}
                for m in context_messages if not m.author.bot
            ]

            # Complete all AI calls before mutating game state. Cancellation can
            # therefore safely restart the whole batch without double-applying hits.
            evaluated: list[tuple[discord.Message, object, Evaluation, object]] = []
            for message, parsed in batch:
                evaluation = await self.judge.evaluate(
                    context=context, author=message.author.display_name,
                    shorthand=parsed.shorthand, expansion=parsed.expansion,
                    previous_messages=previous,
                )
                breakdown = score_attack(
                    parsed.shorthand, parsed.expansion, evaluation,
                    weights=self.settings.weights, base_damage=self.settings.base_damage,
                )
                evaluated.append((message, parsed, evaluation, breakdown))

            async with state.lock:
                if state.revisions.get(user_id) != revision:
                    return
                current_batch = state.pending_attacks.get(user_id, [])
                if len(current_batch) != len(batch):
                    return
                results = []
                for message, parsed, evaluation, breakdown in evaluated:
                    if state.match is None or state.match.finished:
                        break
                    results.append((message, parsed, state.match.apply_attack(
                        user_id, breakdown, evaluation, self.settings.weights
                    )))
                state.pending_attacks.pop(user_id, None)
                if results:
                    await self._notify(channel, results, state)
                    for message, parsed, result in results:
                        await self.store.record_attack(
                            channel_id=message.channel.id, attacker_id=user_id,
                            target_id=result.target_id, message_id=message.id,
                            shorthand=parsed.shorthand, expansion=parsed.expansion,
                            damage=result.damage, evaluation=result.evaluation,
                        )
                if state.match and state.match.finished:
                    await self._finish(channel, state)
        except asyncio.CancelledError:
            return
        except Exception:
            log.exception("AI evaluation or attack resolution failed")
            if state.match:
                state.match.finished = True
            state.pending_attacks.clear()
            await channel.send(
                "Game ended: AI evaluation failed. Check the bot logs and local inference server."
            )
        finally:
            if state.revisions.get(user_id) == revision:
                state.tasks.pop(user_id, None)

    def _context_text(self, messages: list[discord.Message]) -> str:
        formatted = self.formatter.format_messages(messages)
        # Conservative approximation for the configured token budget (~4 chars/token).
        return formatted[-self.settings.history_tokens * 4:]

    async def _invalid(self, message: discord.Message, reason: str) -> None:
        embed = discord.Embed(title="Invalid reverse acronym", description=reason,
                              color=discord.Color.red())
        await message.channel.send(embed=embed)

    async def _notify(self, channel: discord.abc.Messageable, results: list,
                      state: ChannelState) -> None:
        last_message, parsed, result = results[-1]
        match = state.match
        attacker = match.players[result.attacker_id]
        target = match.players.get(result.target_id) if result.target_id else None
        # The previous same-player notification is replaced, not accumulated in chat.
        previous = state.notifications.get(result.attacker_id)
        if previous:
            try:
                await previous.delete()
            except discord.NotFound:
                pass
            except discord.Forbidden:
                log.warning("Cannot delete previous attack notification in channel %s",
                            last_message.channel.id)

        embed = discord.Embed(
            title=f"{attacker.username} attacked!",
            description=f"**{parsed.shorthand}** = {parsed.expansion}",
            color=discord.Color.orange(),
        )
        embed.add_field(name="Damage this attack", value=f"**{result.damage:.2f}**", inline=True)
        embed.add_field(name="Combo total", value=f"**{result.combo_total_damage:.2f}**", inline=True)
        embed.add_field(name="Combo multiplier", value=f"**×{result.combo_multiplier:.2f}**", inline=True)
        embed.add_field(name="Critical multiplier", value=f"**×{result.critical_multiplier:.2f}**", inline=True)
        if result.healing:
            embed.add_field(name="Healing", value=f"**+{result.healing:.2f} HP**", inline=True)
        if target:
            embed.add_field(name="Target", value=target.username, inline=True)
            embed.add_field(name="Target HP", value=f"**{target.hp:.2f} / {match.starting_hp:.0f}**", inline=True)
        if result.breakdown:
            dimensions = ", ".join(
                f"{key}: {value:.2f}" for key, value in result.breakdown.dimensions.items()
            )
            embed.set_footer(text=dimensions[:2048])
        sent = await channel.send(embed=embed, view=ReasoningView(result.evaluation.reasoning))
        state.notifications[result.attacker_id] = sent

        for eliminated_id in result.eliminated:
            eliminated = match.players[eliminated_id]
            await channel.send(embed=discord.Embed(
                title=f"{eliminated.username} was eliminated!",
                color=discord.Color.dark_red(),
            ))

    async def _finish(self, channel: discord.abc.Messageable, state: ChannelState) -> None:
        match = state.match
        if not match:
            return
        winner = next((p for p in match.players.values() if p.alive), None)
        placements = "\n".join(
            f"{index}. {match.players[user_id].username}"
            for index, user_id in enumerate(match.placements, 1)
        )
        await channel.send(embed=discord.Embed(
            title=f"{winner.username} wins!" if winner else "Game over",
            description=placements or "No placement data.",
            color=discord.Color.gold(),
        ))
        await self.store.finish_match(match)

    async def set_targeting(self, channel_id: int, user_id: int, mode: TargetMode) -> None:
        state = self.state(channel_id)
        if not state.match or user_id not in state.match.players:
            raise ValueError("You are not in an active game.")
        state.match.set_targeting(user_id, mode)
