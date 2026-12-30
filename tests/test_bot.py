import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from discord import app_commands

from rok_manager.bot import __main__ as entry
from rok_manager.bot.client import AllianceBot, StartupError
from rok_manager.bot.cogs.general import format_latency, format_uptime
from rok_manager.core.config import BotSettings
from rok_manager.core.memory import format_rss, rss_bytes

GUILD_ID = 123456789012345678
SETTINGS = BotSettings(token="tajny-token", guild_id=GUILD_ID)


def run_setup(sync_result=None, sync_error=None, guilds=()):
    """Wykonuje setup_hook bez łączenia z Discordem i zwraca zarejestrowane dane."""

    async def scenario():
        bot = AllianceBot(SETTINGS, ":memory:")
        async with bot:
            bot.tree.sync = AsyncMock(return_value=sync_result or [], side_effect=sync_error)

            async def fetch_guilds(**kwargs):
                for guild in guilds:
                    yield guild

            bot.fetch_guilds = fetch_guilds
            bot._connection.application_id = 42
            await bot.setup_hook()
            guild = discord.Object(id=GUILD_ID)
            names = sorted(command.name for command in bot.tree.get_commands(guild=guild))
            status = bot.tree.get_command("status", guild=guild)
            return bot, names, status

    return asyncio.run(scenario())


def test_commands_are_registered_for_configured_guild_only():
    bot, names, _ = run_setup()

    assert names == [
        "Popraw wpis",
        "Usuń wpis",
        "Zgłoś / Report",
        "dodaj",
        "mod",
        "napisz",
        "napisz-do",
        "ping",
        "pomoc",
        "poradniki",
        "powitania",
        "ranga",
        "role-panel",
        "serwer",
        "status",
        "synchronizuj-role",
        "weryfikacja-panel",
    ]
    assert bot.tree.sync.await_args.kwargs["guild"].id == GUILD_ID


def test_status_is_hidden_from_regular_members():
    _, _, status = run_setup()

    assert status.default_permissions.manage_guild is True


def test_bot_uses_minimal_intents():
    bot, _, _ = run_setup()

    expected = discord.Intents.none()
    expected.guilds = True
    assert bot.intents == expected


def test_missing_access_gives_readable_startup_error():
    forbidden = discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "Missing Access")

    with pytest.raises(StartupError) as error:
        run_setup(sync_error=forbidden, guilds=[SimpleNamespace(name="Inny serwer", id=777)])

    message = str(error.value)
    assert f"DISCORD_GUILD_ID w .env: {GUILD_ID}" in message
    assert "Inny serwer: 777" in message
    assert "client_id=42" in message
    assert "tajny-token" not in message


@pytest.mark.parametrize(("guild_id", "allowed"), [(GUILD_ID, True), (1, False), (None, False)])
def test_interactions_from_other_guilds_are_rejected(guild_id, allowed):
    bot, _, _ = run_setup()
    interaction = SimpleNamespace(guild_id=guild_id)

    assert asyncio.run(bot.tree.interaction_check(interaction)) is allowed


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (app_commands.CheckFailure(), "uprawnień"),
        (app_commands.AppCommandError("sekretny szczegół"), "poszło nie tak"),
    ],
)
def test_command_errors_are_answered_privately_without_details(error, expected):
    bot, _, _ = run_setup()
    interaction = SimpleNamespace(
        command=None,
        user=SimpleNamespace(id=1),
        response=SimpleNamespace(is_done=lambda: False, send_message=AsyncMock()),
    )

    asyncio.run(bot.tree.on_error(interaction, error))

    message = interaction.response.send_message.await_args.args[0]
    assert expected in message
    assert "sekretny" not in message
    assert interaction.response.send_message.await_args.kwargs["ephemeral"] is True


def test_wrong_token_ends_with_code_1_without_leaking_it(monkeypatch, capsys):
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "tajny-token")
    monkeypatch.setenv("DISCORD_GUILD_ID", str(GUILD_ID))
    monkeypatch.setattr(entry, "load_env_file", lambda: False)

    def refuse(self, token, **kwargs):
        raise discord.LoginFailure("Improper token")

    monkeypatch.setattr(AllianceBot, "run", refuse)

    assert entry.main() == 1
    output = capsys.readouterr().out
    assert "odrzucił token" in output
    assert "tajny-token" not in output


def test_formatting():
    assert format_uptime(59) == "0 min"
    assert format_uptime(93784) == "1 d 2 h 3 min"
    assert format_latency(0.0421) == "42 ms"
    assert format_latency(float("nan")) == "brak pomiaru"


def test_memory_is_measured():
    assert rss_bytes() > 0
    assert format_rss().endswith("MB")
