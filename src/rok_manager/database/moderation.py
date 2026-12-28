"""Historia moderacji i stan zablokowanych kanałów."""

from __future__ import annotations

import json
from dataclasses import dataclass

import aiosqlite


@dataclass(frozen=True, slots=True)
class Case:
    id: int
    user_id: int
    moderator_id: int
    action: str
    reason: str
    created_at: str
    revoked: int


class ModerationRepository:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def add(self, user_id: int, moderator_id: int, action: str, reason: str) -> int:
        cursor = await self._db.execute(
            "INSERT INTO moderation_cases (user_id, moderator_id, action, reason) "
            "VALUES (?, ?, ?, ?)",
            (user_id, moderator_id, action, reason),
        )
        await self._db.commit()
        return cursor.lastrowid

    async def history(self, user_id: int) -> list[Case]:
        async with self._db.execute(
            "SELECT id, user_id, moderator_id, action, reason, created_at, revoked "
            "FROM moderation_cases WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ) as cursor:
            return [Case(**dict(row)) for row in await cursor.fetchall()]

    async def revoke_warning(self, case_id: int) -> int | None:
        """Cofa aktywne ostrzeżenie. Zwraca ID osoby albo None, gdy nie ma czego cofać."""
        async with self._db.execute(
            "UPDATE moderation_cases SET revoked = 1 "
            "WHERE id = ? AND action = 'warn' AND revoked = 0 RETURNING user_id",
            (case_id,),
        ) as cursor:
            row = await cursor.fetchone()
        await self._db.commit()
        return row["user_id"] if row else None

    async def save_lock(self, channel_id: int, overwrites: dict[str, list[int]]) -> None:
        await self._db.execute(
            "INSERT OR REPLACE INTO channel_locks (channel_id, overwrites) VALUES (?, ?)",
            (channel_id, json.dumps(overwrites)),
        )
        await self._db.commit()

    async def load_lock(self, channel_id: int) -> dict[str, list[int]] | None:
        async with self._db.execute(
            "SELECT overwrites FROM channel_locks WHERE channel_id = ?", (channel_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return json.loads(row["overwrites"]) if row else None

    async def delete_lock(self, channel_id: int) -> None:
        await self._db.execute("DELETE FROM channel_locks WHERE channel_id = ?", (channel_id,))
        await self._db.commit()
