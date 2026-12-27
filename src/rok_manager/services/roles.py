"""Planowanie zmian ról i uprawnień kanałów. Ryzykownych uprawnień nie da się tu nadać."""

from __future__ import annotations

import re
from typing import Any

import discord

from rok_manager.services.channels import AUDIT_REASON, Change, ChangeError
from rok_manager.services.protection import Protection
from rok_manager.services.structure import RISKY_PERMISSIONS, permission_names

RISKY_MASK = discord.Permissions(**dict.fromkeys(RISKY_PERMISSIONS, True))
# Bez tych uprawnień BZW Admin straciłby dostęp do kanału, który właśnie zamyka.
SELF_ACCESS = ("view_channel", "read_message_history", "send_messages", "embed_links")
NO_CONFIG = Protection()


def _ensure_unprotected(role: discord.Role, protection: Protection) -> None:
    if protection.covers_role(role):
        raise ChangeError(f"Rola {role.name} jest chroniona. Zmienia ją tylko właściciel.")


def _parse(names: list[str] | None) -> discord.Permissions:
    """Zamienia nazwy z API na uprawnienia. Aliasy sprowadza do tej samej wartości."""
    names = names or []
    unknown = sorted(set(names) - set(discord.Permissions.VALID_FLAGS))
    if unknown:
        raise ChangeError(f"Nieznane uprawnienia: {', '.join(unknown)}.")
    return discord.Permissions(**dict.fromkeys(names, True))


def _parse_granted(names: list[str] | None, me: discord.Member) -> discord.Permissions:
    granted = _parse(names)
    if risky := permission_names(granted & RISKY_MASK):
        raise ChangeError(
            f"Ryzykowne uprawnienia nadaj ręcznie na Discordzie: {', '.join(risky)}."
        )
    if missing := permission_names(granted & ~me.guild_permissions):
        raise ChangeError(
            f"BZW Admin nie może nadać uprawnień, których sam nie ma: {', '.join(missing)}."
        )
    return granted


def _parse_colour(value: str) -> discord.Colour:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ChangeError("Kolor podaj w formacie #RRGGBB, na przykład #D4A017.")
    return discord.Colour(int(value[1:], 16))


def _clean_role_name(name: str, roles: list[discord.Role], own_id: int | None = None) -> str:
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise ChangeError("Nazwa roli musi mieć od 1 do 100 znaków.")
    for role in roles:
        if role.id != own_id and role.name.casefold() == name.casefold():
            raise ChangeError(f"Rola {name} już istnieje (ID {role.id}).")
    return name


def find_role(roles: list[discord.Role], wanted: str) -> discord.Role:
    found = [r for r in roles if str(r.id) == wanted]
    found = found or [r for r in roles if r.name.casefold() == wanted.casefold()]
    if len(found) == 1:
        return found[0]
    if found:
        raise ChangeError(f"Kilka ról o nazwie {wanted}. Podaj ID.")
    raise ChangeError(f"Nie ma roli {wanted}.")


def _yes_no(value: bool) -> str:
    return "tak" if value else "nie"


def plan_role(
    guild: discord.Guild,
    roles: list[discord.Role],
    me: discord.Member,
    name: str,
    colour: str | None = None,
    hoist: bool = False,
    mentionable: bool = False,
    permissions: list[str] | None = None,
) -> Change:
    name = _clean_role_name(name, roles)
    granted = _parse_granted(permissions, me)
    parsed = _parse_colour(colour) if colour else discord.Colour.default()
    summary = (
        f"nowa rola „{name}”, kolor: {colour or 'domyślny'}, "
        f"osobno na liście: {_yes_no(hoist)}, można wspominać: {_yes_no(mentionable)}, "
        f"uprawnienia: {', '.join(permission_names(granted)) or 'brak dodatkowych'}"
    )
    return Change(
        summary,
        lambda: guild.create_role(
            name=name,
            colour=parsed,
            hoist=hoist,
            mentionable=mentionable,
            permissions=granted,
            reason=AUDIT_REASON,
        ),
    )


