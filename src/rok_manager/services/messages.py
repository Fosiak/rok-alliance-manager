"""Planowanie wiadomości i embedów. Wzmianki nigdy nikogo nie powiadamiają."""

from __future__ import annotations

from typing import Any

import discord

from rok_manager.services.channels import Change, ChangeError
from rok_manager.services.theme import COLOURS, Style, themed_embed

CONTENT_LIMIT = 2000
TITLE_LIMIT = 256
DESCRIPTION_LIMIT = 4096
NO_MENTIONS = discord.AllowedMentions.none()


def _check(text: str, limit: int, label: str) -> str:
    if not text.strip() or len(text) > limit:
        raise ChangeError(f"{label}: wymagane od 1 do {limit} znaków, jest {len(text)}.")
    return text


def _parse_style(value: str) -> Style:
    try:
        return Style(value)
    except ValueError:
        raise ChangeError(f"Styl musi być jednym z: {', '.join(Style)}.") from None


def _find_text_channel(channels: list, channel_id: str) -> discord.TextChannel:
    channel = next((c for c in channels if str(c.id) == channel_id), None)
    if channel is None:
        raise ChangeError(f"Na serwerze nie ma kanału o ID {channel_id}.")
    if not isinstance(channel, discord.TextChannel):
        raise ChangeError("Wiadomości można wysyłać tylko na kanały tekstowe.")
    return channel


def plan_message(channels: list, channel_id: str, content: str) -> Change:
    channel = _find_text_channel(channels, channel_id)
    _check(content, CONTENT_LIMIT, "Treść")
    return Change(
        f"wiadomość na #{channel.name}:\n{content}",
        lambda: channel.send(content, allowed_mentions=NO_MENTIONS),
    )


def plan_embed(
    channels: list, channel_id: str, title: str, description: str, style: str = Style.GOLD
) -> Change:
    channel = _find_text_channel(channels, channel_id)
    _check(title, TITLE_LIMIT, "Tytuł")
    _check(description, DESCRIPTION_LIMIT, "Opis")
    parsed = _parse_style(style)
    embed = themed_embed(title, description, parsed)
    return Change(
        f"embed ({parsed}) na #{channel.name}:\n{title}\n\n{description}",
        lambda: channel.send(embed=embed, allowed_mentions=NO_MENTIONS),
    )


async def plan_message_edit(
    channels: list,
    bot_id: int,
    channel_id: str,
    message_id: str,
    content: str | None = None,
    title: str | None = None,
    description: str | None = None,
    style: str | None = None,
) -> Change:
    """Edytuje tylko wiadomości wysłane przez BZW Admin."""
    channel = _find_text_channel(channels, channel_id)
    if not (message_id.isascii() and message_id.isdigit()):
        raise ChangeError("ID wiadomości musi być liczbą.")
    try:
        message = await channel.fetch_message(int(message_id))
    except discord.NotFound:
        raise ChangeError(f"Na #{channel.name} nie ma wiadomości {message_id}.") from None
    if message.author.id != bot_id:
        raise ChangeError("Można edytować tylko wiadomości wysłane przez BZW Admin.")

    options: dict[str, Any] = {}
    parts = []
    if content is not None:
        options["content"] = _check(content, CONTENT_LIMIT, "Treść")
        parts.append(f"treść:\n{content}")
    if any(value is not None for value in (title, description, style)):
        if not message.embeds:
            raise ChangeError("Ta wiadomość nie ma embeda.")
        embed = message.embeds[0].copy()
        if title is not None:
            embed.title = _check(title, TITLE_LIMIT, "Tytuł")
            parts.append(f"tytuł: {title}")
        if description is not None:
            embed.description = _check(description, DESCRIPTION_LIMIT, "Opis")
            parts.append(f"opis:\n{description}")
        if style is not None:
            embed.colour = COLOURS[_parse_style(style)]
            parts.append(f"styl: {style}")
        options["embed"] = embed
    if not options:
        raise ChangeError("Podaj co najmniej jedną zmianę wiadomości.")

    return Change(
        f"edycja wiadomości {message.id} na #{channel.name}:\n" + "\n".join(parts),
        lambda: message.edit(allowed_mentions=NO_MENTIONS, **options),
    )
