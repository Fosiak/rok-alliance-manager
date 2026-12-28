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


def single_embeds(banner: str, style: Style, title: str, text: str) -> list[discord.Embed]:
    """Baner z załącznika i jedna wersja językowa."""
    image = discord.Embed(colour=COLOURS[style])
    image.set_image(url=f"attachment://{banner}.png")
    return [image, themed_embed(title, text, style)]


def bilingual_embeds(
    banner: str, style: Style, title_pl: str, text_pl: str, title_en: str, text_en: str
) -> list[discord.Embed]:
    """Baner z załącznika, wersja polska i angielska w jednej wiadomości."""
    image, polish = single_embeds(banner, style, f"🇵🇱 {title_pl}", text_pl)
    polish.remove_footer()
    return [image, polish, themed_embed(f"🇬🇧 {title_en}", text_en, style)]
