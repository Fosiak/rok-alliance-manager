"""Wspólne sprawdzanie, czy bot może nadać rolę i czy ktoś należy do zarządu."""

from __future__ import annotations

import discord

from rok_manager.services.protection import Protection
from rok_manager.services.structure import RISKY_PERMISSIONS, permission_names

RANK_KEYS = ("r1", "r2", "r3")
OFFICER_KEYS = ("r4", "r5")


def role_problem(role: discord.Role, me: discord.Member) -> str | None:
    """Zwraca powód, dla którego bot nie może bezpiecznie nadawać tej roli."""
    if role.is_default() or role.managed:
        return "Wybierz zwykłą rolę, nie @everyone ani rolę bota."
    if risky := sorted(RISKY_PERMISSIONS.intersection(permission_names(role.permissions))):
        return f"Ta rola ma ryzykowne uprawnienia: {', '.join(risky)}."
    if not me.guild_permissions.manage_roles:
        return "BZW Bot potrzebuje uprawnienia Zarządzanie rolami."
    if role >= me.top_role:
        return f"Przeciągnij rolę BZW Bot nad rolę {role.name}."
    return None


def is_officer(member: discord.Member, role_ids: dict[str, int], protection: Protection) -> bool:
    """R4, R5, właściciel i DEV."""
    officers = {role_ids[key] for key in OFFICER_KEYS if key in role_ids}
    return protection.covers_member(member) or any(role.id in officers for role in member.roles)
