"""discord.py client and slash-command registration."""
from __future__ import annotations
import asyncio
import logging
import discord
from discord import Interaction, app_commands
from ..config import Settings
from ..engine.models import TargetMode
from .service import ChannelState, GameService

log = logging.getLogger(__name__)


class AbbreviationBot(discord.Client):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(intents=intents)
        self.settings = settings
        self.tree = app_commands.CommandTree(self)
        self.service = GameService(self, settings)

    async def setup_hook(self) -> None:
        await self.service.initialize()
        await self.tree.sync()

    async def on_ready(self) -> None:
        log.info("Logged in as %s", self.user)

    async def on_message(self, message: discord.Message) -> None:
        await self.service.on_message(message)

    async def close(self) -> None:
        for state in self.service.channels.values():
            for task in state.tasks.values():
                task.cancel()
        await super().close()


def _is_admin(interaction: Interaction, settings: Settings) -> bool:
    permissions = getattr(interaction.user, "guild_permissions", None)
    return interaction.user.id in settings.admin_user_ids or bool(
        permissions and (permissions.manage_guild or permissions.administrator)
    )


def _channel_state(bot: AbbreviationBot, interaction: Interaction) -> ChannelState | None:
    channel_id = interaction.channel_id
    return bot.service.channels.get(channel_id) if channel_id is not None else None


def register_commands(bot: AbbreviationBot) -> None:
    game = app_commands.Group(name="game", description="Current channel game.")

    @game.command(name="stats", description="Show current match statistics.")
    async def game_stats(interaction: Interaction) -> None:
        state = _channel_state(bot, interaction)
        match = state.match if state else None
        if not match:
            await interaction.response.send_message("No active game in this channel.", ephemeral=True)
            return
        alive = sum(player.alive for player in match.players.values())
        embed = discord.Embed(title="Game statistics", color=discord.Color.blurple())
        embed.add_field(name="Players", value=str(len(match.players)))
        embed.add_field(name="Alive", value=str(alive))
        embed.add_field(name="Combo", value=str(match.combo_count))
        embed.add_field(name="Combo owner",
                        value=match.players[match.combo_owner].username
                        if match.combo_owner in match.players else "None")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @game.command(name="players", description="Show all players and their HP.")
    async def game_players(interaction: Interaction) -> None:
        state = _channel_state(bot, interaction)
        match = state.match if state else None
        if not match:
            await interaction.response.send_message("No active game in this channel.", ephemeral=True)
            return
        lines = [
            f"{'🟢' if p.alive else '☠️'} **{discord.utils.escape_markdown(p.username)}** — "
            f"{p.hp:.1f}/{match.starting_hp:.0f} HP · {p.kills} KOs · {p.damage_dealt:.1f} damage"
            for p in sorted(match.players.values(), key=lambda p: (p.alive, p.hp), reverse=True)
        ]
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @game.command(name="leaderboard", description="Show the current match leaderboard.")
    async def game_leaderboard(interaction: Interaction) -> None:
        state = _channel_state(bot, interaction)
        match = state.match if state else None
        if not match:
            await interaction.response.send_message("No active game in this channel.", ephemeral=True)
            return
        ranked = sorted(match.players.values(),
                        key=lambda p: (p.kills, p.damage_dealt, p.alive),
                        reverse=True)
        lines = [f"{i}. **{discord.utils.escape_markdown(p.username)}** — "
                 f"{p.kills} KOs · {p.damage_dealt:.1f} damage · {p.hp:.1f} HP"
                 for i, p in enumerate(ranked, 1)]
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @game.command(name="placements", description="Show elimination order for this match.")
    async def game_placements(interaction: Interaction) -> None:
        state = _channel_state(bot, interaction)
        match = state.match if state else None
        if not match:
            await interaction.response.send_message("No active game in this channel.", ephemeral=True)
            return
        lines = [f"{i}. {match.players[uid].username}"
                 for i, uid in enumerate(match.placements, 1)]
        await interaction.response.send_message("\n".join(lines) or "No eliminations yet.",
                                                ephemeral=True)

    bot.tree.add_command(game)

    @bot.tree.command(name="leaderboard", description="Show global player leaderboards.")
    @app_commands.choices(metric=[
        app_commands.Choice(name="ELO", value="elo"),
        app_commands.Choice(name="Eliminations", value="eliminations"),
        app_commands.Choice(name="Damage dealt", value="damage"),
        app_commands.Choice(name="Total attacks", value="attacks"),
        app_commands.Choice(name="Victories", value="victories"),
        app_commands.Choice(name="Biggest combo turn", value="biggest_turn"),
    ])
    async def leaderboard(interaction: Interaction, metric: str = "elo") -> None:
        rows = await bot.service.store.leaderboard(metric)
        lines = [f"{i}. <@{row['user_id']}> — {row['value']:.2f}"
                 for i, row in enumerate(rows, 1)]
        await interaction.response.send_message("\n".join(lines) or "No records yet.",
                                                ephemeral=True)

    @bot.tree.command(name="target", description="Change your targeting strategy.")
    @app_commands.choices(mode=[
        app_commands.Choice(name="Random", value="RANDOM"),
        app_commands.Choice(name="Even (least damage received)", value="EVEN"),
        app_commands.Choice(name="Elims (lowest HP)", value="ELIMS"),
        app_commands.Choice(name="Payback (last attacker)", value="PAYBACK"),
    ])
    async def target(interaction: Interaction, mode: str) -> None:
        try:
            channel_id = interaction.channel_id
            if channel_id is None:
                raise ValueError("This command can only be used in a server channel.")
            await bot.service.set_targeting(channel_id, interaction.user.id, TargetMode(mode))
        except (ValueError, KeyError) as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        else:
            await interaction.response.send_message(
                f"Targeting strategy changed to **{mode}**.", ephemeral=True)

    admin = app_commands.Group(name="admin", description="Game administration.")

    @admin.command(name="reset", description="Reset the current channel's game.")
    async def admin_reset(interaction: Interaction) -> None:
        if not _is_admin(interaction, bot.settings):
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return
        state = _channel_state(bot, interaction)
        if state:
            async with state.event_lock:
                tasks = [task for task in state.tasks.values() if not task.done()]
                for task in tasks:
                    task.cancel()
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                async with state.apply_lock:
                    if state.match and not state.match.finished:
                        await bot.service.store.abort_match(state.match)
                    state.tasks.clear()
                    state.pending_attacks.clear()
                    state.match = None
                    state.notifications.clear()
                    state.current_attacker_id = None
                    state.finish_notified = False
        await interaction.response.send_message("Channel game reset.", ephemeral=True)

    @admin.command(name="status", description="Show bot and local AI configuration.")
    async def admin_status(interaction: Interaction) -> None:
        if not _is_admin(interaction, bot.settings):
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"AI endpoint: {bot.settings.ai_base_url}\n"
            f"Configured channels: {len(bot.settings.channel_ids)}\n"
            f"Database: {bot.settings.database_path}",
            ephemeral=True)

    bot.tree.add_command(admin)
