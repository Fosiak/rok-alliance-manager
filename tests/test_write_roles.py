import asyncio

import discord
import pytest

pytest.importorskip("fastmcp")

from fastmcp.exceptions import ToolError  # noqa: E402
from test_mcp import ADMIN, GUILD_ID, fake_discord, role  # noqa: E402, F401
from test_write import call  # noqa: E402

from rok_manager.services.theme import COLOURS, FOOTER, Style, themed_embed  # noqa: E402

BOT_PERMISSIONS = str(
    discord.Permissions(
        view_channel=True,
        send_messages=True,
        read_message_history=True,
        embed_links=True,
        manage_roles=True,
        manage_channels=True,
    ).value
)
BOT_USER = {"id": "1", "username": "BZW Admin", "discriminator": "0", "avatar": None}
OTHER_USER = {**BOT_USER, "id": "7", "username": "gracz"}


def message(message_id, author, embeds=()):
    return {
        "id": message_id,
        "channel_id": "12",
        "author": author,
        "content": "stara treść",
        "timestamp": "2026-12-27T12:00:00+00:00",
        "edited_timestamp": None,
        "tts": False,
        "mention_everyone": False,
        "mentions": [],
        "mention_roles": [],
        "attachments": [],
        "embeds": list(embeds),
        "pinned": False,
        "type": 0,
    }


@pytest.fixture
def writes(monkeypatch, fake_discord):  # noqa: F811
    """Serwer z rolą BZW Admin w środku hierarchii. Zapisuje próby zmian."""
    sent = []
    http = discord.http.HTTPClient

    async def get_guild(self, guild_id, **kwargs):
        managed = {**role("3", "BZW Admin", 3, BOT_PERMISSIONS), "managed": True}
        everyone = role(str(GUILD_ID), "@everyone", 0)
        return {
            "id": str(GUILD_ID),
            "name": "Faryzeusze [BZW]",
            "features": [],
            "owner_id": "5",
            "roles": [everyone, role("4", "Rekrut", 1), managed, role("2", "R5", 5, ADMIN)],
        }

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
        sent.append(("create_role", fields, reason))
        return role("60", fields["name"], 1)

    async def edit_role(self, guild_id, role_id, *, reason=None, **fields):
        sent.append(("edit_role", role_id, fields, reason))
        return role(str(role_id), fields.get("name", "x"), 1)

    async def edit_permissions(self, channel_id, target, allow, deny, kind, *, reason=None):
        sent.append(("overwrite", target, int(allow), int(deny)))

    async def delete_permissions(self, channel_id, target, *, reason=None):
        sent.append(("clear", target))

    async def send_message(self, channel_id, *, params):
        sent.append(("send", params.payload))
        return message("70", BOT_USER)

    async def get_message(self, channel_id, message_id):
        author = BOT_USER if message_id == 70 else OTHER_USER
        embed = themed_embed("Stary tytuł", "Stary opis").to_dict()
        return message(str(message_id), author, [embed])

    async def edit_message(self, channel_id, message_id, *, params):
        sent.append(("edit_message", params.payload))
        return message(str(message_id), BOT_USER)

    monkeypatch.setattr(http, "get_guild", get_guild)
    monkeypatch.setattr(http, "get_member", get_member)
    monkeypatch.setattr(http, "create_role", create_role)
    monkeypatch.setattr(http, "edit_role", edit_role)
    monkeypatch.setattr(http, "edit_channel_permissions", edit_permissions)
    monkeypatch.setattr(http, "delete_channel_permissions", delete_permissions)
    monkeypatch.setattr(http, "send_message", send_message)
    monkeypatch.setattr(http, "get_message", get_message)
    monkeypatch.setattr(http, "edit_message", edit_message)
    return sent


def bits(**names):
    return discord.Permissions(**names).value


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("create_role", {"name": "R4"}),
        ("edit_role", {"role": "Rekrut", "name": "Nowy"}),
        ("set_channel_permissions", {"channel_id": "12", "role": "4", "deny": ["send_messages"]}),
        ("send_message", {"channel_id": "12", "content": "Cześć"}),
        ("send_embed", {"channel_id": "12", "title": "T", "description": "O"}),
        ("edit_message", {"channel_id": "12", "message_id": "70", "content": "nowa"}),
    ],
)
def test_preview_is_default_and_changes_nothing(writes, tmp_path, tool, arguments):
    assert call(tool, tmp_path, **arguments).startswith("PODGLĄD")
    assert writes == []


def test_role_is_created_without_permissions_by_default(writes, tmp_path):
    call("create_role", tmp_path, name="R4", colour="#D4A017", hoist=True, apply=True)

    [(_, fields, reason)] = writes
    assert fields["name"] == "R4"
    assert fields["permissions"] == "0"
    assert fields["colors"]["primary_color"] == 0xD4A017
    assert reason == "BZW Admin (MCP)"


