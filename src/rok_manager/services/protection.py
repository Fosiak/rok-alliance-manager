"""Ochrona właściciela i roli DEV w komendach bota oraz narzędziach MCP."""

from __future__ import annotations

from dataclasses import dataclass

import discord


@dataclass(frozen=True, slots=True)
class Protection:
    """ID z konfiguracji. Administratorzy są chronieni także bez niej."""

    dev_user_id: int | None = None
    dev_role_id: int | None = None

    def covers_role(self, role: discord.Role) -> bool:
        return role.id == self.dev_role_id or role.permissions.administrator

    def covers_member(self, member: discord.Member) -> bool:
        if member.id in (self.dev_user_id, member.guild.owner_id):
            return True
        return any(self.covers_role(role) for role in member.roles)
