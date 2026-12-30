"""Zgłoszenia weryfikacyjne i ustawienia weryfikacji."""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass

import aiosqlite

# Po tym czasie nierozpatrzone zgłoszenie można zastąpić nowym.
PENDING_LIFETIME = "-1 day"


class VerificationError(ValueError):
    """Zgłoszenia nie można przyjąć lub rozpatrzyć. Komunikat widzi użytkownik."""


@dataclass(frozen=True, slots=True)
class Request:
    id: int
    user_id: int
    governor_id: str
    nick: str
    status: str
    languages: str = ""
    rank: str = ""  # ranga przyznana przy zatwierdzeniu


@dataclass(frozen=True, slots=True)
class VerificationSettings:
    role_id: int
    staff_channel_id: int


class VerificationRepository:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db
        self._lock = asyncio.Lock()

    async def save_settings(self, settings: VerificationSettings) -> None:
        async with self._lock:
            await self._db.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                [
                    ("verification_role_id", str(settings.role_id)),
                    ("verification_staff_channel_id", str(settings.staff_channel_id)),
                ],
            )
            await self._db.commit()

    async def load_settings(self) -> VerificationSettings | None:
        async with self._db.execute(
            "SELECT key, value FROM settings WHERE key LIKE 'verification_%'"
        ) as cursor:
            values = {row["key"]: int(row["value"]) for row in await cursor.fetchall()}
        try:
            return VerificationSettings(
                values["verification_role_id"], values["verification_staff_channel_id"]
            )
        except KeyError:
            return None

    async def save_welcome_channel(self, channel_id: int) -> None:
        async with self._lock:
            await self._db.execute(
                "INSERT INTO settings (key, value) VALUES ('welcome_channel_id', ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (str(channel_id),),
            )
            await self._db.commit()

    async def load_welcome_channel(self) -> int | None:
        async with self._db.execute(
            "SELECT value FROM settings WHERE key = 'welcome_channel_id'"
        ) as cursor:
            row = await cursor.fetchone()
        return int(row["value"]) if row else None

    async def get(self, request_id: int) -> Request | None:
        async with self._db.execute(
            "SELECT id, user_id, governor_id, nick, status, languages, rank "
            "FROM verification_requests WHERE id = ?",
            (request_id,),
        ) as cursor:
            row = await cursor.fetchone()
        return Request(**dict(row)) if row else None

    async def approved(self, user_id: int) -> Request | None:
        async with self._db.execute(
            "SELECT id, user_id, governor_id, nick, status, languages, rank "
            "FROM verification_requests WHERE user_id = ? AND status = 'approved'",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
        return Request(**dict(row)) if row else None

    async def search(self, text: str) -> list[Request]:
        """Szuka dokładnego ID gubernatora lub fragmentu nicku."""
        async with self._db.execute(
            "SELECT id, user_id, governor_id, nick, status, languages, rank "
            "FROM verification_requests WHERE status = 'approved' "
            "AND (governor_id = ? OR instr(lower(nick), lower(?))) ORDER BY nick LIMIT 15",
            (text, text),
        ) as cursor:
            return [Request(**dict(row)) for row in await cursor.fetchall()]

    async def approved_users(self) -> list[int]:
        async with self._db.execute(
            "SELECT DISTINCT user_id FROM verification_requests WHERE status = 'approved'"
        ) as cursor:
            return [row["user_id"] for row in await cursor.fetchall()]

    async def ensure_governor_free(self, governor_id: str, user_id: int) -> None:
        async with self._db.execute(
            "SELECT 1 FROM verification_requests "
            "WHERE governor_id = ? AND status = 'approved' AND user_id != ?",
            (governor_id, user_id),
        ) as cursor:
            if await cursor.fetchone():
                raise VerificationError(
                    "To ID gubernatora jest już przypisane do innej osoby. / "
                    "This governor ID already belongs to another member."
                )

    async def create(
        self, user_id: int, governor_id: str, nick: str, languages: str = ""
    ) -> Request:
        async with self._lock:
            await self.ensure_governor_free(governor_id, user_id)
            try:
                await self._db.execute(
                    "UPDATE verification_requests SET status = 'expired' "
                    "WHERE user_id = ? AND status = 'pending' "
                    "AND created_at < datetime('now', ?)",
                    (user_id, PENDING_LIFETIME),
                )
                cursor = await self._db.execute(
                    "INSERT INTO verification_requests (user_id, governor_id, nick, languages) "
                    "VALUES (?, ?, ?, ?)",
                    (user_id, governor_id, nick, languages),
                )
                await self._db.commit()
            except sqlite3.IntegrityError:
                await self._db.rollback()
                raise VerificationError(
                    "Twoje zgłoszenie już czeka na decyzję. / Your request is already pending."
                ) from None
        return Request(cursor.lastrowid, user_id, governor_id, nick, "pending", languages)

    async def decide(
        self, request_id: int, approved: bool, decided_by: int, rank: str = ""
    ) -> Request:
        """Rozstrzyga zgłoszenie tylko raz, nawet gdy kliknie kilka osób."""
        async with self._lock:
            request = await self.get(request_id)
            if request is None or request.status != "pending":
                raise VerificationError("To zgłoszenie jest już rozpatrzone lub nieaktualne.")
            if approved:
                await self.ensure_governor_free(request.governor_id, request.user_id)
                await self._db.execute(
                    "UPDATE verification_requests SET status = 'replaced' "
                    "WHERE user_id = ? AND status = 'approved'",
                    (request.user_id,),
                )
            await self._db.execute(
                "UPDATE verification_requests SET status = ?, decided_by = ?, rank = ?, "
                "decided_at = CURRENT_TIMESTAMP WHERE id = ?",
                ("approved" if approved else "rejected", decided_by, rank, request_id),
            )
            await self._db.commit()
        return request

    async def cancel(self, request_id: int) -> None:
        """Wycofuje zgłoszenie, którego nie udało się przekazać administracji."""
        async with self._lock:
            await self._db.execute(
                "UPDATE verification_requests SET status = 'cancelled' "
                "WHERE id = ? AND status = 'pending'",
                (request_id,),
            )
            await self._db.commit()
