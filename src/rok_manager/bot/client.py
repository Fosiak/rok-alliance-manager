"""Klasa bota: połączenie, ładowanie modułów i rejestracja komend."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.command_tree import AllianceCommandTree
from rok_manager.core.config import BotSettings

log = logging.getLogger(__name__)

EXTENSIONS = ("rok_manager.bot.cogs.general",)


class StartupError(RuntimeError):
    """Błąd startu z komunikatem zrozumiałym dla administratora."""


class AllianceBot(commands.Bot):
    """Bot jednego serwera, z minimalnymi intentami i bez pamięci podręcznej wiadomości."""

    def __init__(self, settings: BotSettings) -> None:
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(
            command_prefix=commands.when_mentioned,  # tylko slash commands
            help_command=None,
            tree_cls=AllianceCommandTree,
            intents=intents,
            allowed_mentions=discord.AllowedMentions.none(),
            member_cache_flags=discord.MemberCacheFlags.none(),
            chunk_guilds_at_startup=False,
            max_messages=None,
        )
        self.settings = settings

    async def setup_hook(self) -> None:
        for extension in EXTENSIONS:
            await self.load_extension(extension)
        await self.sync_guild_commands()

    async def sync_guild_commands(self) -> None:
        """Rejestruje komendy tylko na skonfigurowanym serwerze (widoczne od razu)."""
        guild = discord.Object(id=self.settings.guild_id)
        self.tree.copy_global_to(guild=guild)
        try:
            synced = await self.tree.sync(guild=guild)
        except (discord.Forbidden, discord.NotFound) as error:
            raise StartupError(
                "Nie można zarejestrować komend. Sprawdź DISCORD_GUILD_ID oraz to, czy bot "
                "został zaproszony na ten serwer ze scope bot i applications.commands."
            ) from error
        log.info("Zarejestrowane komendy: %s", ", ".join(f"/{c.name}" for c in synced))

    async def on_ready(self) -> None:
        log.info("Zalogowano jako %s (ID %s)", self.user, self.user.id if self.user else "?")
        if self.get_guild(self.settings.guild_id) is None:
            log.warning("Bota nie ma na serwerze o ID z DISCORD_GUILD_ID.")

    async def on_app_command_completion(
        self, interaction: discord.Interaction, command: app_commands.Command
    ) -> None:
        log.info("/%s wykonane przez użytkownika %s", command.qualified_name, interaction.user.id)
