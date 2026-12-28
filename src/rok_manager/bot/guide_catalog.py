"""Rodzaje poradników i tagi forów w wersjach PL i EN."""

from __future__ import annotations

import asyncio

import discord
from discord.ext import commands

from rok_manager.database.guides import GuideKind, GuideRepository
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import language_key
from rok_manager.services.translator import TranslationError

FORUMS = {"game_guides": "Poradniki o grze", "commander_guides": "Dowódcy"}
LANGUAGES = ("pl", "en")
LANGUAGE_TAGS = ("PL", "EN")
TAG_LENGTH = 20
FORUM_TAGS = 20  # limity Discorda: tagi na forum i tagi pod jednym wpisem
POST_TAGS = 5
KIND_LENGTH = 40

TagPair = tuple[str, str]  # nazwa PL i EN, pusta oznacza brakujące tłumaczenie


def same(first: str, second: str) -> bool:
    return first.strip().casefold() == second.strip().casefold()


def match(name: str, names: list[str]) -> str:
    """Zwraca istniejącą nazwę bez względu na wielkość liter albo pusty tekst."""
    return next((item for item in names if same(item, name)), "")


class GuideCatalog:
    _lock = asyncio.Lock()  # zmiana tagów wysyła całą listę, więc nie może iść równolegle

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = SettingsRepository(bot.db)
        self.repository = GuideRepository(bot.db)

    async def forget_guide(self, thread_id: int) -> None:
        """Rozłącza parę PL i EN. Zero zostaje, żeby start bota nie odtworzył pary."""
        pairs = await self.settings.load("guide:")
        broken = [pl for pl, en in pairs.items() if thread_id in (int(pl), en)]
        await self.settings.save({f"guide:{polish}": 0 for polish in broken})

    async def forums(self, guild: discord.Guild, key: str) -> dict[str, discord.ForumChannel]:
        ids = await self.settings.load("channel:")
        found = {lang: guild.get_channel(ids.get(language_key(key, lang), 0)) for lang in LANGUAGES}
        return {lang: forum for lang, forum in found.items() if forum}

    async def tag_names(self, guild: discord.Guild, key: str, language: str) -> list[str]:
        forum = (await self.forums(guild, key)).get(language)
        tags = forum.available_tags if forum else []
        return [tag.name for tag in tags if tag.name not in LANGUAGE_TAGS]

    async def find_kind(self, name: str) -> GuideKind | None:
        kinds = await self.repository.kinds()
        return next((k for k in kinds if same(k.name_pl, name) or same(k.name_en, name)), None)

    async def translated(self, name: str, target: str, limit: int) -> str:
        """Bez klucza DeepL obie wersje mają tę samą nazwę."""
        try:
            title, _ = await self.bot.translator.translate(name, "", target)
        except TranslationError:
            return name
        return title.strip()[:limit].strip() or name

    async def resolve_tags(
        self, guild: discord.Guild, key: str, language: str, names: list[str]
    ) -> tuple[TagPair, ...]:
        """Dopasowuje wpisane nazwy do tagów na obu forach."""
        other = "en" if language == "pl" else "pl"
        own_names = await self.tag_names(guild, key, language)
        other_names = await self.tag_names(guild, key, other)
        index = LANGUAGES.index(language)
        known = {pair[index]: pair[1 - index] for pair in await self.repository.tag_pairs(key)}
        pairs = []
        for name in names:
            own = match(name, own_names) or match(name, list(known)) or name.strip()
            partner = known.get(own) or match(own, other_names)
            pair = (own, partner) if language == "pl" else (partner, own)
            if pair not in pairs:
                pairs.append(pair)
        return tuple(pairs)

    async def complete_tags(self, tags: tuple[TagPair, ...], both: bool) -> tuple[TagPair, ...]:
        """Dopisuje brakujące nazwy w drugim języku."""
        done = []
        for polish, english in tags:
            if not english:
                english = await self.translated(polish, "en", TAG_LENGTH) if both else polish
            elif not polish:
                polish = await self.translated(english, "pl", TAG_LENGTH) if both else english
            done.append((polish, english))
        return tuple(done)

    async def new_tags(
        self, guild: discord.Guild, key: str, language: str, names: list[str]
    ) -> list[str]:
        existing = await self.tag_names(guild, key, language)
        return [name for name in names if not match(name, existing)]

    async def free_slots(self, guild: discord.Guild, key: str, language: str) -> int:
        forum = (await self.forums(guild, key)).get(language)
        return FORUM_TAGS - len(forum.available_tags) if forum else 0

    async def ensure_tags(
        self, forum: discord.ForumChannel, names: list[str], emoji: str | None = None
    ) -> tuple[list[discord.ForumTag], list[str]]:
        """Tworzy brakujące tagi. Zwraca tagi oraz nazwy, na które zabrakło miejsca."""
        async with self._lock:
            tags = list(forum.available_tags)
            missing = [n for n in names if not any(same(tag.name, n) for tag in tags)]
            room = max(0, FORUM_TAGS - len(tags))
            created, skipped = missing[:room], missing[room:]
            if created:
                added = [discord.ForumTag(name=name, emoji=emoji) for name in created]
                changed = await forum.edit(
                    available_tags=[*tags, *added], reason="Nowe tagi poradników"
                )
                tags = list(changed.available_tags)
        found = [tag for name in names for tag in tags if same(tag.name, name)]
        return found, skipped

    async def change_tag(
        self,
        forum: discord.ForumChannel,
        name: str,
        new_name: str | None,
        emoji: str | None = None,
    ) -> bool:
        """Zmienia nazwę lub usuwa tag, gdy new_name jest puste."""
        async with self._lock:
            if not any(same(tag.name, name) for tag in forum.available_tags):
                return False
            tags = []
            for tag in forum.available_tags:
                if not same(tag.name, name):
                    tags.append(tag)
                elif new_name:
                    changed = discord.ForumTag(
                        name=new_name, emoji=emoji or tag.emoji, moderated=tag.moderated
                    )
                    changed.id = tag.id  # to samo ID, więc wpisy zachowają tag
                    tags.append(changed)
            await forum.edit(available_tags=tags, reason="Zmiana tagów poradników")
        return True
