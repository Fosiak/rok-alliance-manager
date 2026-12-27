"""Kopia struktury serwera do pliku JSON."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import discord

from rok_manager.services import structure
from rok_manager.services.guild_reader import Snapshot


def overview(snapshot: Snapshot) -> dict[str, Any]:
    guild: discord.Guild = snapshot.guild
    return {
        "id": str(guild.id),
        "name": guild.name,
        "members": guild.approximate_member_count,
        "community": "COMMUNITY" in guild.features,
        "channels": len(snapshot.channels),
        "roles": len(snapshot.roles),
    }


def write_backup(backup_dir: Path, snapshot: Snapshot) -> Path:
    """Zawsze zapisuje nowy plik, nigdy nie nadpisuje poprzedniego."""
    now = datetime.now(UTC)
    data = {
        "created_at": now.isoformat(),
        "server": overview(snapshot),
        "roles": structure.describe_roles(snapshot.roles),
        "channels": structure.describe_channels(snapshot.channels),
    }
    backup_dir.mkdir(parents=True, exist_ok=True)
    path = backup_dir / f"struktura-{now:%Y%m%d-%H%M%S-%f}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