def plan_role_edit(
    roles: list[discord.Role],
    me: discord.Member,
    role: str,
    name: str | None = None,
    colour: str | None = None,
    hoist: bool | None = None,
    mentionable: bool | None = None,
    add_permissions: list[str] | None = None,
    remove_permissions: list[str] | None = None,
    protection: Protection = NO_CONFIG,
) -> Change:
    target = find_role(roles, role)
    _ensure_unprotected(target, protection)
    if target.is_default() or target.managed:
        raise ChangeError(f"Roli {target.name} nie można tu edytować (systemowa lub bota).")
    if target >= me.top_role:
        raise ChangeError(f"Rola {target.name} jest na równi z rolą BZW Admin lub wyżej.")

    options: dict[str, Any] = {}
    parts = []
    if name is not None:
        options["name"] = _clean_role_name(name, roles, target.id)
        parts.append(f"nazwa: {target.name} → {options['name']}")
    if colour is not None:
        options["colour"] = _parse_colour(colour)
        parts.append(f"kolor: {target.colour} → {colour}")
    if hoist is not None:
        options["hoist"] = hoist
        parts.append(f"osobno na liście: {_yes_no(target.hoist)} → {_yes_no(hoist)}")
    if mentionable is not None:
        options["mentionable"] = mentionable
        parts.append(f"można wspominać: {_yes_no(target.mentionable)} → {_yes_no(mentionable)}")
    if add_permissions or remove_permissions:
        added = _parse_granted(add_permissions, me)
        removed = _parse(remove_permissions)
        if (added & removed).value:
            raise ChangeError("To samo uprawnienie jest dodawane i usuwane.")
        options["permissions"] = (target.permissions | added) & ~removed
        if added.value:
            parts.append(f"dodane uprawnienia: {', '.join(permission_names(added))}")
        if removed.value:
            parts.append(f"usunięte uprawnienia: {', '.join(permission_names(removed))}")
    if not options:
        raise ChangeError("Podaj co najmniej jedną zmianę roli.")

    async def apply() -> discord.Role:
        await target.edit(reason=AUDIT_REASON, **options)
        return target

    return Change(f"edycja roli „{target.name}”: {'; '.join(parts)}", apply)


def plan_channel_permissions(
    channels: list,
    roles: list[discord.Role],
    me: discord.Member,
    channel_id: str,
    role: str,
    allow: list[str] | None = None,
    deny: list[str] | None = None,
    reset: list[str] | None = None,
    protection: Protection = NO_CONFIG,
) -> Change:
    """Zmienia tylko podane uprawnienia roli na kanale, resztę nadpisań zostawia."""
    channel = next((c for c in channels if str(c.id) == channel_id), None)
    if channel is None:
        raise ChangeError(f"Na serwerze nie ma kanału o ID {channel_id}.")
    target = find_role(roles, role)
    _ensure_unprotected(target, protection)
    allowed, denied, cleared = _parse_granted(allow, me), _parse(deny), _parse(reset)
    if (allowed & denied).value or ((allowed | denied) & cleared).value:
        raise ChangeError("To samo uprawnienie podano w kilku listach.")
    if not (allowed | denied | cleared).value:
        raise ChangeError("Podaj co najmniej jedno uprawnienie: allow, deny albo reset.")

    old_allow, old_deny = channel.overwrites_for(target).pair()
    touched = ~(allowed | denied | cleared)
    overwrite = discord.PermissionOverwrite.from_pair(
        (old_allow & touched) | allowed, (old_deny & touched) | denied
    )

    parts = [
        f"{label}: {', '.join(permission_names(permissions))}"
        for label, permissions in (
            ("zezwól", allowed),
            ("zabroń", denied),
            ("wyczyść", cleared),
        )
        if permissions.value
    ]

    own = channel.overwrites_for(me)
    keep = []
    if target.is_default() or target in me.roles:
        denied_names = permission_names(denied)
        keep = [n for n in SELF_ACCESS if n in denied_names and getattr(own, n) is not True]
    if keep:
        own.update(**dict.fromkeys(keep, True))
        parts.append(f"BZW Admin zachowa: {', '.join(keep)}")

    async def apply() -> discord.abc.GuildChannel:
        if keep:
            await channel.set_permissions(me, overwrite=own, reason=AUDIT_REASON)
        await channel.set_permissions(
            target, overwrite=None if overwrite.is_empty() else overwrite, reason=AUDIT_REASON
        )
        return channel

    return Change(
        f"uprawnienia roli „{target.name}” na „{channel.name}”: {'; '.join(parts)}", apply
    )
