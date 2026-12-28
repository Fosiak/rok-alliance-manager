"""Dziennik pracy bota na kanale bot-logs. Nie zapisuje treści błędów ani sekretów."""

from __future__ import annotations

import logging

import discord

from rok_manager.database.settings import SettingsRepository
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)


async def journal(
    bot: discord.Client, title: str, fields: dict[str, str], style: Style = Style.INFO
) -> None:
    """Awaria dziennika nigdy nie przerywa działania komendy."""
    try:
        ids = await SettingsRepository(bot.db).load("channel:")
        channel = bot.get_channel(ids.get("bot_logs", 0))
        if channel is None:
            return
        embed = themed_embed(title, style=style)
        embed.timestamp = discord.utils.utcnow()
        for name, value in fields.items():
            embed.add_field(name=name, value=value[:1024])
        await channel.send(embed=embed)
    except Exception as error:  # noqa: BLE001
        log.debug("Dziennik niedostępny: %s", type(error).__name__)
