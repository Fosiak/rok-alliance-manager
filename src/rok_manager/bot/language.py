"""Wybór języka prywatnych odpowiedzi na podstawie ról Polish i English."""

from __future__ import annotations

import discord


def pick(member: discord.Member, role_ids: dict[str, int], polish: str, english: str) -> str:
    """Jeden wybrany język daje jedną wersję. Brak wyboru lub oba języki dają obie."""
    owned = {role.id for role in member.roles}
    has_polish = role_ids.get("polish") in owned
    has_english = role_ids.get("english") in owned
    if has_polish == has_english:
        return f"{polish} / {english}"
    return polish if has_polish else english
