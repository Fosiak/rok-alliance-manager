import asyncio
import json
import subprocess
import sys

import discord
import pytest

pytest.importorskip("fastmcp")

from fastmcp import Client  # noqa: E402
from fastmcp.exceptions import ToolError  # noqa: E402

from rok_manager.core.config import McpSettings  # noqa: E402
from rok_manager.mcp_server.server import build_server  # noqa: E402
from rok_manager.services.guild_reader import GuildReader  # noqa: E402

GUILD_ID = 100
ADMIN = str(discord.Permissions(administrator=True).value)
MENTION = str(discord.Permissions(mention_everyone=True).value)


def role(role_id, name, position, permissions="0"):
    return {
        "id": role_id,
        "name": name,
        "position": position,
        "permissions": permissions,
        "color": 0,
        "hoist": False,
        "mentionable": False,
        "managed": False,
    }


def channel(channel_id, name, kind, parent=None, overwrites=()):
    return {
        "id": channel_id,
        "name": name,
        "type": kind,
        "position": 0,
        "parent_id": parent,
        "permission_overwrites": list(overwrites),
    }


@pytest.fixture
def fake_discord(monkeypatch):
    """Zastępuje zapytania HTTP do Discorda stałymi odpowiedziami."""
    calls = []

    async def static_login(self, token):
        return {"id": "1", "username": "BZW Admin", "discriminator": "0", "avatar": None}

    async def application_info(self):
        owner = {"id": "5", "username": "owner",
                 "discriminator": "0", "avatar": None}
        return {
            "id": "1",
            "name": "BZW Admin",
            "icon": None,
            "description": "",
            "bot_public": False,
            "bot_require_code_grant": False,
            "verify_key": "",
            "owner": owner,
        }

    async def get_guild(self, guild_id, **kwargs):
        calls.append(guild_id)
        return {
            "id": str(GUILD_ID),
            "name": "Faryzeusze [BZW]",
            "features": [],
            "approximate_member_count": 3,
            "roles": [role(str(GUILD_ID), "@everyone", 0), role("2", "R5", 1, ADMIN)],
        }

    async def get_channels(self, guild_id):
        allow_mention = {"id": str(GUILD_ID), "type": 0,
                         "allow": MENTION, "deny": "0"}
        member = {"id": "999", "type": 1, "allow": "0", "deny": MENTION}
        return [
            channel("10", "Informacje", 4),
            channel("11", "ogłoszenia", 0, "10", [allow_mention, member]),
            channel("12", "luźny", 0),
        ]

    monkeypatch.setattr(discord.http.HTTPClient, "static_login", static_login)
    monkeypatch.setattr(discord.http.HTTPClient,
                        "application_info", application_info)
    monkeypatch.setattr(discord.http.HTTPClient, "get_guild", get_guild)
    monkeypatch.setattr(discord.http.HTTPClient,
                        "get_all_guild_channels", get_channels)
    return calls


def call(tool, backup_dir):
    async def scenario():
        server = build_server(GuildReader("token", GUILD_ID), backup_dir)
        async with Client(server) as client:
            return (await client.call_tool(tool)).content[0].text

    return asyncio.run(scenario())


def test_channels_are_grouped_with_overwrites(fake_discord, tmp_path):
    data = json.loads(call("list_channels", tmp_path))

    announcements = data["categories"][0]["channels"][0]
    assert announcements["name"] == "ogłoszenia"
    assert [o["type"]
            for o in announcements["overwrites"]] == ["role", "member"]
    assert data["uncategorized"][0]["name"] == "luźny"
    assert fake_discord == [GUILD_ID]


def test_roles_are_listed_from_highest(fake_discord, tmp_path):
    data = json.loads(call("list_roles", tmp_path))

    assert [r["name"] for r in data] == ["R5", "@everyone"]


def test_audit_reports_risky_settings(fake_discord, tmp_path):
    warnings = json.loads(call("audit_permissions", tmp_path))

    assert "Rola R5: administrator" in warnings
    assert "Kanał ogłoszenia daje @everyone: mention_everyone" in warnings


def test_backup_writes_readable_file(fake_discord, tmp_path):
    call("backup_structure", tmp_path)

    [path] = tmp_path.glob("struktura-*.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["server"]["name"] == "Faryzeusze [BZW]"
    assert "token" not in path.read_text(encoding="utf-8")


def test_missing_access_is_explained(fake_discord, monkeypatch, tmp_path):
    async def refuse(self, guild_id, **kwargs):
        response = type("Response", (), {
                        "status": 403, "reason": "Forbidden"})()
        raise discord.Forbidden(response, "Missing Access")

    monkeypatch.setattr(discord.http.HTTPClient, "get_guild", refuse)

    with pytest.raises(ToolError, match="DISCORD_GUILD_ID"):
        call("server_overview", tmp_path)


def test_mcp_uses_its_own_token():
    env = {"DISCORD_MCP_TOKEN": "mcp",
           "DISCORD_BOT_TOKEN": "bot", "DISCORD_GUILD_ID": "1"}

    assert McpSettings.from_env(env).token == "mcp"


def test_bot_does_not_import_mcp():
    code = (
        "import sys, rok_manager.bot.__main__, rok_manager.bot.cogs.general;"
        "bad = [m for m in sys.modules if m.startswith(('fastmcp', 'rok_manager.mcp_server'))];"
        "sys.exit(bool(bad))"
    )

    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603
