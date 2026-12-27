"""Narzędzia zapisujące. Domyślnie pokazują podgląd, zmieniają dopiero przy apply=true."""

from __future__ import annotations

import inspect
import logging
from collections.abc import Awaitable, Callable

import discord
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from rok_manager.services import channels as plans
from rok_manager.services import messages, roles
from rok_manager.services.guild_reader import Snapshot
from rok_manager.services.protection import Protection

log = logging.getLogger(__name__)

WRITE = {"readOnlyHint": False, "destructiveHint": False}
MISSING_ACCESS = (
    "Brak uprawnień. Sprawdź, czy BZW Admin widzi ten kanał i ma uprawnienia: Zarządzanie "
    "kanałami, Zarządzanie rolami, Wysyłanie wiadomości, Umieszczanie linków, a jego rola "
    "jest wyżej niż zmieniana."
)
Planner = Callable[[Snapshot], plans.Change | Awaitable[plans.Change]]


def register_write_tools(
    mcp: FastMCP, read: Callable[[], Awaitable[Snapshot]], protection: Protection
) -> None:
    async def run(planner: Planner, apply: bool) -> str:
        snapshot = await read()
        try:
            change = planner(snapshot)
            if inspect.isawaitable(change):
                change = await change
            if not apply:
                return f"PODGLĄD, nic nie zmieniono: {change.summary}"
            result = await change.apply()
        except plans.ChangeError as error:
            raise ToolError(str(error)) from error
        except discord.Forbidden as error:
            raise ToolError(MISSING_ACCESS) from error
        except discord.HTTPException as error:
            raise ToolError(
                f"Błąd Discorda {error.status}, kod {error.code}.") from error
        log.info("Wykonano: %s (ID %s)", change.summary.partition("\n")[0], result.id)
        return f"Wykonano: {change.summary} (ID {result.id})"

    @mcp.tool(annotations=WRITE)
    async def create_category(name: str, apply: bool = False) -> str:
        """Nowa kategoria. Najpierw wywołaj z apply=false i pokaż podgląd użytkownikowi."""
        return await run(lambda s: plans.plan_category(s.guild, s.channels, name), apply)

    @mcp.tool(annotations=WRITE)
    async def create_channel(
        name: str,
        kind: str = "text",
        category: str | None = None,
        topic: str | None = None,
        apply: bool = False,
    ) -> str:
        """Nowy kanał (kind: text, voice, forum). Najpierw podgląd z apply=false."""
        return await run(
            lambda s: plans.plan_channel(
                s.guild, s.channels, name, kind, category, topic), apply
        )

    @mcp.tool(annotations=WRITE)
    async def edit_channel(
        channel_id: str,
        name: str | None = None,
        topic: str | None = None,
        category: str | None = None,
        apply: bool = False,
    ) -> str:
        """Zmienia nazwę, temat lub kategorię kanału. Najpierw podgląd z apply=false."""
        return await run(
            lambda s: plans.plan_edit(
                s.channels, channel_id, name, topic, category), apply
        )

    @mcp.tool(annotations=WRITE)
    async def create_role(
        name: str,
        colour: str | None = None,
        hoist: bool = False,
        mentionable: bool = False,
        permissions: list[str] | None = None,
        apply: bool = False,
    ) -> str:
        """Nowa rola (colour: #RRGGBB, permissions: nazwy z API). Najpierw podgląd."""

        async def plan(s: Snapshot) -> plans.Change:
            me = await s.guild.fetch_member(s.bot_id)
            return roles.plan_role(
                s.guild, s.roles, me, name, colour, hoist, mentionable, permissions
            )

        return await run(plan, apply)

    @mcp.tool(annotations=WRITE)
    async def edit_role(
        role: str,
        name: str | None = None,
        colour: str | None = None,
        hoist: bool | None = None,
        mentionable: bool | None = None,
        add_permissions: list[str] | None = None,
        remove_permissions: list[str] | None = None,
        apply: bool = False,
    ) -> str:
        """Zmienia rolę (role: nazwa lub ID). Najpierw podgląd z apply=false."""

        async def plan(s: Snapshot) -> plans.Change:
            me = await s.guild.fetch_member(s.bot_id)
            return roles.plan_role_edit(
                s.roles,
                me,
                role,
                name,
                colour,
                hoist,
                mentionable,
                add_permissions,
                remove_permissions,
                protection,
            )

        return await run(plan, apply)

    @mcp.tool(annotations=WRITE)
    async def set_channel_permissions(
        channel_id: str,
        role: str,
        allow: list[str] | None = None,
        deny: list[str] | None = None,
        reset: list[str] | None = None,
        apply: bool = False,
    ) -> str:
        """Uprawnienia roli na kanale lub kategorii. Najpierw podgląd z apply=false.

        Zmienia tylko podane uprawnienia. reset przywraca ustawienie neutralne.
        """

        async def plan(s: Snapshot) -> plans.Change:
            me = await s.guild.fetch_member(s.bot_id)
            return roles.plan_channel_permissions(
                s.channels, s.roles, me, channel_id, role, allow, deny, reset, protection
            )

        return await run(plan, apply)

    @mcp.tool(annotations=WRITE)
    async def send_message(channel_id: str, content: str, apply: bool = False) -> str:
        """Wysyła wiadomość na kanał tekstowy. Najpierw podgląd z apply=false."""
        return await run(lambda s: messages.plan_message(s.channels, channel_id, content), apply)

    @mcp.tool(annotations=WRITE)
    async def send_embed(
        channel_id: str,
        title: str,
        description: str,
        style: str = "gold",
        apply: bool = False,
    ) -> str:
        """Wysyła embed (style: gold, info, war). Najpierw podgląd z apply=false."""
        return await run(
            lambda s: messages.plan_embed(s.channels, channel_id, title, description, style),
            apply,
        )

    @mcp.tool(annotations=WRITE)
    async def edit_message(
        channel_id: str,
        message_id: str,
        content: str | None = None,
        title: str | None = None,
        description: str | None = None,
        style: str | None = None,
        apply: bool = False,
    ) -> str:
        """Edytuje wiadomość lub embed wysłany przez BZW Admin. Najpierw podgląd."""
        return await run(
            lambda s: messages.plan_message_edit(
                s.channels, s.bot_id, channel_id, message_id, content, title, description, style
            ),
            apply,
        )
