"""Zamiana obiektów Discorda na proste słowniki i analiza uprawnień."""

from __future__ import annotations

from typing import Any

import discord

RISKY_PERMISSIONS = frozenset(
    {
        "administrator",
        "manage_guild",
        "manage_roles",
        "manage_channels",
        "manage_webhooks",
        "manage_messages",
        "ban_members",
        "kick_members",
        "mention_everyone",
    }
)


def permission_names(permissions: discord.Permissions) -> list[str]:
    """Nazwy z API Discorda. discord.py podaje view_channel pod starą nazwą read_messages."""
    names = (name for name, enabled in permissions if enabled)
    return sorted("view_channel" if name == "read_messages" else name for name in names)


def describe_role(role: discord.Role) -> dict[str, Any]:
    return {
        "id": str(role.id),
        "name": role.name,
        "position": role.position,
        "color": str(role.colour),
        "hoist": role.hoist,
        "mentionable": role.mentionable,
        "managed": role.managed,
        "permissions": permission_names(role.permissions),
    }


def describe_roles(roles: list[discord.Role]) -> list[dict[str, Any]]:
    """Role od najwyższej do najniższej."""
    return [describe_role(role) for role in sorted(roles, reverse=True)]


def _describe_overwrites(channel: discord.abc.GuildChannel) -> list[dict[str, Any]]:
    result = []
    for target, overwrite in channel.overwrites.items():
        allow, deny = overwrite.pair()
        is_role = isinstance(target, discord.Role) or getattr(
            target, "type", None) is discord.Role
        result.append(
            {
                "type": "role" if is_role else "member",
                "id": str(target.id),
                "name": getattr(target, "name", None),
                "allow": permission_names(allow),
                "deny": permission_names(deny),
            }
        )
    return result


def describe_channel(channel: discord.abc.GuildChannel) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": str(channel.id),
        "name": channel.name,
        "type": str(channel.type),
        "position": channel.position,
        "overwrites": _describe_overwrites(channel),
    }
    if topic := getattr(channel, "topic", None):
        data["topic"] = topic
    if isinstance(channel, discord.ForumChannel):
        data["tags"] = [tag.name for tag in channel.available_tags]
    return data


def describe_channels(channels: list[discord.abc.GuildChannel]) -> dict[str, Any]:
    """Kategorie z kanałami oraz kanały bez kategorii, w kolejności z serwera."""
    ordered = sorted(channels, key=lambda c: (c.position, c.id))
    categories = {
        c.id: {**describe_channel(c), "channels": []}
        for c in ordered
        if isinstance(c, discord.CategoryChannel)
    }
    uncategorized = []
    for channel in ordered:
        if isinstance(channel, discord.CategoryChannel):
            continue
        parent = categories.get(channel.category_id)
        (parent["channels"] if parent else uncategorized).append(
            describe_channel(channel))
    return {"categories": list(categories.values()), "uncategorized": uncategorized}


def audit_permissions(
    guild_id: int, roles: list[discord.Role], channels: list[discord.abc.GuildChannel]
) -> list[str]:
    """Lista ryzykownych ustawień. Rola @everyone ma to samo ID co serwer."""
    warnings = []
    for role in sorted(roles, reverse=True):
        risky = sorted(RISKY_PERMISSIONS.intersection(
            permission_names(role.permissions)))
        if risky:
            warnings.append(f"Rola {role.name}: {', '.join(risky)}")
    for channel in channels:
        for entry in _describe_overwrites(channel):
            risky = sorted(RISKY_PERMISSIONS.intersection(entry["allow"]))
            if entry["id"] == str(guild_id) and risky:
                warnings.append(
                    f"Kanał {channel.name} daje @everyone: {', '.join(risky)}")
    return warnings
