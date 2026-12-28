"""Komendy /poradniki: własne rodzaje z szablonem i tagi obu forów."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.cogs.messages import TextModal
from rok_manager.bot.cogs.publishing import BUILTIN_KINDS, FORUM_KINDS, KINDS, MAX_FRESH
from rok_manager.bot.confirm import FAILED, ConfirmView
from rok_manager.bot.guide_catalog import (
    FORUM_TAGS,
    FORUMS,
    KIND_LENGTH,
    TAG_LENGTH,
    GuideCatalog,
    match,
    same,
)
from rok_manager.bot.journal import journal
from rok_manager.bot.role_safety import is_officer
from rok_manager.database.guides import GuideKind
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)
FORUM_CHOICES = [app_commands.Choice(name=name, value=key) for key, name in FORUMS.items()]
KindName = app_commands.Range[str, 2, KIND_LENGTH]
TagName = app_commands.Range[str, 1, TAG_LENGTH]
Emoji = app_commands.Range[str, 1, 64]


class Guides(commands.Cog):
    group = app_commands.Group(name="poradniki", description="Rodzaje i tagi poradników (R4, R5)")

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.catalog = GuideCatalog(bot)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ids = await self.catalog.settings.load("role:")
        return is_officer(interaction.user, ids, self.bot.protection)

    async def _tell(self, interaction: discord.Interaction, text: str) -> None:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)

    async def _log(self, interaction: discord.Interaction, title: str, name: str) -> None:
        name = discord.utils.escape_markdown(name)
        await journal(self.bot, title, {"Nazwa": name, "Kto": interaction.user.mention})

    # Rodzaje

    @group.command(name="rodzaj", description="Tworzy rodzaj poradnika albo zmienia jego szablon")
    @app_commands.describe(
        nazwa="Nowa nazwa albo istniejący rodzaj z listy",
        po_angielsku="Nazwa w wersji EN. Puste: bot przetłumaczy",
        forum="Gdzie trafiają takie poradniki (domyślnie poradniki o grze)",
    )
    @app_commands.choices(forum=FORUM_CHOICES)
    async def kind(
        self,
        interaction: discord.Interaction,
        nazwa: KindName,
        po_angielsku: KindName | None = None,
        forum: str | None = None,
    ) -> None:
        if match(nazwa, list(BUILTIN_KINDS)):
            await self._tell(interaction, "To rodzaj wbudowany. Wybierz inną nazwę.")
            return
        old = await self.catalog.find_kind(nazwa)
        place = forum or (old.forum if old else "game_guides")
        base = KINDS[FORUM_KINDS[place]]

        async def submit(sent: discord.Interaction, polish: str, english: str) -> None:
            await sent.response.defer(ephemeral=True)
            if not await self.interaction_check(sent):
                return
            # Ktoś mógł dodać ten sam rodzaj, gdy formularz był otwarty.
            current = await self.catalog.find_kind(nazwa)
            name_en = po_angielsku or (current.name_en if current else None)
            if not name_en:
                name_en = await self.catalog.translated(nazwa, "en", KIND_LENGTH)
            name_pl = current.name_pl if current else nazwa.strip()
            kind_id = current.id if current else 0
            await self.catalog.repository.save_kind(
                GuideKind(kind_id, place, name_pl, name_en.strip(), polish, english)
            )
            await self._log(sent, "📘 Rodzaj poradnika", name_pl)
            await self._tell(
                sent,
                f"Zapisano rodzaj **{discord.utils.escape_markdown(name_pl)}** "
                f"(EN: {discord.utils.escape_markdown(name_en)}). "
                "Wybierzesz go w `/dodaj poradnik`.",
            )

        fields = [
            ("Szablon po polsku", old.text_pl if old else base.text_pl, MAX_FRESH, True),
            ("Szablon po angielsku", old.text_en if old else base.text_en, MAX_FRESH, True),
        ]
        await interaction.response.send_modal(TextModal(nazwa.strip(), fields, submit))

    @group.command(name="usun-rodzaj", description="Usuwa własny rodzaj, poradniki zostają")
    async def delete_kind(self, interaction: discord.Interaction, rodzaj: str) -> None:
        kind = await self.catalog.find_kind(rodzaj)
        if kind is None:
            await self._tell(interaction, "Nie ma takiego własnego rodzaju. Wybierz go z listy.")
            return

        async def confirm(click: discord.Interaction) -> str:
            if not await self.interaction_check(click):
                return "To mogą zrobić tylko R4, R5 i DEV."
            await self.catalog.repository.delete_kind(kind.id)
            await self._log(click, "🗑️ Usunięty rodzaj poradnika", kind.name_pl)
            return "Rodzaj usunięty. Opublikowane poradniki zostały bez zmian."

        text = f"**{discord.utils.escape_markdown(kind.name_pl)}**\nZniknie też jego szablon."
        await interaction.response.send_message(
            embed=themed_embed("🗑️ Usunąć ten rodzaj?", text, Style.WAR),
            view=ConfirmView(confirm),
            ephemeral=True,
        )

    @kind.autocomplete("nazwa")
    @delete_kind.autocomplete("rodzaj")
    async def suggest_kinds(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not await self.interaction_check(interaction):
            return []
        names = [kind.name_pl for kind in await self.catalog.repository.kinds()]
        found = [name for name in names if current.casefold() in name.casefold()]
        return [app_commands.Choice(name=name, value=name) for name in found[:25]]

    # Poradniki

    @group.command(name="usun", description="Usuwa poradnik razem z komentarzami")
    @app_commands.describe(
        poradnik="Zacznij pisać tytuł i wybierz z listy",
        obie_wersje="Usuń też wersję w drugim języku (domyślnie tak)",
    )
    async def delete_guide(
        self, interaction: discord.Interaction, poradnik: str, obie_wersje: bool = True
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        publishing = self.bot.get_cog("Publishing")
        guide = await publishing.find_guide(interaction.guild, poradnik)
        if guide is None:
            await self._tell(interaction, "Wybierz poradnik z listy podpowiedzi.")
            return
        threads = [guide]
        _, versions = await publishing.versions(guide)
        for number in versions.values() if obie_wersje else ():
            if number != guide.id:
                second = await publishing.find_guide(interaction.guild, str(number))
                threads += [second] if second else []

        async def confirm(click: discord.Interaction) -> str:
            if not await self.interaction_check(click):
                return "To mogą zrobić tylko R4, R5 i DEV."
            deleted = 0
            for thread in threads:
                try:
                    await thread.delete()
                except discord.NotFound:
                    pass  # ktoś usunął go wcześniej
                except discord.HTTPException as error:
                    log.warning("Nie udało się usunąć poradnika: %s", error)
                    continue
                deleted += 1
                await self.catalog.forget_guide(thread.id)
                await self._log(click, "🗑️ Usunięty poradnik", thread.name)
            publishing.forget_archive()
            if deleted < len(threads):
                return f"Usunięto {deleted} z {len(threads)}. {FAILED}"
            return "Poradnik usunięty."

        names = "\n".join(f"▫️ {discord.utils.escape_markdown(t.name)} {t.mention}" for t in threads)
        note = ""
        if obie_wersje and len(threads) == 1:
            note = "\n⚠️ Nie znam drugiej wersji językowej. Jeśli istnieje, usuń ją osobno."
        await interaction.followup.send(
            embed=themed_embed(
                "🗑️ Usunąć ten poradnik?",
                f"{names}{note}\n\nZnikną też uzupełnienia i komentarze. "
                "**Tego nie da się cofnąć.**",
                Style.WAR,
            ),
            view=ConfirmView(confirm),
            ephemeral=True,
        )

    @delete_guide.autocomplete("poradnik")
    async def suggest_guides(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        return await self.bot.get_cog("Publishing").suggest_guides(interaction, current)

    # Tagi

    @group.command(name="tag", description="Tworzy tag na forum PL i EN")
    @app_commands.describe(
        nazwa="Nazwa na forum PL, do 20 znaków",
        po_angielsku="Nazwa na forum EN. Puste: bot przetłumaczy",
        emoji="Zwykłe emoji przed nazwą",
    )
    @app_commands.choices(forum=FORUM_CHOICES)
    async def tag(
        self,
        interaction: discord.Interaction,
        nazwa: TagName,
        forum: str = "game_guides",
        po_angielsku: TagName | None = None,
        emoji: Emoji | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        guild, polish = interaction.guild, nazwa.strip()
        if match(polish, await self.catalog.tag_names(guild, forum, "pl")):
            await self._tell(interaction, "Taki tag już jest. Zmienia go `/poradniki zmien-tag`.")
            return
        forums = await self.catalog.forums(guild, forum)
        if len(forums) < 2:
            await self._tell(interaction, "Nie znam tych forów. Użyj /synchronizuj-role.")
            return
        for language in forums:
            if await self.catalog.free_slots(guild, forum, language) < 1:
                await self._tell(interaction, NO_ROOM)
                return
        english = po_angielsku or await self.catalog.translated(polish, "en", TAG_LENGTH)
        try:
            await self.catalog.ensure_tags(forums["pl"], [polish], emoji)
            await self.catalog.ensure_tags(forums["en"], [english.strip()], emoji)
        except discord.HTTPException as error:
            log.warning("Tag odrzucony: %s", error)
            await self._tell(interaction, f"{FAILED} Sprawdź, czy emoji jest poprawne.")
            return
        await self.catalog.repository.set_tag_pair(forum, polish, english.strip())
        await self._log(interaction, "🏷️ Nowy tag", f"{polish} / {english}")
        await self._tell(interaction, f"Dodano tag **{polish}** (EN: **{english}**).")

    async def _pair(
        self, interaction: discord.Interaction, forum: str, name: str
    ) -> tuple[str, str] | None:
        """Nazwy istniejącego tagu na obu forach. Tagi języka można tylko usunąć."""
        channels = await self.catalog.forums(interaction.guild, forum)
        existing = [tag.name for item in channels.values() for tag in item.available_tags]
        found = match(name, existing)
        if not found:
            return None
        if found in ("PL", "EN"):
            return found, found
        polish = await self.catalog.tag_names(interaction.guild, forum, "pl")
        language = "pl" if match(found, polish) else "en"
        [pair] = await self.catalog.resolve_tags(interaction.guild, forum, language, [found])
        return pair[0] or found, pair[1] or found

    @group.command(name="zmien-tag", description="Zmienia nazwę lub emoji tagu, wpisy go zachowają")
    @app_commands.describe(
        tag="Obecny tag",
        nazwa="Nowa nazwa na forum PL",
        po_angielsku="Nowa nazwa na forum EN. Puste: bez zmian",
    )
    @app_commands.choices(forum=FORUM_CHOICES)
    async def rename_tag(
        self,
        interaction: discord.Interaction,
        tag: str,
        nazwa: TagName,
        forum: str = "game_guides",
        po_angielsku: TagName | None = None,
        emoji: Emoji | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        pair = await self._pair(interaction, forum, tag)
        if pair is None or pair[0] in ("PL", "EN"):
            await self._tell(interaction, "Wybierz tag z listy i sprawdź, czy forum się zgadza.")
            return
        polish, english = nazwa.strip(), (po_angielsku or pair[1]).strip()
        forums = await self.catalog.forums(interaction.guild, forum)
        for language, old, new in (("pl", pair[0], polish), ("en", pair[1], english)):
            names = await self.catalog.tag_names(interaction.guild, forum, language)
            if not same(old, new) and match(new, names):
                await self._tell(interaction, f"Tag „{new}” już istnieje na forum {language}.")
                return
        try:
            for language, old, new in (("pl", pair[0], polish), ("en", pair[1], english)):
                if language in forums:
                    await self.catalog.change_tag(forums[language], old, new, emoji)
        except discord.HTTPException as error:
            log.warning("Zmiana tagu odrzucona: %s", error)
            await self._tell(interaction, f"{FAILED} Sprawdź, czy emoji jest poprawne.")
            return
        await self.catalog.repository.forget_tag(forum, *pair)
        await self.catalog.repository.set_tag_pair(forum, polish, english)
        await self._log(interaction, "🏷️ Zmieniony tag", f"{pair[0]} → {polish}")
        await self._tell(interaction, f"Tag zmieniony: **{polish}** (EN: **{english}**).")

    @group.command(name="usun-tag", description="Usuwa tag z obu forów i ze wszystkich wpisów")
    @app_commands.choices(forum=FORUM_CHOICES)
    async def delete_tag(
        self, interaction: discord.Interaction, tag: str, forum: str = "game_guides"
    ) -> None:
        pair = await self._pair(interaction, forum, tag)
        if pair is None:
            await self._tell(interaction, "Wybierz tag z listy i sprawdź, czy forum się zgadza.")
            return

        async def confirm(click: discord.Interaction) -> str:
            if not await self.interaction_check(click):
                return "To mogą zrobić tylko R4, R5 i DEV."
            forums = await self.catalog.forums(click.guild, forum)
            for language, name in zip(("pl", "en"), pair, strict=True):
                if language in forums:
                    await self.catalog.change_tag(forums[language], name, None)
            await self.catalog.repository.forget_tag(forum, *pair)
            await self._log(click, "🗑️ Usunięty tag", " / ".join(dict.fromkeys(pair)))
            return "Tag usunięty."

        names = " / ".join(dict.fromkeys(pair))
        await interaction.response.send_message(
            embed=themed_embed(
                "🗑️ Usunąć ten tag?",
                f"**{discord.utils.escape_markdown(names)}** z: {FORUMS[forum]} (PL i EN)\n"
                "Zniknie też z wszystkich poradników. Tego nie da się cofnąć.",
                Style.WAR,
            ),
            view=ConfirmView(confirm),
            ephemeral=True,
        )

    @rename_tag.autocomplete("tag")
    @delete_tag.autocomplete("tag")
    async def suggest_tags(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not await self.interaction_check(interaction):
            return []
        key = getattr(interaction.namespace, "forum", None) or "game_guides"
        channels = await self.catalog.forums(interaction.guild, key)
        names = [tag.name for forum in channels.values() for tag in forum.available_tags]
        found = [n for n in dict.fromkeys(names) if current.casefold() in n.casefold()]
        return [app_commands.Choice(name=name, value=name) for name in found[:25]]

    @group.command(name="lista", description="Wszystkie rodzaje i tagi poradników")
    async def show(self, interaction: discord.Interaction) -> None:
        kinds = [f"▫️ {name} (wbudowany)" for name in BUILTIN_KINDS]
        kinds += [
            f"▫️ {discord.utils.escape_markdown(f'{k.name_pl} / {k.name_en}')}, {FORUMS[k.forum]}"
            for k in await self.catalog.repository.kinds()
        ]
        embed = themed_embed("📘 Rodzaje i tagi", "\n".join(kinds)[:3000], Style.INFO)
        for key, title in FORUMS.items():
            for language, forum in (await self.catalog.forums(interaction.guild, key)).items():
                names = ", ".join(tag.name for tag in forum.available_tags)
                embed.add_field(
                    name=f"{title} {language.upper()}: {len(forum.available_tags)}/{FORUM_TAGS}",
                    value=discord.utils.escape_markdown(names)[:1024] or "-",
                    inline=False,
                )
        await interaction.response.send_message(embed=embed, ephemeral=True)


NO_ROOM = (
    f"Discord pozwala na {FORUM_TAGS} tagów na forum i nie ma już miejsca. Usuń zbędny tag przez "
    "`/poradniki usun-tag`. Tagi PL i EN nie są już potrzebne, bo każdy język ma osobne forum."
)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Guides(bot))
