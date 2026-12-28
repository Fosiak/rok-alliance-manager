"""Porównuje serwer z układem i wykonuje brakujące zmiany. Nigdy niczego nie usuwa."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import discord

from rok_manager.server_setup.layout import (
    BOT_ROLES,
    CATEGORIES,
    EVERYONE,
    EVERYONE_WITHOUT,
    PROTECTED_ROLE,
    ROLES,
    SELF_ROLE_SPECS,
    Access,
    CategorySpec,
    ChannelSpec,
    RoleSpec,
)
from rok_manager.services.channels import AUDIT_REASON
from rok_manager.services.guild_reader import Snapshot

KINDS = {
    "category": discord.CategoryChannel,
    "text": discord.TextChannel,
    "voice": discord.VoiceChannel,
    "forum": discord.ForumChannel,
}
WRITE_FLAGS = (
    "send_messages",
    "send_messages_in_threads",
    "create_public_threads",
    "create_private_threads",
)
ALL_FLAGS = discord.Permissions(**dict.fromkeys(("view_channel", *WRITE_FLAGS), True))


class SetupError(RuntimeError):
    """Wdrożenia nie można bezpiecznie rozpocząć lub kontynuować."""


class IdStore:
    """Pamięta ID kanałów i ról, dzięki czemu ręczna zmiana nazwy nie tworzy duplikatu."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._ids: dict[str, int] = {}
        if path.exists():
            self._ids = json.loads(path.read_text(encoding="utf-8"))

    def get(self, key: str) -> int | None:
        return self._ids.get(key)

    def set(self, key: str, value: int) -> None:
        if self._ids.get(key) != value:
            self._ids[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._ids, indent=2), encoding="utf-8")


@dataclass(frozen=True, slots=True)
class Step:
    summary: str
    apply: Callable[[], Awaitable[object]]


@dataclass(slots=True)
class Plan:
    steps: list[Step] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _find(store_key: str, names: tuple[str, ...], items: list, store: IdStore):
    """Najpierw zapisane ID, potem nazwa. Kilka pasujących nazw przerywa plan."""
    stored = store.get(store_key)
    if found := next((item for item in items if item.id == stored), None):
        return found
    for name in names:
        matches = [item for item in items if item.name.casefold() == name.casefold()]
        if len(matches) > 1:
            raise SetupError(f"Kilka elementów o nazwie {name}. Zmień nazwę zbędnych i spróbuj.")
        if matches:
            return matches[0]
    return None


def build_overwrites(
    access: dict[str, Access], roles: dict[str, discord.Role]
) -> dict[discord.Role, discord.PermissionOverwrite]:
    """Zamienia poziomy dostępu na nadpisania Discorda. Pomija role, których jeszcze nie ma."""
    public = EVERYONE in access
    read_only = public or any(level is not Access.WRITE for level in access.values())
    deny = {}
    if not public:
        deny["view_channel"] = False
    if read_only:
        deny |= dict.fromkeys(WRITE_FLAGS, False)
    result = {roles[EVERYONE]: discord.PermissionOverwrite(**deny)}

    # Boty dostają pełny zestaw. Bez niego nie ustawią tych uprawnień na kanałach w kategorii.
    for key, level in {**access, **dict.fromkeys(BOT_ROLES, Access.WRITE)}.items():
        if key == EVERYONE or key not in roles:
            continue
        allow = {"view_channel": True}
        if read_only and level is Access.WRITE:
            allow |= dict.fromkeys(WRITE_FLAGS if key in BOT_ROLES else WRITE_FLAGS[:3], True)
        elif read_only and level is Access.COMMENT:
            allow["send_messages_in_threads"] = True
        result[roles[key]] = discord.PermissionOverwrite(**allow)
    return result


def _pairs(overwrites: dict) -> dict[int, tuple[int, int]]:
    pairs = {target.id: tuple(p.value for p in o.pair()) for target, o in overwrites.items()}
    return {key: pair for key, pair in pairs.items() if pair != (0, 0)}


