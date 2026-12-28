"""Role, od których zależy widoczność kanałów PL i EN.

Discord sumuje uprawnienia ról, więc nie potrafi wymagać rangi i języka naraz.
Dlatego osoby z rangą dostają dodatkową rolę techniczną: Alliance PL lub Alliance EN.
"""

from __future__ import annotations

import logging

import discord

from rok_manager.bot.role_safety import OFFICER_KEYS, RANK_KEYS, role_problem

log = logging.getLogger(__name__)
LANGUAGES = {"polish": "alliance_pl", "english": "alliance_en"}


def access_changes(owned: set[int], ids: dict[str, int]) -> tuple[set[str], set[str]]:
    """Zwraca klucze ról do dodania i zdjęcia."""

    def has(*keys: str) -> bool:
        return any(ids.get(key) in owned for key in keys)

    ranked = has(*RANK_KEYS, *OFFICER_KEYS)
    wanted: set[str] = set()
    if ranked or has("verified"):
        # Bez wybranego języka widać obie wersje.
        wanted = {key for key in LANGUAGES if has(key)} or set(LANGUAGES)
        if ranked:
            wanted |= {LANGUAGES[key] for key in wanted}
    managed = {*LANGUAGES, *LANGUAGES.values()}
    current = {key for key in managed if has(key)}
    return wanted - current, current - wanted


async def sync_access(
    guild: discord.Guild, me: discord.Member, user_id: int, ids: dict[str, int]
) -> None:
    """Pobiera aktualne role osoby i poprawia tylko role języka."""
    try:
        member = await guild.fetch_member(user_id)
        add, remove = access_changes({role.id for role in member.roles}, ids)
        for keys, change in ((add, member.add_roles), (remove, member.remove_roles)):
            roles = [guild.get_role(ids.get(key, 0)) for key in sorted(keys)]
            usable = [role for role in roles if role and role_problem(role, me) is None]
            if len(usable) != len(roles):
                log.error("Brakuje ról języka. Użyj /synchronizuj-role.")
            if usable:
                await change(*usable, reason="Dostęp do kanałów PL i EN")
    except discord.NotFound:
        return
    except discord.HTTPException as error:
        log.warning("Nie udało się zmienić ról języka: %s", error)
