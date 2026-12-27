"""Ustawienia bota zapisane jako klucz i liczba (ID ról i kanałów)."""

from __future__ import annotations

import aiosqlite


class SettingsRepository:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def save(self, values: dict[str, int]) -> None:
        await self._db.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            [(key, str(value)) for key, value in values.items()],
        )
        await self._db.commit()

    async def load(self, prefix: str) -> dict[str, int]:
        """Zwraca ustawienia o danym początku klucza, bez tego początku."""
        async with self._db.execute(
            "SELECT key, value FROM settings WHERE substr(key, 1, ?) = ?", (len(prefix), prefix)
        ) as cursor:
            rows = await cursor.fetchall()
        return {row["key"][len(prefix) :]: int(row["value"]) for row in rows}
