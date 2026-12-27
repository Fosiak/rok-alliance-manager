"""Uruchomienie bota: python -m rok_manager.bot."""

from __future__ import annotations

import logging
import os
import sys

import discord

from rok_manager.bot.client import AllianceBot, StartupError
from rok_manager.core.config import BotSettings, ConfigError, load_env_file
from rok_manager.core.logging_setup import setup_logging, use_utf8_output

log = logging.getLogger("rok_manager.bot")


def main() -> int:
    """Startuje bota i działa do Ctrl+C. Zwraca 1, gdy start się nie powiódł."""
    use_utf8_output()
    load_env_file()

    try:
        settings = BotSettings.from_env(os.environ)
    except ConfigError as error:
        print("Konfiguracja niekompletna:")
        for problem in error.problems:
            print(f"  - {problem}")
        return 1

    setup_logging(settings.log_level)
    try:
        AllianceBot(settings).run(settings.token, log_handler=None)
    except discord.LoginFailure:
        log.error("Discord odrzucił token. Sprawdź DISCORD_BOT_TOKEN w .env.")
        return 1
    except StartupError as error:
        log.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
