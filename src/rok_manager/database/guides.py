"""Własne rodzaje poradników i angielskie nazwy tagów."""

from __future__ import annotations

from dataclasses import dataclass

import aiosqlite


@dataclass(frozen=True, slots=True)
class GuideKind:
    """Rodzaj z własnym szablonem. id = 0 oznacza rodzaj jeszcze niezapisany."""

    id: int
    forum: str
    name_pl: str
    name_en: str
    text_pl: str
    text_en: str

    def name(self, language: str) -> str:
        return self.name_en if language == "en" else self.name_pl


class GuideRepository:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def kinds(self) -> list[GuideKind]:
        async with self._db.execute(
            "SELECT id, forum, name_pl, name_en, text_pl, text_en FROM guide_kinds ORDER BY name_pl"
        ) as cursor:
            return [GuideKind(**dict(row)) for row in await cursor.fetchall()]

    async def save_kind(self, kind: GuideKind) -> None:
        values = (kind.forum, kind.name_pl, kind.name_en, kind.text_pl, kind.text_en)
        if kind.id:
            await self._db.execute(
                "UPDATE guide_kinds SET forum = ?, name_pl = ?, name_en = ?, text_pl = ?, "
                "text_en = ? WHERE id = ?",
                (*values, kind.id),
            )
        else:
            await self._db.execute(
                "INSERT INTO guide_kinds (forum, name_pl, name_en, text_pl, text_en) "
                "VALUES (?, ?, ?, ?, ?)",
                values,
            )
        await self._db.commit()

    async def delete_kind(self, kind_id: int) -> None:
        await self._db.execute("DELETE FROM guide_kinds WHERE id = ?", (kind_id,))
        await self._db.commit()

    async def tag_pairs(self, forum: str) -> list[tuple[str, str]]:
        """Pary nazw PL i EN. Tagi o tej samej nazwie w obu językach nie mają wpisu."""
        async with self._db.execute(
            "SELECT name_pl, name_en FROM guide_tags WHERE forum = ?", (forum,)
        ) as cursor:
            return [(row["name_pl"], row["name_en"]) for row in await cursor.fetchall()]

    async def set_tag_pair(self, forum: str, polish: str, english: str) -> None:
        await self.forget_tag(forum, polish, english)
        if polish != english:
            await self._db.execute(
                "INSERT INTO guide_tags (forum, name_pl, name_en) VALUES (?, ?, ?)",
                (forum, polish, english),
            )
            await self._db.commit()

    async def forget_tag(self, forum: str, polish: str, english: str) -> None:
        await self._db.execute(
            "DELETE FROM guide_tags WHERE forum = ? AND (name_pl = ? OR name_en = ?)",
            (forum, polish, english),
        )
        await self._db.commit()
