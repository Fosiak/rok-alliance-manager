import asyncio

import discord
import pytest

pytest.importorskip("fastmcp")

from fastmcp import Client  # noqa: E402
from fastmcp.exceptions import ToolError  # noqa: E402
from test_mcp import GUILD_ID, channel, fake_discord  # noqa: E402, F401

from rok_manager.mcp_server.server import build_server  # noqa: E402
from rok_manager.services.guild_reader import GuildReader  # noqa: E402


@pytest.fixture
def writes(monkeypatch, fake_discord):  # noqa: F811
    """Zapisuje wszystkie próby zmian zamiast wysyłać je do Discorda."""
    sent = []

    async def create_channel(self, guild_id, channel_type, *, reason=None, **options):
        sent.append(("create", channel_type, options, reason))
        return channel("50", options["name"], channel_type)

    async def edit_channel(self, channel_id, *, reason=None, **options):
        sent.append(("edit", channel_id, options, reason))
        return channel(str(channel_id), options.get("name", "x"), 0)

    monkeypatch.setattr(discord.http.HTTPClient,
                        "create_channel", create_channel)
    monkeypatch.setattr(discord.http.HTTPClient, "edit_channel", edit_channel)
    return sent


def call(tool, tmp_path, **arguments):
    async def scenario():
        server = build_server(GuildReader("token", GUILD_ID), tmp_path)
        async with Client(server) as client:
            return (await client.call_tool(tool, arguments)).content[0].text

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("create_category", {"name": "Akademia"}),
        ("create_channel", {"name": "Czat Ogólny", "category": "Informacje"}),
        ("edit_channel", {"channel_id": "11", "name": "nowe"}),
    ],
)
def test_preview_is_default_and_changes_nothing(writes, tmp_path, tool, arguments):
    assert call(tool, tmp_path, **arguments).startswith("PODGLĄD")
    assert writes == []


def test_channel_is_created_in_category_with_audit_reason(writes, tmp_path):
    result = call("create_channel", tmp_path, name="Czat Ogólny",
                  category="informacje", apply=True)

    [(action, _, options, reason)] = writes
    assert action == "create"
    assert options["name"] == "czat-ogólny"
    assert options["parent_id"] == 10
    assert reason == "BZW Admin (MCP)"
    assert result.startswith("Wykonano")


def test_edit_sends_only_requested_fields(writes, tmp_path):
    call("edit_channel", tmp_path, channel_id="11", topic="Ważne", apply=True)

    assert writes[0][2] == {"topic": "Ważne"}


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("create_category", {"name": "informacje"}, "już istnieje"),
        ("create_channel", {"name": "a",
         "category": "Brak"}, "Nie ma kategorii"),
        ("create_channel", {"name": "a", "kind": "forum"}, "Społeczność"),
        ("edit_channel", {"channel_id": "777", "name": "a"}, "nie ma kanału"),
        ("edit_channel", {"channel_id": "11"}, "co najmniej jedną"),
    ],
)
def test_invalid_requests_are_refused(writes, tmp_path, tool, arguments, message):
    with pytest.raises(ToolError, match=message):
        call(tool, tmp_path, apply=True, **arguments)

    assert writes == []
