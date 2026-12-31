"""Komendy /dodaj dla R4, R5 i DEV: formularz z szablonem, podgląd i publikacja."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.cogs.events import Announcement, signup_embed
from rok_manager.bot.confirm import ConfirmView
from rok_manager.bot.guide_catalog import (
    FORUMS,
    KIND_LENGTH,
    LANGUAGES,
    POST_TAGS,
    TAG_LENGTH,
    GuideCatalog,
    TagPair,
    match,
)
from rok_manager.bot.journal import journal
from rok_manager.bot.language import pick
from rok_manager.bot.role_safety import is_officer, role_problem
from rok_manager.database.guides import GuideKind
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import COMMANDER_TAGS, GUIDE_TAGS, LOCALIZED, language_key
from rok_manager.server_setup.planner import IdStore
from rok_manager.server_setup.publisher import ALL_POSTS
from rok_manager.services.theme import Style, single_embeds, themed_embed
from rok_manager.services.translator import TranslationError

log = logging.getLogger(__name__)
BANNERS = Path(__file__).resolve().parents[4] / "assets" / "banners"
START_FORMAT = "%d.%m.%Y %H:%M"
# Podgląd obu wersji musi zmieścić się w limicie 6000 znaków. Tłumaczenie bywa dłuższe.
MAX_TITLE = 90
MAX_FRESH = 2000
MAX_TEXT = 2450
MAX_PLAIN = 2000  # zwykła wiadomość na Discordzie
GUIDE_FORUMS = tuple(FORUMS)
BUILTIN_KINDS = {"Poradnik o grze": "guide", "Dowódca": "commander"}
FORUM_KINDS = {"game_guides": "guide", "commander_guides": "commander"}
ARCHIVE_SECONDS = 300

GUIDE_PL = (
    "**Dla kogo:** \n\n**I.** \n**II.** \n**III.** \n\n**⚠️ Częste błędy**\n▫️ "
)
GUIDE_EN = "**For:** \n\n**I.** \n**II.** \n**III.** \n\n**⚠️ Common mistakes**\n▫️ "
COMMANDER_PL = (
    "**Zastosowanie:** \n**Umiejętności:** \n**Drzewko talentów:** \n**Parowania:** \n"
    "**Ekwipunek:** \n**Mocne strony:** \n**Słabe strony:** \n**Dla F2P:** "
)
COMMANDER_EN = (
    "**Role:** \n**Skills:** \n**Talent tree:** \n**Pairings:** \n"
    "**Equipment:** \n**Strengths:** \n**Weaknesses:** \n**For F2P:** "
)


@dataclass(frozen=True, slots=True)
class Kind:
    """Szablon wpisu: gdzie trafia, jak wygląda i kogo może powiadomić."""

    label: str
    channel: str
    banner: str
    style: Style = Style.GOLD
    alert: str | None = None
    text_pl: str = ""
    text_en: str = ""
    tags: tuple[str, ...] = ()
    plain: bool = False  # sam tekst, bez tytułu i embeda


KINDS = {
    "guide": Kind(
        "Poradnik", "game_guides", "academy", Style.INFO, "alert_guides",
        GUIDE_PL, GUIDE_EN, GUIDE_TAGS,
    ),
    "commander": Kind(
        "Dowódca", "commander_guides", "commanders", Style.WAR, "alert_guides",
        COMMANDER_PL, COMMANDER_EN, COMMANDER_TAGS,
    ),
    "announcement": Kind("Ogłoszenie", "announcements", "announcements"),
    "order": Kind(
        "Rozkaz", "orders", "alliance", Style.WAR, None,
        "**Cel:** \n**Kiedy (UTC):** \n**Gdzie (X, Y):** \n**Co zabrać:** ",
        "**Target:** \n**When (UTC):** \n**Where (X, Y):** \n**What to bring:** ",
    ),
    "calendar": Kind(
        "Wpis w kalendarzu", "calendar", "events", Style.INFO, "alert_game",
        "**Od (UTC):** \n**Do (UTC):** \n**Jak się przygotować:** ",
        "**From (UTC):** \n**To (UTC):** \n**How to prepare:** ",
    ),
    "code": Kind("Kod podarunkowy", "gift_codes", "events", Style.GOLD, "alert_codes"),
    "fort": Kind(
        "Fort barbarzyńców", "events", "events", Style.WAR, "alert_forts",
        "**Zbiórka (X, Y):** \n**Poziom fortu:** \n**Dowódcy:** ",
        "**Meeting point (X, Y):** \n**Fort level:** \n**Commanders:** ",
    ),
    "alliance": Kind(
        "Wydarzenie sojuszu", "events", "events", Style.GOLD, "alert_events",
        "**Co robimy:** \n**Miejsce:** \n**Co przygotować:** ",
        "**What we do:** \n**Place:** \n**What to prepare:** ",
    ),
    "kvk": Kind(
        "KvK", "events", "leadership", Style.WAR, "alert_kvk",
        "**Cel:** \n**Zbiórka (X, Y):** \n**Jednostki:** ",
        "**Target:** \n**Meeting point (X, Y):** \n**Troops:** ",
    ),
    # Wiadomości prywatne z /napisz-do.
    "dm_staff": Kind("Od dowództwa", "general", "leadership", Style.WAR),
    "dm_info": Kind("Informacja", "general", "announcements"),
    "dm_event": Kind("Zaproszenie na wydarzenie", "general", "events"),
    # Te trzy trafiają w miejsce wybrane w komendzie, a nie na stały kanał.
    "supplement": Kind(
        "Uzupełnienie poradnika", "game_guides", "", Style.INFO, "alert_guides",
    ),
    "message": Kind("Wiadomość", "general", "", plain=True),
    "fancy": Kind("Wiadomość z banerem", "general", "announcements"),
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Draft:
    """Wpis w przygotowaniu. language to język, w którym pisze autor."""

    kind: str
    notify: bool = False
    title_pl: str = ""
    text_pl: str = ""
    title_en: str = ""
    text_en: str = ""
    source: str = ""
    tags: tuple[TagPair, ...] = ()
    custom: GuideKind | None = None  # własny rodzaj poradnika
    starts_at: int | None = None
    language: str = "pl"
    both: bool = True
    translate: bool = True
    recipient: discord.Member | None = None  # adresat wiadomości prywatnej
    signature: str = ""
    only_translation: bool = False  # adresat dostaje samo tłumaczenie
    problem: str = ""
    places: tuple[tuple[str, int], ...] = ()  # język i ID kanału lub wątku

    @property
    def limit(self) -> int:
        return MAX_PLAIN if self.spec.plain else MAX_TEXT

    def filled(self, language: str) -> bool:
        title, text = self.version(language)
        return bool(text if self.spec.plain else title)

    @property
    def headline(self) -> str:
        title, text = self.version(self.language)
        return discord.utils.escape_markdown(title or text[:100])

    @property
    def spec(self) -> Kind:
        base, custom = KINDS[self.kind], self.custom
        if custom is None:
            return base
        name = custom.name(self.language)
        return replace(base, label=name, text_pl=custom.text_pl, text_en=custom.text_en)

    def tag_names(self, language: str) -> list[str]:
        return [pair[LANGUAGES.index(language)] for pair in self.tags]

    @property
    def other(self) -> str:
        return "en" if self.language == "pl" else "pl"

    def version(self, language: str) -> tuple[str, str]:
        return getattr(self, f"title_{language}"), getattr(self, f"text_{language}")

    @property
    def ready(self) -> list[str]:
        """Gotowe wersje językowe, zaczynając od języka autora."""
        return [lang for lang in (self.language, self.other) if self.filled(lang)]

    @property
    def outgoing(self) -> list[str]:
        """Wersje, które dostanie adresat. Puste, gdy brakuje wymaganego tłumaczenia."""
        if self.only_translation:
            return [self.other] if self.filled(self.other) else []
        return self.ready

    @property
    def editable(self) -> list[str]:
        """Drugi język jest w formularzu przy pisaniu ręcznym i przy poprawianiu tłumaczenia."""
        manual = not self.translate or self.problem or self.filled(self.other)
        return [self.language, self.other] if self.both and manual else [self.language]


def parse_start(text: str, now: datetime) -> int:
    """Czas gry, czyli UTC."""
    try:
        start = datetime.strptime(text.strip(), START_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        raise ValueError(
            "Podaj start jako DD.MM.RRRR GG:MM, na przykład 30.12.2026 19:00."
        ) from None
    if not now < start < now + timedelta(days=365):
        raise ValueError("Start musi być w przyszłości, najdalej za rok. Czas podaj w UTC.")
    return int(start.timestamp())


def shorten(text: str, limit: int = MAX_TEXT) -> str:
    return text if len(text) <= limit else f"{text[: limit - 1]}…"


def draft_embeds(draft: Draft, language: str) -> list[discord.Embed]:
    title, text = draft.version(language)
    if draft.spec.banner:
        embeds = single_embeds(draft.spec.banner, draft.spec.style, title, text)
    else:
        embeds = [themed_embed(title, text, draft.spec.style)]
    if draft.custom:
        embeds[-1].set_author(name=f"📘 {draft.custom.name(language)}")
    if draft.recipient:
        guild = draft.recipient.guild
        embeds[-1].set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
        polish = language == "pl"
        embeds[-1].add_field(
            name=f"✍️ {'Od' if polish else 'From'}: {draft.signature}",
            value="Bot nie czyta odpowiedzi. Odpisz na serwerze."
            if polish
            else "The bot does not read replies. Please answer on the server.",
        )
    if draft.source:
        label = "Źródło" if language == "pl" else "Source"
        embeds[-1].add_field(
            name=f"📚 {label} • {datetime.now(UTC):%Y-%m-%d}", value=draft.source
        )
    return embeds


def banner_files(draft: Draft) -> list[discord.File]:
    banner = draft.spec.banner
    return [discord.File(BANNERS / f"{banner}.png")] if banner else []


def aimed(
    draft: Draft,
    chosen: int,
    own: str | None,
    versions: dict[str, int],
    language: str | None,
    both: bool,
) -> Draft:
    """Ustawia cel. Bez drugiej wersji wpis trafia dokładnie w wybrane miejsce."""
    language = language or own or "pl"
    both = both and len(versions) == 2
    places = versions if both else {language: chosen}
    return replace(draft, language=language, both=both, places=tuple(places.items()))


LANGUAGE_CHOICES = [
    app_commands.Choice(name="Polski", value="pl"),
    app_commands.Choice(name="English", value="en"),
]


TagText = app_commands.Range[str, 1, TAG_LENGTH]


def suggestions(
    names: list[str], current: str, new_label: str, limit: int
) -> list[app_commands.Choice[str]]:
    """Pasujące nazwy, a na końcu propozycja utworzenia nowej."""
    current = current.strip()
    found = [name for name in names if current.casefold() in name.casefold()][:24]
    choices = [app_commands.Choice(name=name, value=name) for name in found]
    if len(current) >= 2 and len(current) <= limit and not match(current, names):
        choices.append(app_commands.Choice(name=f"➕ {new_label}: {current}", value=current))
    return choices


def translation_options(command):
    """Wspólne opcje języka dla wszystkich komend /dodaj."""
    command = app_commands.describe(
        jezyk="W jakim języku piszesz (domyślnie polski)",
        oba="Dodaj też na kanał w drugim języku (domyślnie tak)",
        tlumacz="Przetłumacz automatycznie. Nie: drugą wersję wpiszesz ręcznie",
    )(command)
    return app_commands.choices(jezyk=LANGUAGE_CHOICES)(command)


class DraftModal(discord.ui.Modal):
    def __init__(self, cog: Publishing, draft: Draft) -> None:
        super().__init__(title=draft.spec.label)
        self.cog = cog
        self.draft = draft
        fresh = not draft.ready
        self.inputs: dict[str, discord.ui.TextInput] = {}
        for language in draft.editable:
            title, text = draft.version(language)
            name = "po polsku" if language == "pl" else "po angielsku"
            required = language == draft.language
            template = getattr(draft.spec, f"text_{language}") if fresh else ""
            if not draft.spec.plain:
                self._input(f"title_{language}", f"Tytuł {name}", title, MAX_TITLE, required)
            self._input(
                f"text_{language}",
                f"Treść {name}",
                text or template,
                MAX_FRESH if fresh else draft.limit,
                required,
                discord.TextStyle.paragraph,
            )
        if draft.spec.tags or draft.kind == "supplement":
            self._input("source", "Źródło: link lub „własne”", draft.source, 300, True)

    def _input(
        self,
        name: str,
        label: str,
        value: str,
        limit: int,
        required: bool,
        style: discord.TextStyle = discord.TextStyle.short,
    ) -> None:
        self.inputs[name] = discord.ui.TextInput(
            style=style, required=required, max_length=limit, default=value or None
        )
        self.add_item(discord.ui.Label(text=label, component=self.inputs[name]))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        values = {name: item.value.strip() for name, item in self.inputs.items()}
        await self.cog.preview(interaction, replace(self.draft, problem="", **values))


class Publishing(commands.Cog):
    add = app_commands.Group(name="dodaj", description="Dodaje treści (R4, R5 i DEV)")

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = SettingsRepository(bot.db)
        self.catalog = GuideCatalog(bot)
        self._archive: tuple[float, list[discord.Thread]] = (0, [])

    async def cog_load(self) -> None:
        """Zapamiętuje pary PL i EN poradników opublikowanych przez server_setup."""
        store = IdStore(Path(self.bot.database_path).parent / "server_layout.json")
        pairs = {}
        for post in ALL_POSTS:
            polish, english = (store.get(f"message:{post.id}{end}") for end in ("", "_en"))
            if post.channel in GUIDE_FORUMS and polish and english:
                pairs[f"guide:{polish}"] = english
        known = await self.settings.load("")
        await self.settings.save({key: en for key, en in pairs.items() if key not in known})

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ids = await self.settings.load("role:")
        return is_officer(interaction.user, ids, self.bot.protection)

    @add.command(name="poradnik", description="Nowy poradnik o grze lub dowódcy")
    @app_commands.describe(
        rodzaj="Wybierz z listy albo wpisz nazwę nowego rodzaju",
        tag1="Wybierz z listy albo wpisz nowy tag, do 20 znaków",
        powiadom="Powiadom osoby z rolą Guide Updates",
    )
    @translation_options
    async def guide(
        self,
        interaction: discord.Interaction,
        rodzaj: app_commands.Range[str, 2, KIND_LENGTH],
        tag1: TagText,
        tag2: TagText | None = None,
        tag3: TagText | None = None,
        tag4: TagText | None = None,
        powiadom: bool = False,
        jezyk: str = "pl",
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        kind, custom = await self._kind(rodzaj, jezyk)
        key, guild = KINDS[kind].channel, interaction.guild
        names = [tag.strip() for tag in (tag1, tag2, tag3, tag4) if tag and tag.strip()]
        tags = await self.catalog.resolve_tags(guild, key, jezyk, names)
        draft = Draft(
            kind, powiadom, tags=tags, custom=custom, language=jezyk, both=oba, translate=tlumacz
        )
        new = await self.catalog.new_tags(guild, key, jezyk, draft.tag_names(jezyk))
        free = await self.catalog.free_slots(guild, key, jezyk)
        if len(new) > free:
            await self._refuse(
                interaction,
                f"Nowe tagi: {', '.join(new)}, a wolnych miejsc na forum: {free} (limit Discorda "
                "to 20). Wybierz tagi z listy albo usuń zbędny przez `/poradniki usun-tag`. "
                "Tagi PL i EN nie są już potrzebne, bo każdy język ma osobne forum.",
            )
            return
        await self._open(interaction, draft)

    @guide.autocomplete("tag1")
    @guide.autocomplete("tag2")
    @guide.autocomplete("tag3")
    @guide.autocomplete("tag4")
    async def suggest_tags(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not await self.interaction_check(interaction):
            return []
        options = interaction.namespace
        language = getattr(options, "jezyk", None) or "pl"
        kind, _ = await self._kind(getattr(options, "rodzaj", None) or "", language)
        names = await self.catalog.tag_names(interaction.guild, KINDS[kind].channel, language)
        return suggestions(names, current, "Nowy tag", TAG_LENGTH)

    @guide.autocomplete("rodzaj")
    async def suggest_kinds(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not await self.interaction_check(interaction):
            return []
        names = [*BUILTIN_KINDS, *(k.name_pl for k in await self.catalog.repository.kinds())]
        return suggestions(names, current, "Nowy rodzaj", KIND_LENGTH)

    async def _kind(self, name: str, language: str) -> tuple[str, GuideKind | None]:
        """Rodzaj wbudowany, własny albo nowy, który zapisze się przy publikacji."""
        name = name.strip()
        if not name:
            return "guide", None
        if builtin := match(name, list(BUILTIN_KINDS)):
            return BUILTIN_KINDS[builtin], None
        if custom := await self.catalog.find_kind(name):
            return FORUM_KINDS[custom.forum], custom
        polish, english = (name, "") if language == "pl" else ("", name)
        return "guide", GuideKind(0, "game_guides", polish, english, GUIDE_PL, GUIDE_EN)

    async def _named(self, draft: Draft) -> Draft:
        """Uzupełnia nazwy nowych tagów i rodzaju w drugim języku."""
        both = draft.both and draft.translate
        tags = await self.catalog.complete_tags(draft.tags, both)
        custom = draft.custom
        if custom and not (custom.name_pl and custom.name_en):
            name = custom.name(draft.language)
            other = await self.catalog.translated(name, draft.other, KIND_LENGTH) if both else name
            custom = replace(custom, **{f"name_{draft.other}": other})
        return replace(draft, tags=tags, custom=custom)

    async def _novelties(self, guild: discord.Guild, draft: Draft) -> str:
        """Zdanie do podglądu o tym, co powstanie razem z wpisem."""
        text = ""
        if draft.custom and not draft.custom.id:
            text += f"\n📘 Nowy rodzaj: **{draft.custom.name_pl}** (EN: {draft.custom.name_en})"
        for language in draft.ready if draft.tags else []:
            new = await self.catalog.new_tags(
                guild, draft.spec.channel, language, draft.tag_names(language)
            )
            if new:
                text += f"\n🏷️ Nowe tagi {language.upper()}: **{', '.join(new)}**"
        return f"{text}\nJeśli to literówka, kliknij Anuluj." if text else ""

    async def _forum_tags(
        self, channels: dict, draft: Draft
    ) -> tuple[dict[str, list[discord.ForumTag]], str]:
        """Tworzy brakujące tagi i wybiera najwyżej pięć dla każdej wersji."""
        chosen, note = {}, ""
        for language, forum in channels.items():
            if not isinstance(forum, discord.ForumChannel):
                continue
            tags, skipped = await self.catalog.ensure_tags(forum, draft.tag_names(language))
            tags += [tag for tag in forum.available_tags if tag.name == language.upper()]
            chosen[language] = tags[:POST_TAGS]
            if skipped:
                note += f"\n⚠️ Na forum {language.upper()} brak miejsca na: {', '.join(skipped)}."
        if len(chosen) == len(LANGUAGES):
            for polish, english in draft.tags:
                await self.catalog.repository.set_tag_pair(draft.spec.channel, polish, english)
        return chosen, note

    @add.command(name="ogloszenie", description="Ogłoszenie dla całego serwera")
    @translation_options
    async def announcement(
        self,
        interaction: discord.Interaction,
        jezyk: str = "pl",
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        await self._open(
            interaction, Draft("announcement", language=jezyk, both=oba, translate=tlumacz)
        )

    @add.command(name="rozkaz", description="Rozkaz dla członków sojuszu")
    @translation_options
    async def order(
        self,
        interaction: discord.Interaction,
        jezyk: str = "pl",
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        await self._open(
            interaction, Draft("order", language=jezyk, both=oba, translate=tlumacz)
        )

    @add.command(name="kalendarz", description="Wydarzenie w grze, na przykład More Than Gems")
    @app_commands.describe(powiadom="Powiadom osoby z rolą Game Events")
    @translation_options
    async def calendar(
        self,
        interaction: discord.Interaction,
        powiadom: bool = False,
        jezyk: str = "pl",
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        draft = Draft("calendar", powiadom, language=jezyk, both=oba, translate=tlumacz)
        await self._open(interaction, draft)

    @add.command(name="kod", description="Kod podarunkowy")
    @app_commands.describe(
        kod="Kod z gry",
        nagroda="Co można dostać",
        wazny_do="Do kiedy działa, jeśli wiadomo",
        powiadom="Powiadom osoby z rolą Gift Codes",
    )
    @translation_options
    async def code(
        self,
        interaction: discord.Interaction,
        kod: app_commands.Range[str, 4, 30],
        nagroda: app_commands.Range[str, 1, 200] | None = None,
        wazny_do: app_commands.Range[str, 1, 50] | None = None,
        powiadom: bool = False,
        jezyk: str = "pl",
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9]+", kod):
            await interaction.response.send_message(
                "Kod może mieć tylko litery i cyfry.", ephemeral=True
            )
            return
        # Stałe napisy mamy w obu językach, więc tłumaczymy tylko opis nagrody.
        texts = {
            "pl": ("🎁 Nowy kod podarunkowy", "Nagroda", "Ważny do"),
            "en": ("🎁 New gift code", "Reward", "Valid until"),
        }
        draft = Draft(
            "code", powiadom, language=jezyk, both=oba, translate=tlumacz and bool(nagroda)
        )
        for language in [jezyk, draft.other] if oba else [jezyk]:
            title, reward, until = texts[language]
            lines = [f"```\n{kod}\n```"]
            if nagroda:
                lines.append(f"**{reward}:** {nagroda}")
            if wazny_do:
                lines.append(f"**{until}:** {wazny_do}")
            draft = replace(
                draft, **{f"title_{language}": title, f"text_{language}": "\n".join(lines)}
            )
        if draft.both and draft.translate:
            # Pusta druga wersja zostanie przetłumaczona w podglądzie.
            draft = replace(draft, **{f"title_{draft.other}": "", f"text_{draft.other}": ""})
        await self.preview(interaction, draft)

    @add.command(name="wydarzenie", description="Wydarzenie sojuszu z zapisami i przypomnieniem")
    @app_commands.describe(
        rodzaj="Szablon wydarzenia",
        start="Czas gry UTC, na przykład 30.12.2026 19:00",
        powiadom="Powiadom osoby z pasującą rolą",
    )
    @app_commands.choices(
        rodzaj=[
            app_commands.Choice(name=KINDS[key].label, value=key)
            for key in ("fort", "alliance", "kvk")
        ]
    )
    @translation_options
    async def event(
        self,
        interaction: discord.Interaction,
        rodzaj: app_commands.Choice[str],
        start: str,
        powiadom: bool = False,
        jezyk: str = "pl",
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        try:
            starts_at = parse_start(start, datetime.now(UTC))
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        draft = Draft(
            rodzaj.value,
            powiadom,
            starts_at=starts_at,
            language=jezyk,
            both=oba,
            translate=tlumacz,
        )
        await self._open(interaction, draft)

    @add.command(name="uzupelnienie", description="Dopisuje nową część do istniejącego poradnika")
    @app_commands.describe(
        poradnik="Zacznij pisać tytuł i wybierz z listy",
        druga_wersja="Ten sam poradnik w drugim języku, jeśli bot jeszcze go nie zna",
        powiadom="Powiadom osoby z rolą Guide Updates",
        jezyk="W jakim języku piszesz (domyślnie język poradnika)",
        oba="Uzupełnij też wersję w drugim języku (domyślnie tak)",
        tlumacz="Przetłumacz automatycznie. Nie: drugą wersję wpiszesz ręcznie",
    )
    @app_commands.choices(jezyk=LANGUAGE_CHOICES)
    async def supplement(
        self,
        interaction: discord.Interaction,
        poradnik: str,
        druga_wersja: str | None = None,
        powiadom: bool = False,
        jezyk: str | None = None,
        oba: bool = True,
        tlumacz: bool = True,
    ) -> None:
        guide = await self.find_guide(interaction.guild, poradnik)
        second = await self.find_guide(interaction.guild, druga_wersja) if druga_wersja else None
        if guide is None or (druga_wersja and second is None):
            await self._refuse(interaction, "Wybierz poradnik z listy podpowiedzi.")
            return
        language, versions = await self.versions(guide)
        if second:
            other, _ = await self.versions(second)
            if other == language:
                await self._refuse(interaction, "Druga wersja musi być z forum w innym języku.")
                return
            versions = {language: guide.id, other: second.id}
            await self.settings.save({f"guide:{versions['pl']}": versions["en"]})
        draft = Draft("supplement", powiadom, translate=tlumacz)
        await self._open(interaction, aimed(draft, guide.id, language, versions, jezyk, oba))

    @supplement.autocomplete("poradnik")
    @supplement.autocomplete("druga_wersja")
    async def suggest_guides(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if not await self.interaction_check(interaction):
            return []
        choices = []
        for thread, language in await self._guides(interaction.guild):
            if current.casefold() in thread.name.casefold():
                name = f"[{language.upper()}] {thread.name}"[:100]
                choices.append(app_commands.Choice(name=name, value=str(thread.id)))
        return choices[:25]

    async def _guides(self, guild: discord.Guild) -> list[tuple[discord.Thread, str]]:
        ids = await self.settings.load("channel:")
        forums = {
            ids.get(language_key(key, language), 0): language
            for key in GUIDE_FORUMS
            for language in ("pl", "en")
        }
        read_at, archived = self._archive
        if not read_at or time.monotonic() - read_at > ARCHIVE_SECONDS:
            # Nieaktywne wątki Discord archiwizuje i trzeba je pobrać osobno.
            archived = []
            for forum in filter(None, map(guild.get_channel, forums)):
                try:
                    archived += [thread async for thread in forum.archived_threads(limit=100)]
                except discord.HTTPException as error:
                    log.warning("Nie udało się pobrać starszych poradników: %s", error)
            self._archive = (time.monotonic(), archived)
        threads = {thread.id: thread for thread in (*archived, *guild.threads)}
        return [(t, forums[t.parent_id]) for t in threads.values() if t.parent_id in forums]

    def forget_archive(self) -> None:
        self._archive = (0, [])

    async def find_guide(self, guild: discord.Guild, value: str) -> discord.Thread | None:
        if not value.isdecimal():
            return None
        found = await self._guides(guild)
        return next((thread for thread, _ in found if thread.id == int(value)), None)

    async def versions(self, channel) -> tuple[str | None, dict[str, int]]:
        """Język kanału lub wątku oraz ID znanych wersji. Zwykły kanał nie ma języka."""
        ids = await self.settings.load("channel:")
        thread = isinstance(channel, discord.Thread)
        place = channel.parent_id if thread else channel.id
        for key in LOCALIZED:
            pair = {lang: ids.get(language_key(key, lang)) for lang in ("pl", "en")}
            if place not in pair.values():
                continue
            language = "pl" if pair["pl"] == place else "en"
            if thread:
                pair = {language: channel.id}
                for polish, english in (await self.settings.load("guide:")).items():
                    if channel.id in (int(polish), english):
                        pair = {"pl": int(polish), "en": english}
            return language, {lang: number for lang, number in pair.items() if number}
        return None, {}

    @app_commands.command(name="napisz", description="Wysyła wiadomość jako bot (R4, R5 i DEV)")
    @app_commands.describe(
        kanal="Gdzie wysłać (domyślnie ten kanał)",
        ozdobna="Z tytułem i banerem zamiast zwykłego tekstu",
        jezyk="W jakim języku piszesz",
        oba="Dodaj drugą wersję językową (domyślnie tylko na kanałach PL i EN)",
        tlumacz="Przetłumacz automatycznie. Nie: drugą wersję wpiszesz ręcznie",
    )
    @app_commands.choices(jezyk=LANGUAGE_CHOICES)
    async def write(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel | discord.Thread | None = None,
        ozdobna: bool = False,
        jezyk: str | None = None,
        oba: bool | None = None,
        tlumacz: bool = True,
    ) -> None:
        number = kanal.id if kanal else interaction.channel_id
        channel = interaction.guild.get_channel_or_thread(number)
        if channel is None or isinstance(channel, discord.ForumChannel):
            await self._refuse(interaction, "Tu nie mogę pisać. Wybierz kanał tekstowy.")
            return
        # Bot widzi więcej kanałów niż R4 i R5, więc liczą się uprawnienia autora.
        allowed = channel.permissions_for(interaction.user)
        thread = isinstance(channel, discord.Thread)
        can_write = allowed.send_messages_in_threads if thread else allowed.send_messages
        if not (allowed.view_channel and can_write):
            await self._refuse(interaction, "Nie masz prawa pisać na tym kanale.")
            return
        language, versions = await self.versions(channel)
        if oba is None:
            oba = language is not None
        if language is None:
            # Zwykły kanał: obie wersje trafią na niego jedna pod drugą.
            versions = {"pl": number, "en": number}
        draft = Draft("fancy" if ozdobna else "message", translate=tlumacz)
        await self._open(interaction, aimed(draft, number, language, versions, jezyk, oba))

    @app_commands.command(name="napisz-do", description="Prywatna wiadomość od bota do osoby")
    @app_commands.describe(
        osoba="Kto dostanie wiadomość",
        styl="Baner i kolor (domyślnie Od dowództwa)",
        podpis="Pokaż, kto pisze. Nie: podpisze się dowództwo sojuszu",
        jezyk="W jakim języku piszesz (domyślnie polski)",
        wersja="Co dostanie ta osoba (domyślnie według jej roli Polish lub English)",
        tlumacz="Przetłumacz automatycznie. Nie: drugą wersję wpiszesz ręcznie",
    )
    @app_commands.choices(
        jezyk=LANGUAGE_CHOICES,
        wersja=[
            app_commands.Choice(name="Tylko mój tekst", value="own"),
            app_commands.Choice(name="Tylko tłumaczenie", value="translated"),
            app_commands.Choice(name="Obie wersje", value="both"),
        ],
        styl=[
            app_commands.Choice(name=KINDS[key].label, value=key)
            for key in ("dm_staff", "dm_info", "dm_event")
        ],
    )
    @app_commands.checks.cooldown(10, 600)
    async def write_private(
        self,
        interaction: discord.Interaction,
        osoba: discord.Member,
        styl: str = "dm_staff",
        podpis: bool = True,
        jezyk: str = "pl",
        wersja: str | None = None,
        tlumacz: bool = True,
    ) -> None:
        if osoba.bot:
            await self._refuse(interaction, "Do botów nie można pisać.")
            return
        if wersja is None:
            ids = await self.settings.load("role:")
            # pick zwraca jedną wartość tylko wtedy, gdy osoba wybrała jeden język.
            spoken = pick(osoba, ids, "pl", "en")
            wersja = "translated" if spoken in LANGUAGES and spoken != jezyk else "own"
        author = discord.utils.escape_markdown(interaction.user.display_name)
        draft = Draft(
            styl,
            language=jezyk,
            both=wersja != "own",
            only_translation=wersja == "translated",
            translate=tlumacz,
            recipient=osoba,
            signature=author if podpis else "R4 / R5",
        )
        await self._open(interaction, draft)

    async def _send_private(self, interaction: discord.Interaction, draft: Draft) -> str:
        person = draft.recipient
        if not draft.outgoing:
            return "Brakuje tłumaczenia, więc nic nie wysłano."
        embeds: list[discord.Embed] = []
        for language in draft.outgoing:
            version = draft_embeds(draft, language)
            embeds += version[1:] if embeds else version
        try:
            await person.send(embeds=embeds, **self._options(draft, None))
        except discord.Forbidden:
            return (
                f"{person.mention} nie przyjmuje wiadomości prywatnych z tego serwera, "
                "więc nic nie wysłano."
            )
        # Dowództwo zawsze widzi w logach, kto pisał, także bez podpisu.
        await journal(
            self.bot,
            "✉️ Wiadomość prywatna",
            {"Tytuł": draft.headline, "Do": person.mention, "Kto": interaction.user.mention},
        )
        return f"Wysłano do {person.mention}."

    async def _refuse(self, interaction: discord.Interaction, text: str) -> None:
        await interaction.response.send_message(text, ephemeral=True)

    async def _open(self, interaction: discord.Interaction, draft: Draft) -> None:
        await interaction.response.send_modal(DraftModal(self, draft))

    async def _translated(self, draft: Draft) -> Draft:
        """Uzupełnia brakującą wersję. Po błędzie autor może wpisać ją ręcznie."""
        if not (draft.both and draft.translate) or draft.filled(draft.other):
            return draft
        try:
            title, text = await self.bot.translator.translate(
                *draft.version(draft.language), draft.other
            )
        except TranslationError as error:
            return replace(draft, problem=str(error))
        return replace(
            draft,
            **{
                f"title_{draft.other}": title[:MAX_TITLE],
                f"text_{draft.other}": shorten(text, draft.limit),
            },
        )

    async def preview(self, interaction: discord.Interaction, draft: Draft) -> None:
        """Podgląd widzi tylko autor. Po „Popraw” zmienia się ta sama wiadomość."""
        await interaction.response.defer(ephemeral=True, thinking=interaction.message is None)
        draft = await self._named(await self._translated(draft))
        embeds: list[discord.Embed] = []
        for language in draft.outgoing or draft.ready:
            version = draft_embeds(draft, language)
            embeds += version[1:] if embeds and draft.spec.banner else version
        if draft.starts_at:
            empty = {"yes": [], "maybe": [], "no": []}
            embeds.append(signup_embed(draft.starts_at, empty, draft.language))

        names = " i ".join(language.upper() for language in draft.ready)
        text = f"**Podgląd.** Widzisz go tylko Ty. Po zatwierdzeniu trafi na: **{names}**"
        places = dict(draft.places)
        targets = dict.fromkeys(f"<#{places[lang]}>" for lang in draft.ready if lang in places)
        text += f" ({', '.join(targets)})." if targets else "."
        if draft.recipient:
            text = f"**Podgląd.** Po zatwierdzeniu dostanie to prywatnie {draft.recipient.mention}."
        if draft.only_translation and draft.outgoing:
            text += f" Tylko wersja **{draft.other.upper()}**."
        if draft.spec.plain:
            text += "\nWyślę sam tekst, bez ramki."
        if draft.kind == "supplement" and len(places) == 1:
            text += (
                "\nNie znam drugiej wersji językowej tego poradnika. Możesz ją wskazać w opcji "
                "`druga_wersja`."
            )
        if not draft.outgoing:
            text += (
                f"\n⚠️ {draft.problem} Brakuje wersji {draft.other.upper()}. Kliknij **Popraw** "
                "i wpisz ją ręcznie."
            )
        elif draft.problem:
            text += (
                f"\n⚠️ {draft.problem} Kliknij **Popraw** i wpisz drugą wersję ręcznie "
                f"albo zatwierdź samą wersję {names}."
            )
        elif draft.both and draft.translate and len(draft.ready) == 2:
            text += (
                "\nTłumaczenie jest automatyczne, więc sprawdź je. Zmienisz je przez **Popraw**."
            )

        text += await self._novelties(interaction.guild, draft)

        async def confirm(click: discord.Interaction) -> str:
            return await self.publish(click, draft)

        view = ConfirmView(confirm, lambda: DraftModal(self, draft))
        if not draft.outgoing:
            view.remove_item(view.accept)
        await interaction.edit_original_response(
            content=text,
            embeds=embeds,
            attachments=banner_files(draft),
            view=view,
        )

    async def publish(self, interaction: discord.Interaction, draft: Draft) -> str:
        roles = await self.settings.load("role:")
        # Rola mogła zostać odebrana między podglądem a kliknięciem.
        if not is_officer(interaction.user, roles, self.bot.protection):
            return "Publikować mogą tylko R4, R5 i DEV."
        if draft.recipient:
            return await self._send_private(interaction, draft)
        ids = await self.settings.load("channel:")
        guild = interaction.guild
        places = dict(draft.places)
        channels = {}
        for language in draft.ready:
            if draft.places:
                number = places[language]
                channel = guild.get_channel_or_thread(number) or await guild.fetch_channel(number)
            else:
                channel = guild.get_channel(ids.get(language_key(draft.spec.channel, language), 0))
            channels[language] = channel
        if None in channels.values():
            return "Nie znam tego kanału. Właściciel musi użyć /synchronizuj-role."

        tags, note = await self._forum_tags(channels, draft)
        role = guild.get_role(roles.get(draft.spec.alert or "", 0)) if draft.notify else None
        me = guild.me or await guild.fetch_member(self.bot.user.id)
        if draft.notify and (role is None or role_problem(role, me)):
            role = None
            note += "\nBez powiadomienia, bo rola jest niedostępna."
        if role:
            # Rolę można wspomnieć tylko na czas wysyłki, żeby członkowie nie mogli nią spamować.
            await role.edit(mentionable=True, reason="Powiadomienie z komendy /dodaj")
        try:
            links = await self._send(channels, draft, interaction.user.id, role, tags)
        finally:
            if role:
                await role.edit(mentionable=False, reason="Koniec powiadomienia")
        if len(links) < len(channels):
            note += "\n⚠️ Na jeden z kanałów nie udało się wysłać wpisu."
        custom = draft.custom
        if custom and not custom.id and not await self.catalog.find_kind(custom.name_pl):
            await self.catalog.repository.save_kind(custom)
            note += "\nSzablon nowego rodzaju zmienisz przez `/poradniki rodzaj`."
        await journal(
            self.bot,
            f"📝 {draft.spec.label}",
            {
                "Tytuł": draft.headline,
                "Kto": interaction.user.mention,
                "Link": "\n".join(links),
            },
        )
        return "Opublikowano:\n" + "\n".join(links) + note

    def _options(self, draft: Draft, role: discord.Role | None) -> dict[str, object]:
        options: dict[str, object] = {
            "files": banner_files(draft),
            "allowed_mentions": discord.AllowedMentions.none(),
        }
        if role:
            options["content"] = role.mention
            options["allowed_mentions"] = discord.AllowedMentions(
                everyone=False, users=False, roles=[role]
            )
        return options

    async def _send(
        self,
        channels: dict,
        draft: Draft,
        author: int,
        role: discord.Role | None,
        tags: dict[str, list[discord.ForumTag]],
    ) -> list[str]:
        if draft.starts_at:
            items = [
                Announcement(
                    channel,
                    language,
                    draft.version(language)[0],
                    draft_embeds(draft, language),
                    self._options(draft, role),
                )
                for language, channel in channels.items()
            ]
            return await self.bot.get_cog("Events").publish(draft.starts_at, author, items)

        links: list[str] = []
        threads: dict[str, int] = {}
        for language, channel in channels.items():
            embeds, options = draft_embeds(draft, language), self._options(draft, role)
            try:
                if draft.spec.plain:
                    text = draft.version(language)[1]
                    links.append((await channel.send(text, **options)).jump_url)
                    continue
                if isinstance(channel, discord.ForumChannel):
                    created = await channel.create_thread(
                        name=draft.version(language)[0],
                        embeds=embeds,
                        applied_tags=tags[language],
                        **options,
                    )
                    links.append(created.thread.jump_url)
                    threads[language] = created.thread.id
                else:
                    links.append((await channel.send(embeds=embeds, **options)).jump_url)
            except discord.HTTPException as error:
                # Pierwszy wpis już widać, więc nie udajemy, że nic się nie stało.
                if not links:
                    raise
                log.warning("Druga wersja wpisu nie została wysłana: %s", error)
        if len(threads) == 2:
            # Dzięki temu /dodaj uzupelnienie trafi do obu wersji.
            await self.settings.save({f"guide:{threads['pl']}": threads["en"]})
        return links


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Publishing(bot))
