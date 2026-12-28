"""python -m rok_manager.server_setup [--content] [--apply]. Bez --apply tylko podgląd.

Domyślnie wdraża układ kanałów i ról, a z --content stałe embedy.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

import discord

from rok_manager.core.config import ConfigError, McpSettings, load_env_file
from rok_manager.core.logging_setup import setup_logging, use_utf8_output
from rok_manager.server_setup.planner import IdStore, Planner, SetupError
from rok_manager.server_setup.publisher import find_missing, plan_posts
from rok_manager.services.backup import write_backup
from rok_manager.services.guild_reader import GuildReader

PROJECT_DIR = Path(__file__).resolve().parents[3]
BANNERS = PROJECT_DIR / "assets" / "banners"
OPTIONS = {"--apply", "--content"}
log = logging.getLogger("rok_manager.server_setup")


async def run(
    reader: GuildReader, project_dir: Path, apply: bool, content: bool = False
) -> int:
    try:
        snapshot = await reader.snapshot()
        store = IdStore(project_dir / "data" / "server_layout.json")
        planner = None
        if content:
            missing = await find_missing(snapshot.channels, store)
            plan = plan_posts(snapshot.channels, store, BANNERS, missing)
        else:
            me = await snapshot.guild.fetch_member(snapshot.bot_id)
            planner = Planner(snapshot, me, store)
            plan = planner.build()

        print(f"Serwer: {snapshot.guild.name}. Zmian: {len(plan.steps)}, usunięć: 0.")
        for number, step in enumerate(plan.steps, start=1):
            print(f"{number:>3}. {step.summary}")
        for note in plan.notes:
            print(f"  ! {note}")
        if not apply:
            print("PODGLĄD, nic nie zmieniono.")
            return 0

        if planner:
            print(f"Kopia: {write_backup(project_dir / 'backups', snapshot)}")
            planner.remember_known()
        for number, step in enumerate(plan.steps, start=1):
            await step.apply()
            log.info("Wykonano %s/%s: %s", number, len(plan.steps), step.summary)
        print("Gotowe.")
        return 0
    except SetupError as error:
        print(f"Przerwano: {error}")
    except discord.HTTPException as error:
        print(f"Przerwano, błąd Discorda {error.status}, kod {error.code}: {error.text}")
        print("Po usunięciu przyczyny uruchom polecenie ponownie, dokończy brakujące zmiany.")
    finally:
        await reader.close()
    return 1


def main() -> int:
    use_utf8_output()
    load_env_file(PROJECT_DIR / ".env")
    options = set(sys.argv[1:])
    unknown = options - OPTIONS
    if unknown:
        print(f"Nieznane opcje: {', '.join(sorted(unknown))}. Dozwolone: --content, --apply.")
        return 1
    try:
        settings = McpSettings.from_env(os.environ)
    except ConfigError as error:
        print(f"Konfiguracja niekompletna: {error}")
        return 1
    setup_logging(settings.log_level)
    logging.getLogger("discord").setLevel(logging.WARNING)
    reader = GuildReader(settings.token, settings.guild_id)
    return asyncio.run(
        run(reader, PROJECT_DIR, "--apply" in options, "--content" in options)
    )


if __name__ == "__main__":
    sys.exit(main())
