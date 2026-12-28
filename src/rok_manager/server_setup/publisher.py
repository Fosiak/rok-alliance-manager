"""Publikuje embedy z content.py. Ponowne uruchomienie edytuje je zamiast dublować."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from pathlib import Path

import discord

from rok_manager.server_setup.content import POSTS, Post
from rok_manager.server_setup.guides import CHECKED, GUIDES
from rok_manager.server_setup.layout import CATEGORIES, LOCALIZED, language_key
from rok_manager.server_setup.planner import IdStore, Plan, SetupError, Step
from rok_manager.services.theme import bilingual_embeds, single_embeds

ALL_POSTS = POSTS + GUIDES
NO_MENTIONS = discord.AllowedMentions.none()


@dataclass(frozen=True, slots=True)
class Target:
    """Jedna wiadomość na jednym kanale."""

    id: str
    channel: str
    title: str
    embeds: list[discord.Embed]
    tags: tuple[str, ...]


def build_targets(post: Post, links: dict[str, str]) -> list[Target]:
    """Kanał z wersjami językowymi dostaje dwie wiadomości, pozostałe jedną dwujęzyczną."""
    english = links | {key: links[language_key(key, "en")] for key in LOCALIZED}
    text_pl, text_en = post.text_pl.format_map(links), post.text_en.format_map(english)
    if post.channel not in LOCALIZED:
        embeds = bilingual_embeds(
            post.banner, post.style, post.title_pl, text_pl, post.title_en, text_en
        )
        return [Target(post.id, post.channel, post.title_pl, embeds, post.tags)]

    targets = []
    versions = (("pl", post.title_pl, text_pl, "Źródła"), ("en", post.title_en, text_en, "Sources"))
    for language, title, text, label in versions:
        embeds = single_embeds(post.banner, post.style, title, text)
        if post.sources:
            embeds[-1].add_field(
                name=f"📚 {label} • {CHECKED}",
                value="\n".join(f"[{name}]({url})" for name, url in post.sources),
            )
        other = "EN" if language == "pl" else "PL"
        targets.append(
            Target(
                post.id if language == "pl" else f"{post.id}_en",
                language_key(post.channel, language),
                title,
                embeds,
                tuple(tag for tag in post.tags if tag != other),
            )
        )
    return targets


def _fingerprint(embeds: list[discord.Embed], image: bytes) -> int:
    text = repr([embed.to_dict() for embed in embeds]).encode()
    return int.from_bytes(hashlib.sha256(text + image).digest()[:6])


async def find_missing(channels: list, store: IdStore) -> set[int]:
    """ID wpisów, które ktoś usunął, na przykład przez /mod wyczysc."""
    by_id = {channel.id: channel for channel in channels}

    async def check(key: str, message_id: int) -> int | None:
        channel = by_id.get(store.get(f"channel:{key}"))
        if channel is None:
            return None
        try:
            if isinstance(channel, discord.ForumChannel):
                channel = await channel.guild.fetch_channel(message_id)
            await channel.fetch_message(message_id)
        except discord.NotFound:
            return message_id
        return None

    checks = []
    for post in ALL_POSTS:
        for language in ("pl", "en") if post.channel in LOCALIZED else ("pl",):
            post_id = f"{post.id}_en" if language == "en" else post.id
            if message_id := store.get(f"message:{post_id}"):
                checks.append(check(language_key(post.channel, language), message_id))
    return {number for number in await asyncio.gather(*checks) if number}


def plan_posts(
    channels: list, store: IdStore, banners: Path, missing: frozenset | set = frozenset()
) -> Plan:
    plan = Plan()
    by_id = {channel.id: channel for channel in channels}
    names = {ch.key: ch.name for category in CATEGORIES for ch in category.channels}
    found = {key: by_id.get(store.get(f"channel:{key}")) for key in names}
    links = {
        key: channel.mention if channel else f"**{names[key]}**" for key, channel in found.items()
    }

    for post in ALL_POSTS:
        path = banners / f"{post.banner}.png"
        if not path.is_file():
            raise SetupError(f"Brak pliku {path}.")
        for target in build_targets(post, links):
            channel = found[target.channel]
            if channel is None:
                plan.notes.append(
                    f"{names[target.channel]}: brak kanału, uruchom najpierw server_setup."
                )
                continue
            fingerprint = _fingerprint(target.embeds, path.read_bytes())
            message_id = store.get(f"message:{target.id}")
            if message_id in missing:
                message_id = None
            if message_id and store.get(f"hash:{target.id}") == fingerprint:
                continue
            sign = "~" if message_id else "+"
            plan.steps.append(
                Step(
                    f"{sign} {channel.name}: {target.title}",
                    _publisher(target, channel, path, message_id, fingerprint, store),
                )
            )
    return plan


def _publisher(target: Target, channel, path: Path, message_id, fingerprint, store):
    async def apply() -> None:
        file = discord.File(path)
        options = {"embeds": target.embeds, "allowed_mentions": NO_MENTIONS}
        is_forum = isinstance(channel, discord.ForumChannel)
        available = channel.available_tags if is_forum else []
        tags = [tag for tag in available if tag.name in target.tags]
        if message_id:
            # W forum pierwsza wiadomość ma to samo ID co wątek.
            place = await channel.guild.fetch_channel(message_id) if is_forum else channel
            message = place.get_partial_message(message_id)
            await message.edit(attachments=[file], **options)
            # Gdy ktoś zmienił nazwy tagów, zostawiamy te, które wpis już ma.
            if is_forum and len(tags) == len(target.tags):
                await place.edit(applied_tags=tags)
        elif is_forum:
            created = await channel.create_thread(
                name=target.title, file=file, applied_tags=tags, **options
            )
            store.set(f"message:{target.id}", created.thread.id)
        else:
            message = await channel.send(file=file, **options)
            store.set(f"message:{target.id}", message.id)
        store.set(f"hash:{target.id}", fingerprint)

    return apply
