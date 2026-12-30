import asyncio

import discord
import pytest
from test_mcp import GUILD_ID, channel, role

from rok_manager.server_setup import layout
from rok_manager.server_setup.__main__ import run
from rok_manager.server_setup.layout import CATEGORIES, EVERYONE, ROLES
from rok_manager.server_setup.planner import ALL_FLAGS
from rok_manager.services.guild_reader import GuildReader

BOT_USER = {"id": "1", "username": "BZW Admin", "discriminator": "0", "avatar": None}
EVERYONE_START = discord.Permissions(view_channel=True, create_instant_invite=True)
NEEDED = ALL_FLAGS | discord.Permissions(manage_channels=True, manage_roles=True)


VOICE = {"bitrate": 64000, "user_limit": 0}


class FakeServer:
    """Serwer w pamięci. Każda zmiana jest widoczna przy następnym odczycie."""

    def __init__(self, community=False, permissions=NEEDED):
        self.features = ["COMMUNITY"] if community else []
        managed = {"managed": True}
        self.roles = [
            role(str(GUILD_ID), "@everyone", 0, str(EVERYONE_START.value)),
            role("5", "Członek", 1),
            {**role("3", "BZW Admin", 2, str(permissions.value)), **managed},
            {**role("4", "BZW Bot", 3), **managed},
        ]
        personal = {"id": "1", "type": 1, "allow": "1024", "deny": "0"}
        self.channels = [
            channel("10", "🏛️ Ratusz", 4),
            channel("11", "witaj", 0, "10", [personal]),
            channel("12", "weryfikacja", 0),
            channel("13", "Kanały głosowe", 4),
            {**channel("14", "Ogólne", 2, "13"), **VOICE},
            channel("15", "prywatny pomysł", 0),
        ]
        self.next_id = 1000
        self.writes = []

    def new_id(self):
        self.next_id += 1
        return str(self.next_id)

    def by_name(self, name):
        return next(c for c in self.channels if c["name"] == name)


