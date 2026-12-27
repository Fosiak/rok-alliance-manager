"""Wczytywanie i walidacja konfiguracji ze zmiennych środowiskowych."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from dotenv import find_dotenv, load_dotenv

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(ValueError):
    """Brakująca lub niepoprawna konfiguracja. Komunikat nigdy nie zawiera wartości sekretów."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


def load_env_file() -> bool:
    """Wczytuje .env z bieżącego folderu lub wyżej. Zwraca True, gdy plik znaleziono."""
    path = find_dotenv(usecwd=True)
    load_dotenv(path)
    return bool(path)


@dataclass(frozen=True, slots=True)
class BotSettings:
    """Ustawienia bota. Token jest pominięty w repr, aby nie trafił do logów."""

    token: str = field(repr=False)
    guild_id: int
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> BotSettings:
        """Tworzy ustawienia albo zgłasza wszystkie znalezione problemy naraz."""
        problems: list[str] = []

        token = env.get("DISCORD_BOT_TOKEN", "").strip()
        if not token:
            problems.append("Brak DISCORD_BOT_TOKEN")

        raw_guild_id = env.get("DISCORD_GUILD_ID", "").strip()
        guild_id = 0
        if not raw_guild_id:
            problems.append("Brak DISCORD_GUILD_ID")
        elif raw_guild_id.isascii() and raw_guild_id.isdigit() and int(raw_guild_id) > 0:
            guild_id = int(raw_guild_id)
        else:
            problems.append("DISCORD_GUILD_ID musi być dodatnią liczbą")

        log_level = env.get("LOG_LEVEL", "").strip().upper() or "INFO"
        if log_level not in LOG_LEVELS:
            problems.append(f"LOG_LEVEL musi mieć jedną z wartości: {', '.join(LOG_LEVELS)}")

        if problems:
            raise ConfigError(problems)
        return cls(token=token, guild_id=guild_id, log_level=log_level)
