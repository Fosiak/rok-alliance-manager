"""Narzędzia zapisujące. Domyślnie pokazują podgląd, zmieniają dopiero przy apply=true."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import discord
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from rok_manager.services import channels as plans
from rok_manager.services.guild_reader import Snapshot

log = logging.getLogger(__name__)

WRITE = {"readOnlyHint": False, "destructiveHint": False}


def register_write_tools(mcp: FastMCP, read: Callable[[], Awaitable[Snapshot]]) -> None:
    async def run(planner: Callable[[Snapshot], plans.Change], apply: bool) -> str:
        snapshot = await read()
        try:
            change = planner(snapshot)
        except plans.ChangeError as error:
            raise ToolError(str(error)) from error
        if not apply:
            return f"PODGLĄD, nic nie zmieniono: {change.summary}"
        try:
            result = await change.apply()
        except discord.Forbidden as error:
            raise ToolError(
                "Brak uprawnień. BZW Admin potrzebuje uprawnienia Zarządzanie kanałami."
            ) from error
        except discord.HTTPException as error:
            raise ToolError(
                f"Błąd Discorda {error.status}, kod {error.code}.") from error
        log.info("Wykonano: %s (ID %s)", change.summary, result.id)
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
