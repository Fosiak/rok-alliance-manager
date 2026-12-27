"""Odczyt jednego serwera przez REST API, bez połączenia Gateway."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import discord


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Stan serwera z chwili odczytu."""

    guild: discord.Guild
    channels: list[discord.abc.GuildChannel]
    roles: list[discord.Role]
    bot_id: int


class GuildReader:
    """Czyta wyłącznie serwer wskazany w konfiguracji."""

    def __init__(self, token: str, guild_id: int) -> None:
        self._token = token
        self.guild_id = guild_id
        self._client: discord.Client | None = None
        self._lock = asyncio.Lock()

    async def _connect(self) -> discord.Client:
        async with self._lock:
            if self._client is None:
                client = discord.Client(intents=discord.Intents(guilds=True))
                try:
                    await client.login(self._token)
                except Exception:
                    await client.close()
                    raise
                self._client = client
            return self._client

    async def snapshot(self) -> Snapshot:
        client = await self._connect()
        guild = await client.fetch_guild(self.guild_id)
        channels = await guild.fetch_channels()
        return Snapshot(guild, list(channels), list(guild.roles), client.user.id)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None
