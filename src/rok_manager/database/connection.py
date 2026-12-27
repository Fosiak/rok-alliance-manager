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
