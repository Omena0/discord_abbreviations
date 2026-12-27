"""discord.py client and slash-command registration."""
from __future__ import annotations
import logging
import discord
from discord import app_commands
from ..config import Settings
from ..engine.models import TargetMode
from .service import GameService

log = logging.getLogger(__name__)


class AbbreviationBot(discord.Client):
    def __init__(self, settings: Settings):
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
        if message.author.bot and self.settings.ignore_bots:
            if self.settings.include_bots_in_context:
                await self.service.on_message(message)
            return
        await self.service.on_message(message)

    async def close(self) -> None:
        for state in self.service.channels.values():
            for task in state.tasks.values():
                task.cancel()
        await super().close()


def register_commands(bot: AbbreviationBot) -> None:
    @bot.tree.command(name="game", description="Show current game information.")
    @app_commands.describe(view="What to display")
    @app_commands.choices(view=[
        app_commands.Choice(name="Stats", value="stats"),
        app_commands.Choice(name="Leaderboard", value="leaderboard"),
        app_commands.Choice(name="Players", value="players"),
    ])
    async def game(interaction: discord.Interaction, view: str = "stats"):
        state = bot.service.channels.get(interaction.channel_id)
        match = state.match if state else None
        if not match:
            await interaction.response.send_message("No active game in this channel.", ephemeral=True)
            return
        if view == "players":
            body = "\n".join(f"{p.username}: {p.hp:.1f} HP {'(eliminated)' if not p.alive else ''}"
                             for p in match.players.values())
        elif view == "leaderboard":
            body = "\n".join(f"{i}. {p.username} — {p.kills} KOs, {p.damage_dealt:.1f} damage"
                             for i, p in enumerate(sorted(match.players.values(),
                                 key=lambda x: (x.kills, x.damage_dealt), reverse=True), 1))
        else:
            body = f"Players: {len(match.players)}\nAlive: {sum(p.alive for p in match.players.values())}\nCombo: {match.combo_count}"
        await interaction.response.send_message(body, ephemeral=True)

    @bot.tree.command(name="leaderboard", description="Show global player leaderboards.")
    @app_commands.choices(metric=[
        app_commands.Choice(name="ELO", value="elo"),
        app_commands.Choice(name="Eliminations", value="eliminations"),
        app_commands.Choice(name="Damage", value="damage"),
        app_commands.Choice(name="Attacks", value="attacks"),
        app_commands.Choice(name="Victories", value="victories"),
        app_commands.Choice(name="Biggest turn", value="biggest_turn"),
    ])
    async def leaderboard(interaction: discord.Interaction, metric: str = "elo"):
        rows = await bot.service.store.leaderboard(metric)
        text = "\n".join(f"{i}. <@{r['user_id']}> — {r['value']}" for i, r in enumerate(rows, 1)) or "No records yet."
        await interaction.response.send_message(text, ephemeral=True)

    @bot.tree.command(name="target", description="Change your targeting strategy.")
    @app_commands.choices(mode=[app_commands.Choice(name=m.value.title(), value=m.value) for m in TargetMode])
    async def target(interaction: discord.Interaction, mode: str):
        try:
            await bot.service.set_targeting(interaction.channel_id, interaction.user.id, TargetMode(mode))
        except (ValueError, KeyError) as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        else:
            await interaction.response.send_message(f"Targeting strategy: **{mode}**", ephemeral=True)

    admin = app_commands.Group(name="admin", description="Game administration.")

    @admin.command(name="reset", description="Reset the current channel's game.")
    async def reset(interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild and interaction.user.id not in bot.settings.admin_user_ids:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return
        state = bot.service.channels.get(interaction.channel_id)
        if state:
            for task in state.tasks.values():
                task.cancel()
            state.match = None
            state.pending_attacks.clear()
            state.combo_notifications.clear()
        await interaction.response.send_message("Channel game reset.", ephemeral=True)

    @admin.command(name="status", description="Show bot and AI configuration status.")
    async def status(interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild and interaction.user.id not in bot.settings.admin_user_ids:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"AI endpoint: {bot.settings.ai_base_url}\nConfigured channels: {len(bot.settings.channel_ids)}",
            ephemeral=True)

    bot.tree.add_command(admin)
