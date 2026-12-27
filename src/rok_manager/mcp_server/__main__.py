"""Start serwera MCP: python -m rok_manager.mcp_server (--check sprawdza połączenie)."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import discord

from rok_manager.core.config import ConfigError, McpSettings, load_env_file
from rok_manager.core.logging_setup import setup_logging, use_utf8_output
from rok_manager.mcp_server.server import build_server
from rok_manager.services.guild_reader import GuildReader
from rok_manager.services.protection import Protection

# Claude Desktop uruchamia serwer z innego folderu, więc ścieżki liczymy od projektu.
PROJECT_DIR = Path(__file__).resolve().parents[3]


async def check(reader: GuildReader) -> int:
    """Jednorazowy odczyt do sprawdzenia tokena i dostępu."""
    try:
        snapshot = await reader.snapshot()
    except discord.DiscordException as error:
        print(f"Odczyt nieudany: {error}")
        return 1
    finally:
        await reader.close()
    print(f"Serwer: {snapshot.guild.name}")
    print(
        f"Kanały i kategorie: {len(snapshot.channels)}, role: {len(snapshot.roles)}")
    return 0


def main() -> int:
    load_env_file(PROJECT_DIR / ".env")
    try:
        settings = McpSettings.from_env(os.environ)
    except ConfigError as error:
        # W trybie MCP standardowe wyjście należy do protokołu, więc piszemy na stderr.
        print(f"Konfiguracja niekompletna: {error}", file=sys.stderr)
        return 1

    use_utf8_output()
    setup_logging(settings.log_level, sys.stderr)
    reader = GuildReader(settings.token, settings.guild_id)
    protection = Protection(settings.dev_user_id, settings.dev_role_id)
    if "--check" in sys.argv:
        return asyncio.run(check(reader))
    build_server(reader, PROJECT_DIR / "backups", protection).run(show_banner=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
