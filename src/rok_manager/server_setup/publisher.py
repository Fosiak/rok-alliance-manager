"""Publikuje embedy z content.py. Ponowne uruchomienie edytuje je zamiast dublować."""

from __future__ import annotations

import hashlib
from pathlib import Path

import discord

from rok_manager.server_setup.content import POSTS, Post
from rok_manager.server_setup.guides import CHECKED, GUIDES
from rok_manager.server_setup.layout import CATEGORIES
from rok_manager.server_setup.planner import IdStore, Plan, SetupError, Step
from rok_manager.services.theme import COLOURS, themed_embed

ALL_POSTS = POSTS + GUIDES
NO_MENTIONS = discord.AllowedMentions.none()


def build_embeds(post: Post, links: dict[str, str]) -> list[discord.Embed]:
    banner = discord.Embed(colour=COLOURS[post.style])
    banner.set_image(url=f"attachment://{post.banner}.png")
    polish = themed_embed(f"🇵🇱 {post.title_pl}", post.text_pl.format_map(links), post.style)
    polish.remove_footer()
    english = themed_embed(f"🇬🇧 {post.title_en}", post.text_en.format_map(links), post.style)
    if post.sources:
        english.add_field(
            name=f"📚 Źródła / Sources • {CHECKED}",
            value="\n".join(f"[{name}]({url})" for name, url in post.sources),
        )
    return [banner, polish, english]


def _fingerprint(embeds: list[discord.Embed], image: bytes) -> int:
    text = repr([embed.to_dict() for embed in embeds]).encode()
    return int.from_bytes(hashlib.sha256(text + image).digest()[:6])


def plan_posts(channels: list, store: IdStore, banners: Path) -> Plan:
    plan = Plan()
    by_id = {channel.id: channel for channel in channels}
    names = {ch.key: ch.name for category in CATEGORIES for ch in category.channels}
    found = {key: by_id.get(store.get(f"channel:{key}")) for key in names}
    links = {
        key: channel.mention if channel else f"**{names[key]}**" for key, channel in found.items()
    }

    for post in ALL_POSTS:
        channel = found[post.channel]
        if channel is None:
            plan.notes.append(f"{names[post.channel]}: brak kanału, uruchom najpierw server_setup.")
            continue
        path = banners / f"{post.banner}.png"
        if not path.is_file():
            raise SetupError(f"Brak pliku {path}.")
        embeds = build_embeds(post, links)
        fingerprint = _fingerprint(embeds, path.read_bytes())
        message_id = store.get(f"message:{post.id}")
        if message_id and store.get(f"hash:{post.id}") == fingerprint:
            continue
        sign = "~" if message_id else "+"
        plan.steps.append(
            Step(
                f"{sign} {channel.name}: {post.title_pl}",
                _publisher(post, channel, embeds, path, message_id, fingerprint, store),
            )
        )
    return plan


def _publisher(post, channel, embeds, path, message_id, fingerprint, store):
    async def apply() -> None:
        file = discord.File(path)
        if message_id:
            # W forum pierwsza wiadomość ma to samo ID co wątek.
            is_forum = isinstance(channel, discord.ForumChannel)
            place = await channel.guild.fetch_channel(message_id) if is_forum else channel
            message = place.get_partial_message(message_id)
            await message.edit(embeds=embeds, attachments=[file], allowed_mentions=NO_MENTIONS)
        elif isinstance(channel, discord.ForumChannel):
            created = await channel.create_thread(
                name=post.title_pl,
                embeds=embeds,
                file=file,
                applied_tags=[tag for tag in channel.available_tags if tag.name in post.tags],
                allowed_mentions=NO_MENTIONS,
            )
            store.set(f"message:{post.id}", created.thread.id)
        else:
            message = await channel.send(embeds=embeds, file=file, allowed_mentions=NO_MENTIONS)
            store.set(f"message:{post.id}", message.id)
        store.set(f"hash:{post.id}", fingerprint)

    return apply
