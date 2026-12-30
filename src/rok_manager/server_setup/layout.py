"""Docelowa struktura serwera z docs/SERVER_PLAN.md. Zmiany układu wprowadzaj tutaj."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from rok_manager.services.self_roles import SELF_ROLES


class Access(StrEnum):
    READ = "czyta"
    COMMENT = "komentuje"
    WRITE = "pisze"


READ, COMMENT, WRITE = Access


@dataclass(frozen=True, slots=True)
class RoleSpec:
    """Rola. Gdy create=False, skrypt jej nie tworzy, a używa dopiero, gdy istnieje."""

    key: str
    name: str
    colour: int
    aliases: tuple[str, ...] = ()
    create: bool = True
    hoist: bool = False


@dataclass(frozen=True, slots=True)
class ChannelSpec:
    """Kanał. access=None oznacza dostęp taki jak w kategorii."""

    key: str
    name: str
    kind: str = "text"
    aliases: tuple[str, ...] = ()
    access: dict[str, Access] | None = None
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CategorySpec:
    """Kategoria. Klucz EVERYONE w access oznacza osoby bez żadnej roli."""

    key: str
    name: str
    access: dict[str, Access]
    channels: tuple[ChannelSpec, ...] = field(default=())
    aliases: tuple[str, ...] = ()


EVERYONE = "everyone"
BOT = "bot"
ADMIN_BOT = "admin_bot"

# Role botów tworzy Discord, więc rozpoznajemy je tylko po nazwie.
BOT_ROLES = {BOT: "BZW Bot", ADMIN_BOT: "BZW Admin"}
PROTECTED_ROLE = "DEV"

ROLES = (
    RoleSpec("r5", "R5・Leader", 0xF1C40F, hoist=True),
    RoleSpec("r4", "R4・Officer", 0xE74C3C, hoist=True),
    RoleSpec("moderator", "Moderator", 0xE67E22, create=False),
    RoleSpec("manager", "Alliance Manager", 0x1ABC9C, create=False),
    RoleSpec("guide", "Guide Creator", 0x9B59B6, create=False),
    RoleSpec("r3", "R3・Veteran", 0x3498DB, hoist=True),
    RoleSpec("r2", "R2・Member", 0x2ECC71, hoist=True),
    RoleSpec("r1", "R1・Recruit", 0x95A5A6, hoist=True),
    RoleSpec("verified", "Verified", 0x27AE60, aliases=("Członek",), hoist=True),
    # Osoba po weryfikacji, która nie wybrała jeszcze ról (bot/cogs/onboarding.py).
    RoleSpec("newcomer", "Nowy / Newcomer", 0xBDC3C7, hoist=True),
    # Role techniczne: ranga i język naraz. Nadaje je i zdejmuje bot (bot/access.py).
    RoleSpec("alliance_pl", "Alliance PL", 0),
    RoleSpec("alliance_en", "Alliance EN", 0),
    RoleSpec("diplomat", "Diplomat", 0xD35400, create=False),
    RoleSpec("ally", "Alliance Ally", 0x16A085, create=False),
    RoleSpec("guest", "Guest", 0x7F8C8D, hoist=True),
)

# Role wybierane samodzielnie, bez uprawnień i bez osobnej grupy na liście osób.
SELF_ROLE_SPECS = tuple(RoleSpec(role.key, role.name, role.colour) for role in SELF_ROLES)

# Uprawnienia zabierane roli @everyone. Zapraszać może tylko właściciel i DEV.
EVERYONE_WITHOUT = ("create_instant_invite", "mention_everyone")

RANKS = ("r1", "r2", "r3")
OFFICERS = ("r4", "r5")
STAFF = ("moderator", "manager", "guide")
FRIENDS = ("ally", "guest")


def give(access: Access, *keys: str) -> dict[str, Access]:
    return dict.fromkeys(keys, access)


MEMBERS = ("verified", *RANKS, *STAFF, *OFFICERS)
COMMUNITY = give(WRITE, *MEMBERS, *FRIENDS)
ALLIANCE_READ = give(READ, *RANKS) | give(WRITE, "manager", *OFFICERS)
ALLIANCE_WRITE = give(WRITE, *RANKS, "manager", *OFFICERS)
ACADEMY = give(COMMENT, *MEMBERS) | give(WRITE, "guide", *OFFICERS)
LEADERS = give(WRITE, *OFFICERS)
EVENTS = give(READ, *MEMBERS) | give(WRITE, "manager", *OFFICERS)

# Kanały w dwóch wersjach. Klucz wersji angielskiej ma końcówkę _en.
LOCALIZED = (
    "announcements",
    "orders",
    "events",
    "calendar",
    "gift_codes",
    "game_guides",
    "commander_guides",
)
LANGUAGE_ROLES = {"pl": ("polish", "alliance_pl"), "en": ("english", "alliance_en")}


def language_key(key: str, language: str) -> str:
    return f"{key}_en" if language == "en" and key in LOCALIZED else key


GUIDE_TAGS = (
    "Early Game",
    "City",
    "Technology",
    "Gems and VIP",
    "Resources",
    "Combat",
    "Troops",
    "Events",
    "KvK Basics",
    "KvK 1",
    "KvK 2",
    "KvK 3",
    "Season of Conquest",
    "F2P",
    "Low Spender",
    "PL",
    "EN",
)
COMMANDER_TAGS = (
    "Infantry",
    "Cavalry",
    "Archer",
    "Gathering",
    "Peacekeeping",
    "Epic",
    "Legendary",
    "Open Field",
    "Rally",
    "Garrison",
    "Early Game",
    "KvK 1",
    "KvK 2",
    "KvK 3",
    "Season of Conquest",
    "F2P",
    "Low Spender",
    "PL",
    "EN",
)



def in_languages(
    key: str,
    name: str,
    audience: str,
    kind: str = "text",
    old_name: str = "",
    tags: tuple[str, ...] = (),
) -> tuple[ChannelSpec, ChannelSpec]:
    """Para kanałów PL i EN. Rolę językową mają tylko osoby zweryfikowane."""
    channels = []
    for language, (member_role, ranked_role) in LANGUAGE_ROLES.items():
        access = {
            "news": give(READ, member_role, *FRIENDS, "diplomat") | give(WRITE, *OFFICERS),
            "members": give(READ, member_role) | give(WRITE, "manager", *OFFICERS),
            "ranked": give(READ, ranked_role) | give(WRITE, "manager", *OFFICERS),
            "academy": give(COMMENT, member_role) | give(WRITE, "guide", *OFFICERS),
        }[audience]
        old = (name, *filter(None, (old_name,))) if language == "pl" else ()
        channels.append(
            ChannelSpec(
                language_key(key, language), f"{name}-{language}", kind, old, access, tags
            )
        )
    return tuple(channels)


# Kategoria DIPLOMACY powstanie razem z rolą Diplomat.
CATEGORIES = (
    CategorySpec(
        "start",
        "📌 START HERE",
        {EVERYONE: READ},
        (
            ChannelSpec("welcome", "👋・welcome", aliases=("witaj",)),
            ChannelSpec("rules", "📜・rules", aliases=("regulamin",)),
            ChannelSpec(
                "verification",
                "✅・verification",
                aliases=("weryfikacja",),
            ),
            *in_languages("announcements", "📢・announcements", "news", old_name="ogłoszenia"),
            ChannelSpec(
                "select_roles",
                "🎭・select-roles",
                aliases=("wybór-ról",),
                access=give(READ, "newcomer", *MEMBERS),
            ),
        ),
        aliases=("🏛️ Ratusz",),
    ),
    CategorySpec(
        "community",
        "💬 COMMUNITY",
        COMMUNITY,
        (
            # Otwarty także przed weryfikacją (decyzja właściciela z 28 grudnia 2026).
            ChannelSpec(
                "general",
                "💬・general",
                aliases=("ogólny",),
                access={EVERYONE: WRITE} | COMMUNITY,
            ),
            ChannelSpec("questions", "❓・questions-and-help", aliases=("pytania-i-pomoc",)),
            ChannelSpec("screenshots", "📸・screenshots", aliases=("osiągnięcia",)),
            ChannelSpec("bot_commands", "🤖・bot-commands"),
        ),
        aliases=("🍺 Tawerna",),
    ),
    CategorySpec(
        "alliance",
        "🏰 ALLIANCE",
        ALLIANCE_WRITE,
        (
            *in_languages("orders", "📢・alliance-orders", "ranked"),
            *in_languages("events", "📅・alliance-events", "ranked"),
            ChannelSpec("alliance_chat", "💬・alliance-chat"),
            ChannelSpec("support", "🤝・support-requests"),
        ),
    ),
    CategorySpec(
        "academy",
        "📚 ROK ACADEMY",
        ACADEMY,
        (
            *in_languages("game_guides", "📖・game-guides", "academy", "forum", tags=GUIDE_TAGS),
            *in_languages(
                "commander_guides", "⚔️・commander-guides", "academy", "forum", tags=COMMANDER_TAGS
            ),
        ),
    ),
    # Do przygotowań do KvK 1 widzą ją tylko R4 i R5.
    # Potem: ALLIANCE_WRITE tutaj, a ALLIANCE_READ w kvk_requirements.
    CategorySpec(
        "kvk",
        "🌍 KINGDOM VS KINGDOM",
        # Otwarte ręcznie na serwerze dla R1-R3.
        give(WRITE, *RANKS, *OFFICERS),
        (
            ChannelSpec("kvk_requirements", "🎯・kvk-requirements"),
            ChannelSpec("war_strategy", "🗺️・war-strategy"),
        ),
    ),
    CategorySpec(
        "game_events",
        "🎁 GAME EVENTS",
        EVENTS,
        (
            *in_languages("calendar", "📅・event-calendar", "members"),
            *in_languages("gift_codes", "🎁・gift-codes", "members"),
        ),
    ),
    CategorySpec(
        "voice",
        "🔊 VOICE CHANNELS",
        COMMUNITY,
        (
            ChannelSpec("voice_general", "🔊・General", "voice", aliases=("Ogólne",)),
            ChannelSpec(
                "voice_operations", "🔊・Alliance Operations", "voice", access=ALLIANCE_WRITE
            ),
            ChannelSpec(
                "voice_officers", "🔊・R4-R5 Meeting", "voice", access=give(WRITE, *OFFICERS)
            ),
        ),
        aliases=("Kanały głosowe",),
    ),
    CategorySpec(
        "leadership",
        "🔒 ALLIANCE LEADERSHIP",
        LEADERS,
        (
            ChannelSpec("leadership_chat", "💬・leadership-chat"),
            ChannelSpec(
                "requests",
                "📝・verification-requests",
                aliases=("zgłoszenia",),
                access=give(READ, "manager", *OFFICERS),
            ),
            ChannelSpec(
                "moderation_logs",
                "📑・moderation-logs",
                access=give(READ, "moderator", *OFFICERS),
            ),
        ),
        aliases=("👑 Zamek",),
    ),
    CategorySpec(
        "development",
        "🛠️ DEVELOPMENT",
        {},  # tylko DEV i boty
        (
            ChannelSpec("bot_testing", "🧪・bot-testing"),
            ChannelSpec("bot_logs", "📑・bot-logs"),
        ),
    ),
)
