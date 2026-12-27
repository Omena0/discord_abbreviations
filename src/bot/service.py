"""Per-channel game coordination, debounced evaluations, and Discord notifications."""
from __future__ import annotations
import asyncio
import json
import logging
from dataclasses import dataclass, field
import discord
from discord import app_commands
from ..config import Settings
from ..engine.acronym import parse_attack
from ..engine.game import Match
from ..engine.judge import AIJudge
from ..engine.models import TargetMode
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
    notification_ids: dict[int, int] = field(default_factory=dict)
    combo_notifications: dict[int, list[discord.Message]] = field(default_factory=dict)
    locks: dict[int, asyncio.Lock] = field(default_factory=dict)
    pending_attacks: dict[int, list[tuple[discord.Message, object]]] = field(default_factory=dict)


class GameService:
    def __init__(self, client: discord.Client, settings: Settings):
        self.client, self.settings = client, settings
        self.store = GameStore(settings.database_path)
        self.judge = AIJudge(settings.ai_base_url, settings.ai_api_key, settings.ai_model,
                             settings.ai_timeout_seconds, settings.ai_temperature, settings.ai_max_tokens)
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
            return
        state.history.append(message)
        state.history = state.history[-self.settings.max_context_messages:]
        parsed = parse_attack(message.content)
        if not parsed:
            return
        if not parsed.valid:
            await self._invalid(message, parsed.error or "Invalid acronym alignment.")
            return
        if state.match is None or state.match.finished:
            state.match = Match(message.channel.id, self.settings.starting_hp,
                                self.settings.combo_step, self.settings.overkill_carry_multiplier,
                                self.settings.next_turn_carry_multiplier)
        match = state.match
        match.join(message.author.id, message.author.display_name, self.settings.default_elo)
        if len([p for p in match.players.values() if p.alive]) < 2:
            state.pending_attacks.setdefault(message.author.id, []).append((message, parsed))
            return
        await self._queue_evaluation(message, parsed, state)

    async def _queue_evaluation(self, message: discord.Message, parsed: object, state: ChannelState) -> None:
        uid = message.author.id
        old = state.tasks.get(uid)
        if old and not old.done():
            old.cancel()
        state.revisions[uid] = state.revisions.get(uid, 0) + 1
        revision = state.revisions[uid]
        task = asyncio.create_task(self._evaluate_after_delay(message, parsed, state, revision))
        state.tasks[uid] = task

    async def _evaluate_after_delay(self, message: discord.Message, parsed: object,
                                   state: ChannelState, revision: int) -> None:
        await asyncio.sleep(self.settings.evaluation_debounce_seconds)
        uid = message.author.id
        try:
            context_messages = state.history[-self.settings.max_context_messages:]
            context = self._context_text(context_messages)
            previous = [{"author": m.author.display_name, "content": m.content}
                        for m in context_messages if m.author.id != uid]
            evaluation = await self.judge.evaluate(
                context=context, author=message.author.display_name,
                shorthand=parsed.shorthand, expansion=parsed.expansion, previous_messages=previous)
            if state.revisions.get(uid) != revision:
                return
            breakdown = score_attack(parsed.shorthand, parsed.expansion, evaluation,
                                     weights=self.settings.weights, base_damage=self.settings.base_damage)
            result = state.match.apply_attack(uid, breakdown, evaluation, self.settings.weights)
            await self._notify(message.channel, result, state)
            await self._persist_attack(message, parsed, result, state)
        except asyncio.CancelledError:
            return
        except Exception:
            log.exception("AI evaluation or attack resolution failed")
            if state.match:
                state.match.finished = True
            await message.channel.send("Game ended: AI evaluation failed. Check the bot logs and local inference server.")
        finally:
            if state.revisions.get(uid) == revision:
                state.tasks.pop(uid, None)

    def _context_text(self, messages: list[discord.Message]) -> str:
        formatted = self.formatter.format_messages(messages)
        # Approximate token budget without a tokenizer dependency; retain tail.
        words = formatted.split()
        return " ".join(words[-self.settings.history_tokens:])

    async def _invalid(self, message: discord.Message, reason: str) -> None:
        embed = discord.Embed(title="Invalid reverse acronym", description=reason,
                              color=discord.Color.red())
        await message.channel.send(embed=embed)

    async def _notify(self, channel: discord.abc.Messageable, result: object, state: ChannelState) -> None:
        attacker = state.match.players[result.attacker_id]
        target = state.match.players.get(result.target_id) if result.target_id else None
        embed = discord.Embed(title=f"{attacker.username} attacked!",
                              color=discord.Color.orange())
        embed.add_field(name="Damage", value=f"**{result.damage:.2f}**", inline=True)
        embed.add_field(name="Combo", value=f"**×{result.combo_multiplier:.2f}**", inline=True)
        embed.add_field(name="Critical", value=f"**×{result.critical_multiplier:.2f}**", inline=True)
        if result.healing:
            embed.add_field(name="Healing", value=f"**+{result.healing:.2f} HP**", inline=True)
        if target:
            embed.add_field(name="Target HP", value=f"**{target.hp:.2f} / {state.match.starting_hp:.0f}**", inline=True)
        if result.breakdown:
            dimensions = ", ".join(f"{k}: {v:.2f}" for k, v in result.breakdown.dimensions.items())
            embed.set_footer(text=dimensions[:2048])
        sent = await channel.send(embed=embed)
        state.notification_ids[result.attacker_id] = sent.id
        state.combo_notifications.setdefault(result.attacker_id, []).append(sent)

    async def _persist_attack(self, message: discord.Message, parsed: object,
                              result: object, state: ChannelState) -> None:
        async with __import__("aiosqlite").connect(self.settings.database_path) as db:
            await db.execute(
                "INSERT INTO attacks(match_id,channel_id,attacker_id,target_id,message_id,shorthand,expansion,damage,evaluation_json) VALUES(?,?,?,?,?,?,?,?,?)",
                (0, message.channel.id, message.author.id, result.target_id, message.id,
                 parsed.shorthand, parsed.expansion, result.damage,
                 json.dumps(result.evaluation.scores)))
            await db.commit()

    async def set_targeting(self, channel_id: int, user_id: int, mode: TargetMode) -> None:
        state = self.state(channel_id)
        if not state.match or user_id not in state.match.players:
            raise ValueError("You are not in an active game.")
        state.match.set_targeting(user_id, mode)
