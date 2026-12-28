"""Role, które każdy zweryfikowany może wybrać sam. Nie dają żadnych uprawnień."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SelfRole:
    key: str
    name: str
    emoji: str
    colour: int


@dataclass(frozen=True, slots=True)
class SelfRoleGroup:
    key: str
    placeholder: str
    roles: tuple[SelfRole, ...]


SELF_ROLE_GROUPS = (
    SelfRoleGroup(
        "units",
        "⚔️ Typ jednostek / Troop type",
        (
            SelfRole("infantry", "Infantry", "🛡️", 0x3B82F6),
            SelfRole("cavalry", "Cavalry", "🐎", 0xEF4444),
            SelfRole("archer", "Archer", "🏹", 0x22C55E),
            SelfRole("mixed", "Mixed", "⚔️", 0xA855F7),
            SelfRole("gatherer", "Gatherer", "🌾", 0xEAB308),
        ),
    ),
    SelfRoleGroup(
        "alerts",
        "🔔 Powiadomienia / Notifications",
        (
            SelfRole("alert_events", "Alliance Events", "📅", 0xF97316),
            SelfRole("alert_forts", "Barbarian Forts", "🏯", 0xB45309),
            SelfRole("alert_kvk", "KvK Alerts", "🔥", 0xDC2626),
            SelfRole("alert_codes", "Gift Codes", "🎁", 0xEC4899),
            SelfRole("alert_game", "Game Events", "🏆", 0x14B8A6),
            SelfRole("alert_guides", "Guide Updates", "📚", 0x6366F1),
        ),
    ),
    SelfRoleGroup(
        "languages",
        "🌍 Język / Language",
        (
            SelfRole("polish", "Polish", "🇵🇱", 0xF43F5E),
            SelfRole("english", "English", "🇬🇧", 0x0EA5E9),
        ),
    ),
)
SELF_ROLES = tuple(role for group in SELF_ROLE_GROUPS for role in group.roles)