def install(monkeypatch, server):
    http = discord.http.HTTPClient

    async def static_login(self, token):
        return BOT_USER

    async def application_info(self):
        return {
            "id": "1",
            "name": "BZW Admin",
            "icon": None,
            "description": "",
            "bot_public": False,
            "bot_require_code_grant": False,
            "verify_key": "",
            "owner": BOT_USER,
        }

    async def get_guild(self, guild_id, **kwargs):
        return {
            "id": str(GUILD_ID),
            "name": "Faryzeusze [BZW]",
            "features": server.features,
            "owner_id": "5",
            "roles": server.roles,
        }

    async def get_channels(self, guild_id):
        return server.channels

    async def get_member(self, guild_id, member_id):
        return {
            "user": BOT_USER,
            "roles": ["3"],
            "joined_at": None,
            "deaf": False,
            "mute": False,
            "flags": 0,
        }

    async def create_role(self, guild_id, *, reason=None, **fields):
        server.writes.append("role")
        new = role(server.new_id(), fields["name"], 1, fields["permissions"])
        new |= {"hoist": fields["hoist"], "colors": fields["colors"]}
        server.roles.append(new)
        return new

    async def edit_role(self, guild_id, role_id, *, reason=None, **fields):
        server.writes.append("role")
        target = next(r for r in server.roles if r["id"] == str(role_id))
        kept = ("name", "hoist", "permissions", "colors")
        target |= {key: fields[key] for key in kept if key in fields}
        return target

    async def create_channel(self, guild_id, channel_type, *, reason=None, **fields):
        server.writes.append("channel")
        new = channel(
            server.new_id(),
            fields["name"],
            channel_type,
            fields.get("parent_id"),
            fields["permission_overwrites"],
        )
        new |= VOICE
        new["available_tags"] = [
            {**tag, "id": server.new_id()} for tag in fields.get("available_tags", [])
        ]
        server.channels.append(new)
        return new

    async def edit_channel(self, channel_id, *, reason=None, **fields):
        server.writes.append("channel")
        target = next(c for c in server.channels if c["id"] == str(channel_id))
        for name in ("name", "parent_id", "permission_overwrites"):
            if name in fields:
                target[name] = fields[name]
        return target

    async def bulk_channel_update(self, guild_id, data, *, reason=None):
        server.writes.append("order")
        for entry in data:
            target = next(c for c in server.channels if c["id"] == str(entry["id"]))
            target["position"] = entry["position"]

    fakes = {
        "static_login": static_login,
        "application_info": application_info,
        "get_guild": get_guild,
        "get_all_guild_channels": get_channels,
        "get_member": get_member,
        "create_role": create_role,
        "edit_role": edit_role,
        "create_channel": create_channel,
        "edit_channel": edit_channel,
        "bulk_channel_update": bulk_channel_update,
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(http, name, fake)


def setup(tmp_path, apply):
    return asyncio.run(run(GuildReader("token", GUILD_ID), tmp_path, apply))


def can(server, name, *role_names, flag="view_channel"):
    """Liczy uprawnienie tak jak Discord: @everyone, potem suma ról."""
    overwrites = {str(o["id"]): o for o in server.by_name(name)["permission_overwrites"]}
    ids = [r["id"] for r in server.roles if r["name"] in role_names]
    bit = discord.Permissions(**{flag: True}).value
    everyone = overwrites.get(str(GUILD_ID), {"allow": 0, "deny": 0})
    allowed = not int(everyone["deny"]) & bit
    picked = [overwrites[i] for i in ids if i in overwrites]
    if any(int(o["deny"]) & bit for o in picked):
        allowed = False
    return allowed or any(int(o["allow"]) & bit for o in picked)


def test_preview_changes_nothing(monkeypatch, tmp_path, capsys):
    server = FakeServer()
    install(monkeypatch, server)

    assert setup(tmp_path, apply=False) == 0
    assert server.writes == []
    assert list(tmp_path.iterdir()) == []
    assert "PODGLĄD" in capsys.readouterr().out


def test_apply_reuses_channels_and_second_run_is_empty(monkeypatch, tmp_path, capsys):
    server = FakeServer()
    install(monkeypatch, server)
    before = {c["id"] for c in server.channels} | {r["id"] for r in server.roles}

    assert setup(tmp_path, apply=True) == 0
    after = {c["id"] for c in server.channels} | {r["id"] for r in server.roles}
    assert before <= after
    assert server.by_name("👋・welcome")["id"] == "11"
    assert server.by_name("✅・verification")["parent_id"] == 10
    assert server.by_name("prywatny pomysł")["parent_id"] is None
    assert next(r for r in server.roles if r["id"] == "5")["name"] == "Verified"
    assert [r["permissions"] for r in server.roles if int(r["id"]) > 1000] == ["0"] * 22
    assert list((tmp_path / "backups").glob("*.json"))

    server.writes.clear()
    assert setup(tmp_path, apply=True) == 0
    assert server.writes == []
    assert "Zmian: 0" in capsys.readouterr().out


def test_roles_are_grouped_and_invites_blocked(monkeypatch, tmp_path):
    server = FakeServer()
    install(monkeypatch, server)
    setup(tmp_path, apply=True)

    roles = {r["name"]: r for r in server.roles}
    assert roles["Verified"]["hoist"] is True
    everyone = discord.Permissions(int(roles["@everyone"]["permissions"]))
    assert everyone == discord.Permissions(view_channel=True)


def test_old_channel_becomes_polish_version(monkeypatch, tmp_path):
    server = FakeServer()
    server.channels.append(channel("77", "📢・announcements", 0, "10"))
    install(monkeypatch, server)
    setup(tmp_path, apply=True)
    assert server.by_name("📢・announcements-pl")["id"] == "77"
    assert server.by_name("📢・announcements-en")["id"] != "77"


def test_self_roles_get_colour_only_once(monkeypatch, tmp_path):
    server = FakeServer()
    server.roles.append(role("6", "Cavalry", 1))
    install(monkeypatch, server)
    setup(tmp_path, apply=True)
    cavalry = next(r for r in server.roles if r["name"] == "Cavalry")
    assert cavalry["colors"]["primary_color"] == 0xEF4444

    cavalry["colors"] = {"primary_color": 0x123456}
    setup(tmp_path, apply=True)
    assert cavalry["colors"]["primary_color"] == 0x123456


def test_manual_rename_does_not_create_duplicate(monkeypatch, tmp_path):
    server = FakeServer()
    install(monkeypatch, server)
    setup(tmp_path, apply=True)
    server.by_name("💬・general")["name"] = "rozmowy"
    server.writes.clear()

    setup(tmp_path, apply=True)
    assert server.writes == []


def test_forums_wait_for_community(monkeypatch, tmp_path, capsys):
    server = FakeServer()
    install(monkeypatch, server)
    setup(tmp_path, apply=True)
    assert "Community" in capsys.readouterr().out

    server.features.append("COMMUNITY")
    setup(tmp_path, apply=True)
    assert len(server.by_name("⚔️・commander-guides-en")["available_tags"]) == 19


def test_access_from_each_role(monkeypatch, tmp_path):
    server = FakeServer(community=True)
    install(monkeypatch, server)
    setup(tmp_path, apply=True)
    r1, r4, verified = "R1・Recruit", "R4・Officer", "Verified"

    # Osoba bez roli
    visible = {c["name"] for c in server.channels if can(server, c["name"])}
    assert {"👋・welcome", "📜・rules", "✅・verification", "💬・general"} <= visible
    hidden = {"📢・announcements-pl", "🎭・select-roles", "📝・verification-requests"}
    assert not hidden & visible
    assert not can(server, "📜・rules", flag="send_messages")
    assert can(server, "💬・general", flag="send_messages")
    # Po weryfikacji, przed wyborem ról
    newcomer = {c["name"] for c in server.channels if can(server, c["name"], "Nowy / Newcomer")}
    assert newcomer - visible == {"🎭・select-roles"}
    # Verified bez rangi
    assert can(server, "💬・general", verified, flag="send_messages")
    assert not can(server, "💬・alliance-chat", verified)
    # Wersje językowe
    polish, english = "Polish", "English"
    assert not can(server, "📖・game-guides-pl", polish, flag="send_messages")
    assert can(server, "📖・game-guides-pl", polish, flag="send_messages_in_threads")
    for name in ("📖・game-guides", "📢・announcements", "🎁・gift-codes"):
        assert can(server, f"{name}-pl", verified, polish)
        assert not can(server, f"{name}-en", verified, polish)
        assert can(server, f"{name}-en", verified, english)
        assert not can(server, f"{name}-pl", verified, english)
    # Język bez rangi nie otwiera rozkazów
    assert not can(server, "📢・alliance-orders-pl", verified, polish)
    assert not can(server, "📅・alliance-events-en", verified, english)
    # R1
    assert can(server, "💬・alliance-chat", r1, flag="send_messages")
    assert can(server, "📢・alliance-orders-pl", r1, "Alliance PL")
    assert not can(server, "📢・alliance-orders-en", r1, "Alliance PL")
    assert not can(server, "📢・alliance-orders-pl", r1, "Alliance PL", flag="send_messages")
    assert not can(server, "💬・leadership-chat", r1)
    # R4
    assert can(server, "📢・announcements-en", r4, flag="send_messages")
    assert can(server, "📝・verification-requests", r4)
    ours = [c["name"] for c in server.channels if c["name"] != "prywatny pomysł"]
    development = {"🛠️ DEVELOPMENT", "🧪・bot-testing", "📑・bot-logs"}
    assert all(can(server, name, r4) is (name not in development) for name in ours)
    assert not any(can(server, name, "R5・Leader") for name in development)
    assert can(server, "🗺️・war-strategy", r4, flag="send_messages")
    # Gość
    assert can(server, "💬・general", "Guest", flag="send_messages")
    assert not can(server, "💬・alliance-chat", "Guest")
    assert not can(server, "📖・game-guides-pl", "Guest")
    assert can(server, "🗺️・war-strategy", r1)
    assert not can(server, "🗺️・war-strategy", verified)
    for hidden in ("🧪・bot-testing", "📑・bot-logs"):
        assert not can(server, hidden, r1, verified)
    # Boty
    assert can(server, "📝・verification-requests", "BZW Bot", flag="send_messages")
    assert can(server, "✅・verification", "BZW Bot", flag="send_messages")
    names = {c["name"] for c in server.channels} - {"prywatny pomysł"}
    for bot in ("BZW Admin", "BZW Bot"):
        assert all(can(server, name, bot) for name in names)
        assert can(server, "📢・announcements-pl", bot, flag="create_private_threads")


def test_personal_overwrites_are_kept(monkeypatch, tmp_path):
    server = FakeServer()
    install(monkeypatch, server)
    setup(tmp_path, apply=True)

    kept = [o for o in server.by_name("👋・welcome")["permission_overwrites"] if o["type"] == 1]
    assert [(str(o["id"]), int(o["allow"])) for o in kept] == [("1", 1024)]


@pytest.mark.parametrize("problem", ["permissions", "duplicate"])
def test_unsafe_start_is_refused(monkeypatch, tmp_path, capsys, problem):
    server = FakeServer()
    if problem == "permissions":
        server = FakeServer(permissions=discord.Permissions(view_channel=True))
    else:
        server.channels.append(channel("99", "witaj", 0))
    install(monkeypatch, server)

    assert setup(tmp_path, apply=True) == 1
    assert server.writes == []
    assert "Przerwano" in capsys.readouterr().out


def test_layout_is_consistent():
    channels = [ch for c in CATEGORIES for ch in c.channels]
    keys = [c.key for c in CATEGORIES], [ch.key for ch in channels], [r.key for r in ROLES]
    assert all(len(group) == len(set(group)) for group in keys)
    known = {r.key for r in (*ROLES, *layout.SELF_ROLE_SPECS)}
    known |= {EVERYONE, layout.BOT, layout.ADMIN_BOT}
    for spec in (*CATEGORIES, *channels):
        assert set(spec.access or {}) <= known
    assert all(len(ch.tags) <= 20 and max(map(len, ch.tags), default=0) <= 20 for ch in channels)
    assert layout.PROTECTED_ROLE not in {r.name for r in ROLES}
