"""Planowanie zmian kategorii i kanałów. Zmiana powstaje jako opis, a wykonuje się osobno."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import discord

AUDIT_REASON = "BZW Admin (MCP)"
CHANNEL_TYPES = ("text", "voice", "forum")


class ChangeError(ValueError):
    """Zmiany nie da się wykonać. Komunikat trafia do administratora."""


@dataclass(frozen=True, slots=True)
class Change:
    summary: str
    apply: Callable[[], Awaitable[discord.abc.GuildChannel]]


def _clean_name(name: str, slug: bool = False) -> str:
    """Discord zapisuje nazwy kanałów tekstowych i forum małymi literami z myślnikami."""
    cleaned = "-".join(name.lower().split()) if slug else name.strip()
    if not 1 <= len(cleaned) <= 100:
        raise ChangeError("Nazwa musi mieć od 1 do 100 znaków.")
    return cleaned


def _find_category(channels: list, wanted: str) -> discord.CategoryChannel:
    categories = [c for c in channels if isinstance(
        c, discord.CategoryChannel)]
    found = [c for c in categories if wanted in (str(c.id), c.name)]
    found = found or [
        c for c in categories if c.name.casefold() == wanted.casefold()]
    if len(found) == 1:
        return found[0]
    if found:
        raise ChangeError(f"Kilka kategorii o nazwie {wanted}. Podaj ID.")
    names = ", ".join(c.name for c in categories) or "brak"
    raise ChangeError(f"Nie ma kategorii {wanted}. Istniejące: {names}.")


def _ensure_free(channels: list, name: str, category_id: int | None, kind: type) -> None:
    for channel in channels:
        same_place = getattr(channel, "category_id", None) == category_id
        if type(channel) is kind and same_place and channel.name.casefold() == name.casefold():
            raise ChangeError(
                f"{name} już istnieje w tym miejscu (ID {channel.id}).")


def plan_category(guild: discord.Guild, channels: list, name: str) -> Change:
    name = _clean_name(name)
    _ensure_free(channels, name, None, discord.CategoryChannel)
    return Change(
        f"nowa kategoria „{name}”",
        lambda: guild.create_category(name, reason=AUDIT_REASON),
    )


def plan_channel(
    guild: discord.Guild,
    channels: list,
    name: str,
    kind: str = "text",
    category: str | None = None,
    topic: str | None = None,
) -> Change:
    if kind not in CHANNEL_TYPES:
        raise ChangeError(
            f"Typ kanału musi być jednym z: {', '.join(CHANNEL_TYPES)}.")
    if kind == "voice" and topic:
        raise ChangeError("Kanał głosowy nie ma tematu.")
    if kind == "forum" and "COMMUNITY" not in guild.features:
        raise ChangeError(
            "Kanały forum wymagają włączenia funkcji Społeczność na serwerze.")

    name = _clean_name(name, slug=kind != "voice")
    parent = _find_category(channels, category) if category else None
    classes = {"text": discord.TextChannel, "voice": discord.VoiceChannel}
    classes["forum"] = discord.ForumChannel
    _ensure_free(channels, name, parent.id if parent else None, classes[kind])

    creators = {
        "text": guild.create_text_channel,
        "voice": guild.create_voice_channel,
        "forum": guild.create_forum,
    }
    options: dict[str, Any] = {"category": parent, "reason": AUDIT_REASON}
    if topic:
        options["topic"] = topic
    where = f"w kategorii „{parent.name}”" if parent else "bez kategorii"
    summary = f"nowy kanał {kind} „{name}” {where}" + \
        (f", temat: {topic}" if topic else "")
    return Change(summary, lambda: creators[kind](name, **options))


def plan_edit(
    channels: list,
    channel_id: str,
    name: str | None = None,
    topic: str | None = None,
    category: str | None = None,
) -> Change:
    channel = next((c for c in channels if str(c.id) == channel_id), None)
    if channel is None:
        raise ChangeError(f"Na serwerze nie ma kanału o ID {channel_id}.")

    options: dict[str, Any] = {}
    parts = []
    if name is not None:
        slug = isinstance(channel, discord.TextChannel | discord.ForumChannel)
        options["name"] = _clean_name(name, slug=slug)
        parts.append(f"nazwa: {channel.name} → {options['name']}")
    if topic is not None:
        if not isinstance(channel, discord.TextChannel | discord.ForumChannel):
            raise ChangeError(
                "Temat można ustawić tylko kanałowi tekstowemu lub forum.")
        options["topic"] = topic
        parts.append(
            f"temat: {channel.topic or '(pusty)'} → {topic or '(pusty)'}")
    if category is not None:
        if isinstance(channel, discord.CategoryChannel):
            raise ChangeError(
                "Kategorii nie można przenieść do innej kategorii.")
        options["category"] = _find_category(channels, category)
        parts.append(f"kategoria → {options['category'].name}")
    if not options:
        raise ChangeError(
            "Podaj co najmniej jedną zmianę: name, topic albo category.")

    return Change(
        f"edycja „{channel.name}”: {'; '.join(parts)}",
        lambda: channel.edit(reason=AUDIT_REASON, **options),
    )