def test_role_edit_sends_only_requested_fields(writes, tmp_path):
    call("edit_role", tmp_path, role="rekrut", name="Nowy", apply=True)

    assert writes[0][2] == {"name": "Nowy"}


@pytest.mark.parametrize(
    ("tool", "arguments", "text"),
    [
        ("create_role", {"name": "a", "permissions": ["administrator"]}, "Ryzykowne"),
        ("create_role", {"name": "a", "permissions": ["manage_permissions"]}, "Ryzykowne"),
        ("create_role", {"name": "a", "permissions": ["latanie"]}, "Nieznane"),
        ("create_role", {"name": "a", "permissions": ["speak"]}, "sam nie ma"),
        ("create_role", {"name": "rekrut"}, "już istnieje"),
        ("create_role", {"name": "a", "colour": "złoty"}, "RRGGBB"),
        ("edit_role", {"role": "R5", "name": "a"}, "chroniona"),
        (
            "set_channel_permissions",
            {"channel_id": "12", "role": "R5", "deny": ["view_channel"]},
            "chroniona",
        ),
        ("edit_role", {"role": "BZW Admin", "name": "a"}, "nie można"),
        ("edit_role", {"role": "@everyone", "hoist": True}, "nie można"),
        ("edit_role", {"role": "Rekrut", "add_permissions": ["ban_members"]}, "Ryzykowne"),
        ("edit_role", {"role": "Rekrut"}, "co najmniej jedną"),
        (
            "set_channel_permissions",
            {"channel_id": "12", "role": "Rekrut", "allow": ["mention_everyone"]},
            "Ryzykowne",
        ),
        ("set_channel_permissions", {"channel_id": "12", "role": "Rekrut"}, "co najmniej jedno"),
        ("send_message", {"channel_id": "12", "content": "a" * 2001}, "2000"),
        ("send_message", {"channel_id": "10", "content": "a"}, "tylko na kanały tekstowe"),
        (
            "send_embed",
            {"channel_id": "12", "title": "a", "description": "b", "style": "x"},
            "Styl",
        ),
        ("edit_message", {"channel_id": "12", "message_id": "71", "content": "a"}, "tylko"),
    ],
)
def test_invalid_requests_are_refused(writes, tmp_path, tool, arguments, text):
    with pytest.raises(ToolError, match=text):
        call(tool, tmp_path, apply=True, **arguments)

    assert writes == []


def test_overwrite_keeps_untouched_permissions(writes, tmp_path):
    # Kanał 11 ma już nadpisanie: @everyone dostaje mention_everyone.
    call(
        "set_channel_permissions",
        tmp_path,
        channel_id="11",
        role="@everyone",
        deny=["add_reactions"],
        apply=True,
    )

    assert writes == [
        ("overwrite", GUILD_ID, bits(mention_everyone=True), bits(add_reactions=True))
    ]


def test_closing_channel_keeps_own_access_first(writes, tmp_path):
    call(
        "set_channel_permissions",
        tmp_path,
        channel_id="12",
        role="@everyone",
        deny=["view_channel"],
        apply=True,
    )

    assert writes == [
        ("overwrite", 1, bits(view_channel=True), 0),
        ("overwrite", GUILD_ID, 0, bits(view_channel=True)),
    ]


def test_reset_of_last_permission_removes_overwrite(writes, tmp_path):
    call(
        "set_channel_permissions",
        tmp_path,
        channel_id="11",
        role="@everyone",
        reset=["mention_everyone"],
        apply=True,
    )

    assert writes == [("clear", GUILD_ID)]


def test_messages_never_ping(writes, tmp_path):
    call("send_message", tmp_path, channel_id="12", content="@everyone", apply=True)
    call("edit_message", tmp_path, channel_id="12", message_id="70", content="@here", apply=True)

    assert [payload["allowed_mentions"] for _, payload in writes] == [{"parse": []}] * 2


def test_embed_uses_theme_and_edit_keeps_the_rest(writes, tmp_path):
    call(
        "send_embed",
        tmp_path,
        channel_id="12",
        title="Wojna",
        description="Rozkazy",
        style="war",
        apply=True,
    )
    call("edit_message", tmp_path, channel_id="12", message_id="70", title="Nowy", apply=True)

    sent, edited = (payload["embeds"][0] for _, payload in writes)
    assert sent["color"] == COLOURS[Style.WAR].value
    assert sent["footer"]["text"] == FOOTER
    assert (edited["title"], edited["description"]) == ("Nowy", "Stary opis")


def test_no_delete_tools(tmp_path):
    from fastmcp import Client

    from rok_manager.mcp_server.server import build_server
    from rok_manager.services.guild_reader import GuildReader

    async def names():
        async with Client(build_server(GuildReader("token", GUILD_ID), tmp_path)) as client:
            return [tool.name for tool in await client.list_tools()]

    assert not [name for name in asyncio.run(names()) if "delete" in name or "remove" in name]
