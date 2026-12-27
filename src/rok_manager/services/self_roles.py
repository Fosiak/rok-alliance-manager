"""Role, które każdy zweryfikowany może wybrać sam. Nie dają żadnych uprawnień."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SelfRole:
    key: str
    name: str
    emoji: str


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
            SelfRole("infantry", "Infantry", "🛡️"),
            SelfRole("cavalry", "Cavalry", "🐎"),
            SelfRole("archer", "Archer", "🏹"),
            SelfRole("mixed", "Mixed", "⚔️"),
            SelfRole("gatherer", "Gatherer", "🌾"),
        ),
    ),
    SelfRoleGroup(
        "alerts",
        "🔔 Powiadomienia / Notifications",
        (
            SelfRole("alert_events", "Alliance Events", "📅"),
            SelfRole("alert_forts", "Barbarian Forts", "🏯"),
            SelfRole("alert_kvk", "KvK Alerts", "🔥"),
            SelfRole("alert_codes", "Gift Codes", "🎁"),
            SelfRole("alert_game", "Game Events", "🏆"),
            SelfRole("alert_guides", "Guide Updates", "📚"),
        ),
    ),
    SelfRoleGroup(
        "languages",
        "🌍 Język / Language",
        (
            SelfRole("polish", "Polish", "🇵🇱"),
            SelfRole("english", "English", "🇬🇧"),
        ),
    ),
)
SELF_ROLES = tuple(role for group in SELF_ROLE_GROUPS for role in group.roles)