class Planner:
    def __init__(self, snapshot: Snapshot, me: discord.Member, store: IdStore) -> None:
        self.snapshot = snapshot
        self.guild = snapshot.guild
        self.me = me
        self.store = store
        self.plan = Plan()
        self.roles: dict[str, discord.Role] = {EVERYONE: self.guild.default_role}
        self.channels: dict[str, discord.abc.GuildChannel] = {}
        self.known: dict[str, int] = {}

    def build(self) -> Plan:
        self._check_bot()
        self._plan_roles()
        for category in CATEGORIES:
            self._plan_channel(category, None)
            for channel in category.channels:
                self._plan_channel(channel, category)
        self._plan_order()
        return self.plan

    def _check_bot(self) -> None:
        needed = ALL_FLAGS | discord.Permissions(manage_channels=True, manage_roles=True)
        missing = [name for name, on in needed & ~self.me.guild_permissions if on]
        if missing:
            raise SetupError(f"BZW Admin nie ma uprawnień: {', '.join(missing)}.")
        for key, name in BOT_ROLES.items():
            role = next((r for r in self.snapshot.roles if r.managed and r.name == name), None)
            if role is None:
                raise SetupError(f"Nie ma roli bota {name}.")
            self.roles[key] = role
        dev = next((r for r in self.snapshot.roles if r.name.strip("・ ") == PROTECTED_ROLE), None)
        if dev is None:
            self.plan.notes.append(f"Nie ma roli {PROTECTED_ROLE}. Utwórz ją ręcznie.")
        elif dev != max(self.snapshot.roles):
            self.plan.notes.append(f"Rola {PROTECTED_ROLE} nie jest na szczycie listy.")

    def _step(self, summary: str, apply: Callable[[], Awaitable[object]]) -> None:
        self.plan.steps.append(Step(summary, apply))

    def _plan_roles(self) -> None:
        candidates = [r for r in self.snapshot.roles if not r.managed and not r.is_default()]
        self._plan_everyone()
        for spec in (*ROLES, *SELF_ROLE_SPECS):
            role = _find(
                f"role:{spec.key}",
                (spec.name, *spec.aliases),
                candidates,
                self.store,
            )
            if role is not None:
                self.roles[spec.key] = role
                self.store_later(f"role:{spec.key}", role)
                self._plan_role_edit(spec, role)
            elif spec.create:
                self._step(f"+ rola {spec.name}", self._role_creator(spec))

    def _plan_everyone(self) -> None:
        everyone = self.guild.default_role
        unwanted = [n for n in EVERYONE_WITHOUT if getattr(everyone.permissions, n)]
        if not unwanted:
            return
        permissions = discord.Permissions(everyone.permissions.value)
        permissions.update(**dict.fromkeys(unwanted, False))
        self._step(
            f"~ @everyone traci: {', '.join(unwanted)}",
            lambda: everyone.edit(permissions=permissions, reason=AUDIT_REASON),
        )

    def store_later(self, key: str, item: discord.abc.Snowflake) -> None:
        """Zapis ID istniejących elementów następuje dopiero przy wdrożeniu."""
        self.known[key] = item.id

    def _role_creator(self, spec: RoleSpec) -> Callable[[], Awaitable[object]]:
        async def apply() -> None:
            role = await self.guild.create_role(
                name=spec.name,
                colour=discord.Colour(spec.colour),
                hoist=spec.hoist,
                permissions=discord.Permissions.none(),
                reason=AUDIT_REASON,
            )
            self.roles[spec.key] = role
            self.store.set(f"role:{spec.key}", role.id)

        return apply

    def _plan_role_edit(self, spec: RoleSpec, role: discord.Role) -> None:
        # Zmieniamy tylko rolę ze starą nazwą. Późniejsze ręczne poprawki zostają.
        rename = role.name in spec.aliases
        show = spec.hoist and not role.hoist
        # Kolor dostaje tylko rola bez koloru, więc ręczna zmiana zostaje.
        paint = spec.colour and not role.colour.value
        if not (rename or show or paint):
            return
        if role >= self.me.top_role:
            self.plan.notes.append(f"Rola {role.name} jest nad BZW Admin, zmień ją ręcznie.")
            return
        options = {}
        parts = []
        if rename:
            options |= {"name": spec.name, "colour": discord.Colour(spec.colour)}
            parts.append(f"nazwa → {spec.name}")
        if paint:
            options["colour"] = discord.Colour(spec.colour)
            parts.append(f"kolor #{spec.colour:06X}")
        if show:
            options["hoist"] = True
            parts.append("osobna grupa na liście osób")
        self._step(
            f"~ rola {role.name}: {'; '.join(parts)}",
            lambda: role.edit(reason=AUDIT_REASON, **options),
        )

    def _plan_channel(self, spec: CategorySpec | ChannelSpec, parent: CategorySpec | None) -> None:
        kind = spec.kind if isinstance(spec, ChannelSpec) else "category"
        candidates = [c for c in self.snapshot.channels if type(c) is KINDS[kind]]
        key = f"{'channel' if parent else 'category'}:{spec.key}"
        channel = _find(key, (spec.name, *spec.aliases), candidates, self.store)
        access = spec.access if spec.access is not None else parent.access

        if channel is not None:
            self.channels[key] = channel
            self.store_later(key, channel)
            self._plan_channel_edit(spec, parent, key, channel, access)
            return
        if kind == "forum" and "COMMUNITY" not in self.guild.features:
            self.plan.notes.append(f"{spec.name}: forum powstanie po włączeniu funkcji Community.")
            return
        where = f" w {parent.name}" if parent else ""
        label = {"category": "kategoria", "text": "kanał", "voice": "kanał głosowy"}
        self._step(
            f"+ {label.get(kind, kind)} {spec.name}{where} [{self._describe(access)}]",
            self._channel_creator(spec, parent, key, kind, access),
        )

    def _describe(self, access: dict[str, Access]) -> str:
        """Skrót dostępu. Role, które jeszcze nie istnieją i nie powstaną, są pominięte."""
        specs = (*ROLES, *SELF_ROLE_SPECS)
        names = {spec.key: spec.name for spec in specs if spec.create or spec.key in self.roles}
        names[EVERYONE] = "wszyscy"
        parts = []
        for level in Access:
            granted = [names[key] for key, v in access.items() if v is level and key in names]
            if granted:
                parts.append(f"{level}: {', '.join(granted)}")
        return "; ".join(parts) or "tylko DEV i boty"

    def _channel_creator(
        self,
        spec: CategorySpec | ChannelSpec,
        parent: CategorySpec | None,
        key: str,
        kind: str,
        access: dict[str, Access],
    ) -> Callable[[], Awaitable[object]]:
        async def apply() -> None:
            options = {
                "overwrites": build_overwrites(access, self.roles),
                "reason": AUDIT_REASON,
            }
            if kind == "category":
                channel = await self.guild.create_category(spec.name, **options)
            else:
                options["category"] = self.channels[f"category:{parent.key}"]
                if kind == "forum":
                    options["available_tags"] = [discord.ForumTag(name=t) for t in spec.tags]
                create = {
                    "text": self.guild.create_text_channel,
                    "voice": self.guild.create_voice_channel,
                    "forum": self.guild.create_forum,
                }[kind]
                channel = await create(spec.name, **options)
            self.channels[key] = channel
            self.store.set(key, channel.id)

        return apply

    def _plan_channel_edit(
        self,
        spec: CategorySpec | ChannelSpec,
        parent: CategorySpec | None,
        key: str,
        channel: discord.abc.GuildChannel,
        access: dict[str, Access],
    ) -> None:
        parts = []
        # Nazwę zmieniamy tylko ze starej, żeby nie cofać późniejszych ręcznych zmian.
        rename = channel.name in spec.aliases
        if rename:
            parts.append(f"nazwa → {spec.name}")
        parent_channel = self.channels.get(f"category:{parent.key}") if parent else None
        move = parent is not None and (
            parent_channel is None or channel.category_id != parent_channel.id
        )
        if move:
            parts.append(f"kategoria → {parent.name}")

        missing = [s for s in ROLES if s.create and s.key in access and s.key not in self.roles]
        current = _pairs(self._managed(channel.overwrites))
        if missing or current != _pairs(build_overwrites(access, self.roles)):
            parts.append(f"dostęp: {self._describe(access)}")
        if not parts:
            return

        async def apply() -> None:
            options = {"overwrites": self._merged(channel, access), "reason": AUDIT_REASON}
            if rename:
                options["name"] = spec.name
            if move:
                options["category"] = self.channels[f"category:{parent.key}"]
            await channel.edit(**options)

        self._step(f"~ {channel.name}: {'; '.join(parts)}", apply)

    def _managed(self, overwrites: dict) -> dict:
        ids = {role.id for role in self.roles.values()}
        return {target: value for target, value in overwrites.items() if target.id in ids}

    def _merged(self, channel: discord.abc.GuildChannel, access: dict[str, Access]) -> dict:
        """Role spoza układu i wyjątki dla pojedynczych osób zostają bez zmian."""
        managed = self._managed(channel.overwrites)
        others = {t: o for t, o in channel.overwrites.items() if t not in managed}
        return others | build_overwrites(access, self.roles)

    def _plan_order(self) -> None:
        # Kolejność ustawiamy tylko przy innych zmianach, żeby nie cofać ręcznego przeciągania.
        if not self.plan.steps:
            return

        async def apply() -> None:
            keys = [f"category:{c.key}" for c in CATEGORIES]
            keys += [f"channel:{ch.key}" for c in CATEGORIES for ch in c.channels]
            existing = [self.channels[key] for key in keys if key in self.channels]
            # discord.py nie ma publicznej metody na ustawienie wielu pozycji jednym zapytaniem.
            await self.guild._state.http.bulk_channel_update(
                self.guild.id,
                [{"id": c.id, "position": i} for i, c in enumerate(existing)],
                reason=AUDIT_REASON,
            )

        self._step("~ kolejność kategorii i kanałów", apply)

    def remember_known(self) -> None:
        for key, value in self.known.items():
            self.store.set(key, value)
