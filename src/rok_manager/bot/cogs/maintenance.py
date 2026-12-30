"""Codzienna kopia bazy na bot-logs i przypomnienie o odnowieniu hostingu."""

from __future__ import annotations

import io
import logging
import tempfile
import time
from pathlib import Path

import aiosqlite
import discord
from discord.ext import commands, tasks

from rok_manager.database.settings import SettingsRepository
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)
DAY = 24 * 60 * 60
PREFIX = "maintenance:"


class Maintenance(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = SettingsRepository(bot.db)

    async def cog_unload(self) -> None:
        self.check.cancel()

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if not self.check.is_running():
            self.check.start()

    @tasks.loop(hours=1)
    async def check(self) -> None:
        """Nieudana próba powtórzy się za godzinę."""
        for job in (self.backup, self.remind):
            try:
                await job(int(time.time()))
            except Exception:
                log.exception("Błąd zadania %s", job.__name__)

    async def _channel(self) -> discord.TextChannel | None:
        """Kopia zawiera nicki i ID graczy, więc trafia tylko na kanał ukryty przed @everyone."""
        ids = await self.settings.load("channel:")
        channel = self.bot.get_channel(ids.get("bot_logs", 0))
        if channel is None:
            log.warning("Brak kanału bot-logs. Kopia i przypomnienia nie działają.")
            return None
        if channel.permissions_for(channel.guild.default_role).view_channel:
            log.error("Kanał bot-logs jest publiczny. Kopia bazy nie została wysłana.")
            return None
        return channel

    async def backup(self, now: int) -> None:
        done = await self.settings.load(PREFIX)
        if now - done.get("backup", 0) < DAY:
            return
        channel = await self._channel()
        if channel is None:
            return
        stamp = discord.utils.utcnow().strftime("%Y%m%d-%H%M")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "alliance.db"
            async with aiosqlite.connect(path) as copy:
                await self.bot.db.backup(copy)
            content = io.BytesIO(path.read_bytes())
        await channel.send(
            embed=themed_embed(
                "💾 Kopia bazy",
                "Zawiera nicki i ID graczy, więc nie przekazuj jej dalej.",
                Style.INFO,
            ),
            file=discord.File(content, f"alliance-{stamp}.db"),
        )
        await self.settings.save({f"{PREFIX}backup": now})

    async def remind(self, now: int) -> None:
        """Działa tylko z RENEWAL_REMINDER_DAYS, czyli na hostingu."""
        days = self.bot.settings.renewal_days
        if not days:
            return
        last = (await self.settings.load(PREFIX)).get("renewal")
        if last is not None and now - last < days * DAY:
            return
        # Pierwsze uruchomienie tylko zaczyna odliczanie.
        if last is not None:
            channel = await self._channel()
            if channel is None:
                return
            owner = self.bot.settings.dev_user_id
            await channel.send(
                content=f"<@{owner}>" if owner else None,
                embed=themed_embed(
                    "⏳ Odnów hosting",
                    "Na bot-hosting.net otwórz **Billing** → **Renew free plan** → "
                    "**Renew for 4 days**. Bez tego bot się zatrzyma.",
                    Style.WAR,
                ),
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[discord.Object(owner)] if owner else False
                ),
            )
        await self.settings.save({f"{PREFIX}renewal": now})


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Maintenance(bot))
