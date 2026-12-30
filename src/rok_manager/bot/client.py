"""Klasa bota: połączenie, ładowanie modułów i rejestracja komend."""

from __future__ import annotations

import logging
from pathlib import Path

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.command_tree import AllianceCommandTree
from rok_manager.bot.journal import journal
from rok_manager.core.config import BotSettings
from rok_manager.database.connection import open_database
from rok_manager.services.protection import Protection
from rok_manager.services.translator import Translator

log = logging.getLogger(__name__)

EXTENSIONS = (
    "rok_manager.bot.cogs.events",
    "rok_manager.bot.cogs.general",
    "rok_manager.bot.cogs.guides",
    "rok_manager.bot.cogs.help",
    "rok_manager.bot.cogs.maintenance",
    "rok_manager.bot.cogs.messages",
    "rok_manager.bot.cogs.moderation",
    "rok_manager.bot.cogs.onboarding",
    "rok_manager.bot.cogs.publishing",
    "rok_manager.bot.cogs.roles",
    "rok_manager.bot.cogs.server_admin",
    "rok_manager.bot.cogs.verification",
)
PUBLIC_COMMANDS = {"ping", "status", "pomoc", "Zgłoś / Report"}
DATABASE_PATH = Path(__file__).resolve().parents[3] / "data" / "alliance.db"

INVITE_PERMISSIONS = discord.Permissions(
    view_channel=True,
    send_messages=True,
    embed_links=True,
    attach_files=True,
    read_message_history=True,
    manage_roles=True,
    manage_channels=True,
    manage_messages=True,
    manage_threads=True,
    manage_nicknames=True,
    moderate_members=True,
    kick_members=True,
    ban_members=True,
)


class StartupError(RuntimeError):
    """Błąd startu z komunikatem zrozumiałym dla administratora."""


class AllianceBot(commands.Bot):
    """Bot jednego serwera, z minimalnymi intentami i bez pamięci podręcznej wiadomości."""

    db: aiosqlite.Connection

    def __init__(
        self, settings: BotSettings, database_path: Path | str = DATABASE_PATH
    ) -> None:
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
        self.protection = Protection(settings.dev_user_id, settings.dev_role_id)
        self.translator = Translator(settings.deepl_key)
        self.database_path = database_path

    async def setup_hook(self) -> None:
        self.db = await open_database(self.database_path)
        for extension in EXTENSIONS:
            await self.load_extension(extension)
        await self.sync_guild_commands()

    async def close(self) -> None:
        await super().close()
        if hasattr(self, "db"):
            await self.db.close()

    async def sync_guild_commands(self) -> None:
        """Rejestruje komendy tylko na skonfigurowanym serwerze (widoczne od razu)."""
        guild = discord.Object(id=self.settings.guild_id)
        self.tree.copy_global_to(guild=guild)
        try:
            synced = await self.tree.sync(guild=guild)
        except (discord.Forbidden, discord.NotFound) as error:
            raise StartupError(await self.describe_sync_failure(error)) from error
        log.info("Zarejestrowane komendy: %s", ", ".join(f"/{c.name}" for c in synced))

    async def describe_sync_failure(self, error: discord.HTTPException) -> str:
        """Opisuje, na jakich serwerach jest bot i jak go zaprosić na właściwy."""
        guild_id = self.settings.guild_id
        lines = [
            f"Nie można zarejestrować komend (błąd Discorda {error.status}, kod {error.code}).",
            f"Zalogowany bot: {self.user}. DISCORD_GUILD_ID w .env: {guild_id}.",
        ]
        try:
            guilds = [guild async for guild in self.fetch_guilds(limit=10)]
        except discord.HTTPException:
            lines.append("Nie udało się pobrać listy serwerów bota.")
        else:
            if not guilds:
                lines.append("Bot nie jest na żadnym serwerze.")
            else:
                lines.append("Serwery, na których jest bot:")
                lines.extend(f"  - {guild.name}: {guild.id}" for guild in guilds)
        if self.application_id:
            invite = discord.utils.oauth_url(
                self.application_id,
                permissions=INVITE_PERMISSIONS,
                scopes=("bot", "applications.commands"),
            )
            lines.append(f"Link zaproszenia tego bota: {invite}")
        return "\n".join(lines)

    async def on_ready(self) -> None:
        log.info("Zalogowano jako %s (ID %s)", self.user, self.user.id if self.user else "?")
        if self.get_guild(self.settings.guild_id) is None:
            log.warning("Bota nie ma na serwerze o ID z DISCORD_GUILD_ID.")

    async def on_app_command_completion(
        self, interaction: discord.Interaction, command: app_commands.Command
    ) -> None:
        log.info("/%s wykonane przez użytkownika %s", command.qualified_name, interaction.user.id)
        if command.qualified_name not in PUBLIC_COMMANDS:
            await journal(
                self,
                "⌨️ Komenda",
                {"Nazwa": f"/{command.qualified_name}", "Kto": interaction.user.mention},
            )
