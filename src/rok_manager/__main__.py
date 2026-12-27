"""Sprawdzenie środowiska: python -m rok_manager."""

from __future__ import annotations

import os
import platform
import sys

import discord
from dotenv import find_dotenv, load_dotenv

from rok_manager import __version__
from rok_manager.core.config import BotSettings, ConfigError


def main() -> int:
    """Wypisuje stan środowiska. Zwraca 0, gdy konfiguracja jest kompletna, inaczej 1."""
    # Konsola Windows może używać strony kodowej bez polskich znaków.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    env_file = find_dotenv(usecwd=True)
    load_dotenv(env_file)

    print(f"RoK Alliance Manager {__version__}")
    print(f"Python {platform.python_version()}, discord.py {discord.__version__}")
    print(f"Plik .env: {'znaleziony' if env_file else 'brak'}")

    try:
        BotSettings.from_env(os.environ)
    except ConfigError as error:
        print("Konfiguracja niekompletna:")
        for problem in error.problems:
            print(f"  - {problem}")
        return 1

    print("Konfiguracja kompletna")
    return 0


if __name__ == "__main__":
    sys.exit(main())
