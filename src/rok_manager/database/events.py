"""Wydarzenia sojuszu i zapisy."""

from __future__ import annotations

from dataclasses import dataclass

import aiosqlite

ANSWERS = ("yes", "maybe", "no")
SELECT_EVENTS = (
    "SELECT id, title, starts_at, status FROM events WHERE "
)


@dataclass(frozen=True, slots=True)
class Event:
    id: int
    title: str
    starts_at: int
    status: str


@dataclass(frozen=True, slots=True)
class EventMessage:
    """Ogłoszenie wydarzenia na jednym z kanałów językowych."""

    message_id: int
    channel_id: int
    language: str
    title: str


class EventRepository:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def _write(self, sql: str, *values: object) -> int:
        cursor = await self._db.execute(sql, values)
        await self._db.commit()
        return cursor.lastrowid

    async def create(self, title: str, starts_at: int, channel_id: int, author: int) -> int:
        return await self._write(
            "INSERT INTO events (title, starts_at, channel_id, created_by) VALUES (?, ?, ?, ?)",
            title,
            starts_at,
            channel_id,
            author,
        )

    async def add_message(self, event_id: int, message: EventMessage) -> None:
        await self._write(
            "INSERT INTO event_messages (message_id, event_id, channel_id, language, title) "
            "VALUES (?, ?, ?, ?, ?)",
            message.message_id,
            event_id,
            message.channel_id,
            message.language,
            message.title,
        )

    async def messages(self, event_id: int) -> list[EventMessage]:
        async with self._db.execute(
            "SELECT message_id, channel_id, language, title FROM event_messages "
            "WHERE event_id = ? ORDER BY rowid",
            (event_id,),
        ) as cursor:
            return [EventMessage(**dict(row)) for row in await cursor.fetchall()]

    async def set_status(self, event_id: int, status: str) -> None:
        await self._write("UPDATE events SET status = ? WHERE id = ?", status, event_id)

    async def get(self, event_id: int) -> Event | None:
        rows = await self._events("id = ?", event_id)
        return rows[0] if rows else None

    async def due(self, now: int, lead: int) -> list[Event]:
        """Otwarte wydarzenia, które zaczną się w ciągu lead sekund."""
        return await self._events(
            "status = 'open' AND reminded = 0 AND starts_at > ? AND starts_at <= ?",
            now,
            now + lead,
        )

    async def mark_reminded(self, event_id: int) -> None:
        await self._write("UPDATE events SET reminded = 1 WHERE id = ?", event_id)

    async def rename_message(self, message_id: int, title: str) -> None:
        """Przypomnienie użyje poprawionego tytułu."""
        await self._write(
            "UPDATE event_messages SET title = ? WHERE message_id = ?", title, message_id
        )

    async def is_open(self, message_id: int) -> bool:
        async with self._db.execute(
            "SELECT 1 FROM event_messages JOIN events ON events.id = event_id "
            "WHERE event_messages.message_id = ? AND status = 'open' AND starts_at > unixepoch()",
            (message_id,),
        ) as cursor:
            return await cursor.fetchone() is not None

    async def answer(self, event_id: int, user_id: int, answer: str, channel_id: int) -> None:
        await self._write(
            "INSERT INTO event_signups (event_id, user_id, answer, channel_id) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (event_id, user_id) DO UPDATE "
            "SET answer = excluded.answer, channel_id = excluded.channel_id",
            event_id,
            user_id,
            answer,
            channel_id,
        )

    async def attendees(self, event_id: int, channel_id: int) -> list[int]:
        """Osoby, które zapisały się na tym kanale i nie odmówiły."""
        async with self._db.execute(
            "SELECT user_id FROM event_signups "
            "WHERE event_id = ? AND channel_id = ? AND answer != 'no' ORDER BY rowid",
            (event_id, channel_id),
        ) as cursor:
            return [row["user_id"] for row in await cursor.fetchall()]

    async def answers(self, event_id: int) -> dict[str, list[int]]:
        result: dict[str, list[int]] = {key: [] for key in ANSWERS}
        async with self._db.execute(
            "SELECT user_id, answer FROM event_signups WHERE event_id = ? ORDER BY rowid",
            (event_id,),
        ) as cursor:
            for row in await cursor.fetchall():
                result[row["answer"]].append(row["user_id"])
        return result

    async def _events(self, where: str, *values: object) -> list[Event]:
        # Warunki są stałymi z tego pliku, a wartości trafiają do zapytania osobno.
        async with self._db.execute(
            SELECT_EVENTS + where,
            values,
        ) as cursor:
            return [Event(**dict(row)) for row in await cursor.fetchall()]
