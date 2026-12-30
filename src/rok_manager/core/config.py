"""Wczytywanie i walidacja konfiguracji ze zmiennych środowiskowych."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Self

from dotenv import find_dotenv, load_dotenv

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(ValueError):
    """Brakująca lub niepoprawna konfiguracja. Komunikat nigdy nie zawiera wartości sekretów."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


def load_env_file(path: Path | None = None) -> bool:
    """Wczytuje wskazany plik albo .env z bieżącego folderu lub wyżej. True, gdy go znaleziono."""
    found = str(path) if path else find_dotenv(usecwd=True)
    return load_dotenv(found) if found else False


@dataclass(frozen=True, slots=True)
class Settings:
    """Wspólne ustawienia. Token jest pominięty w repr, aby nie trafił do logów."""

    TOKEN_KEY: ClassVar[str]

    token: str = field(repr=False)
    guild_id: int
    log_level: str = "INFO"
    dev_user_id: int | None = None
    dev_role_id: int | None = None
    deepl_key: str = field(default="", repr=False)
    renewal_days: int = 0  # co ile dni przypominać o odnowieniu hostingu, 0 = wcale

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Self:
        """Tworzy ustawienia albo zgłasza wszystkie znalezione problemy naraz."""
        problems: list[str] = []

        token = env.get(cls.TOKEN_KEY, "").strip()
        if not token:
            problems.append(f"Brak {cls.TOKEN_KEY}")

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
            problems.append(
                f"LOG_LEVEL musi mieć jedną z wartości: {', '.join(LOG_LEVELS)}")

        dev_ids: dict[str, int | None] = {}
        for key in ("DEV_USER_ID", "DEV_ROLE_ID"):
            raw = env.get(key, "").strip()
            if raw and not (raw.isascii() and raw.isdigit()):
                problems.append(f"{key} musi być liczbą albo pozostać puste")
            else:
                dev_ids[key.lower()] = int(raw) if raw else None

        renewal_days = env.get("RENEWAL_REMINDER_DAYS", "").strip() or "0"
        if not (renewal_days.isascii() and renewal_days.isdigit()):
            problems.append("RENEWAL_REMINDER_DAYS musi być liczbą albo pozostać puste")

        if problems:
            raise ConfigError(problems)
        return cls(
            token=token,
            guild_id=guild_id,
            log_level=log_level,
            renewal_days=int(renewal_days),
            deepl_key=env.get("DEEPL_API_KEY", "").strip(),
            **dev_ids,
        )


class BotSettings(Settings):
    """Ustawienia bota."""

    __slots__ = ()
    TOKEN_KEY = "DISCORD_BOT_TOKEN"  # noqa: S105


class McpSettings(Settings):
    """Ustawienia lokalnego serwera MCP (aplikacja BZW Admin)."""

    __slots__ = ()
    TOKEN_KEY = "DISCORD_MCP_TOKEN"  # noqa: S105
