"""Połączenie z SQLite i migracje numerowane przez PRAGMA user_version."""

from __future__ import annotations

from pathlib import Path

import aiosqlite

# Nową migrację dopisuj na końcu. Istniejących nie zmieniaj, bo mogły już zostać wykonane.
MIGRATIONS = (
    """
    CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE verification_requests (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        governor_id TEXT NOT NULL,
        nick TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        decided_by INTEGER,
        decided_at TEXT
    );
    CREATE UNIQUE INDEX one_pending_per_user
        ON verification_requests (user_id) WHERE status = 'pending';
    CREATE UNIQUE INDEX one_owner_per_governor
        ON verification_requests (governor_id) WHERE status = 'approved';
    """,
    """
    CREATE TABLE events (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        starts_at INTEGER NOT NULL,
        channel_id INTEGER NOT NULL,
        message_id INTEGER,
        created_by INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        reminded INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE event_signups (
        event_id INTEGER NOT NULL REFERENCES events (id),
        user_id INTEGER NOT NULL,
        answer TEXT NOT NULL,
        PRIMARY KEY (event_id, user_id)
    );
    """,
    """
    CREATE TABLE event_messages (
        message_id INTEGER PRIMARY KEY,
        event_id INTEGER NOT NULL REFERENCES events (id),
        channel_id INTEGER NOT NULL,
        language TEXT NOT NULL,
        title TEXT NOT NULL
    );
    INSERT INTO event_messages (message_id, event_id, channel_id, language, title)
        SELECT message_id, id, channel_id, 'pl', title FROM events WHERE message_id IS NOT NULL;
    ALTER TABLE event_signups ADD COLUMN channel_id INTEGER NOT NULL DEFAULT 0;
    UPDATE event_signups SET channel_id =
        (SELECT channel_id FROM events WHERE events.id = event_signups.event_id);
    ALTER TABLE verification_requests ADD COLUMN languages TEXT NOT NULL DEFAULT '';
    """,
    """
    CREATE TABLE moderation_cases (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        moderator_id INTEGER NOT NULL,
        action TEXT NOT NULL,
        reason TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        revoked INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX cases_by_user ON moderation_cases (user_id);
    CREATE TABLE channel_locks (
        channel_id INTEGER PRIMARY KEY,
        overwrites TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE guide_kinds (
        id INTEGER PRIMARY KEY,
        forum TEXT NOT NULL,
        name_pl TEXT NOT NULL UNIQUE,
        name_en TEXT NOT NULL,
        text_pl TEXT NOT NULL,
        text_en TEXT NOT NULL
    );
    CREATE TABLE guide_tags (
        forum TEXT NOT NULL,
        name_pl TEXT NOT NULL,
        name_en TEXT NOT NULL,
        PRIMARY KEY (forum, name_pl)
    );
    """,
    "ALTER TABLE verification_requests ADD COLUMN rank TEXT NOT NULL DEFAULT '';",
)


async def open_database(path: Path | str) -> aiosqlite.Connection:
    """Otwiera bazę i wykonuje brakujące migracje."""
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(path)
    try:
        db.row_factory = aiosqlite.Row
        async with db.execute("PRAGMA user_version") as cursor:
            version = (await cursor.fetchone())[0]
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            await db.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")
    except Exception:
        await db.close()
        raise
    return db
