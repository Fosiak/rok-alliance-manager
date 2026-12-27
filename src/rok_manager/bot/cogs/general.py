"""Komendy diagnostyczne i monitorowanie pamięci."""

from __future__ import annotations

import logging
import math
import platform
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from rok_manager import __version__
from rok_manager.core.memory import format_rss

log = logging.getLogger(__name__)


def format_uptime(seconds: float) -> str:
    """Zamienia sekundy na zapis typu '1 d 2 h 3 min'."""
    minutes = int(seconds) // 60
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{days} d"] if days else []
    if days or hours:
        parts.append(f"{hours} h")
    parts.append(f"{minutes} min")
    return " ".join(parts)


def format_latency(latency: float) -> str:
    """Opóźnienie w ms. Przed pierwszym pomiarem discord.py zwraca nan lub inf."""
    return f"{latency * 1000:.0f} ms" if math.isfinite(latency) else "brak pomiaru"


class General(commands.Cog):
    """Komendy /ping i /status."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.started = time.monotonic()

    async def cog_load(self) -> None:
        self.log_memory.start()

    async def cog_unload(self) -> None:
        self.log_memory.cancel()

    @tasks.loop(minutes=30)
    async def log_memory(self) -> None:
        log.info("Pamięć procesu: %s", format_rss())

    @log_memory.before_loop
    async def before_log_memory(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="ping", description="Sprawdza, czy bot odpowiada")
    async def ping(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            f"Pong! Opóźnienie: {format_latency(self.bot.latency)}", ephemeral=True
        )

    @app_commands.command(name="status", description="Stan bota (dla administracji)")
    @app_commands.default_permissions(manage_guild=True)
    async def status(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(title="Stan bota", colour=discord.Colour.dark_gold())
        embed.add_field(name="Wersja", value=__version__)
        embed.add_field(name="Czas działania", value=format_uptime(time.monotonic() - self.started))
        embed.add_field(name="Opóźnienie", value=format_latency(self.bot.latency))
        embed.add_field(name="Pamięć", value=format_rss())
        embed.add_field(name="Python", value=platform.python_version())
        embed.add_field(name="discord.py", value=discord.__version__)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(General(bot))
