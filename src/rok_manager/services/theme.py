"""Wspólny wygląd embedów w stylu Rise of Kingdoms. Używa go MCP, a może też bot."""

from __future__ import annotations

from enum import StrEnum

import discord

FOOTER = "Faryzeusze [BZW] • Królestwo 4254"


class Style(StrEnum):
    GOLD = "gold"
    INFO = "info"
    WAR = "war"


COLOURS = {
    Style.GOLD: discord.Colour(0xD4A017),
    Style.INFO: discord.Colour(0x1F3A5F),
    Style.WAR: discord.Colour(0x9B1C1C),
}


def themed_embed(
    title: str, description: str | None = None, style: Style = Style.GOLD
) -> discord.Embed:
    """Embed w kolorze stylu i ze stopką sojuszu."""
    embed = discord.Embed(title=title, description=description, colour=COLOURS[style])
    embed.set_footer(text=FOOTER)
    return embed
