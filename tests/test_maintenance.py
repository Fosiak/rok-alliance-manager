import asyncio
import re
import sqlite3
import tomllib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from test_leader_commands import database_bot

from rok_manager.bot.cogs.maintenance import DAY, Maintenance
from rok_manager.core.config import BotSettings, ConfigError
from rok_manager.database.settings import SettingsRepository

NOW = 1_800_000_000
ROOT = Path(__file__).resolve().parents[1]


def run(scenario, *, public=False, days=3):
    async def main():
        async with database_bot() as bot:
            await SettingsRepository(bot.db).save({"channel:bot_logs": 700})
            bot.settings = SimpleNamespace(renewal_days=days, dev_user_id=99)
            channel = MagicMock(send=AsyncMock())
            channel.permissions_for.return_value = discord.Permissions(view_channel=public)
            bot.get_channel.return_value = channel
            await scenario(Maintenance(bot), channel)

    asyncio.run(main())


def test_backup_is_complete_and_daily(tmp_path):
    async def scenario(cog, channel):
        async def save(*, embed, file):
            (tmp_path / "kopia.db").write_bytes(file.fp.read())

        channel.send.side_effect = save
        await cog.backup(NOW)
        await cog.backup(NOW + DAY - 1)
        assert channel.send.await_count == 1
        copy = sqlite3.connect(tmp_path / "kopia.db")
        row = copy.execute("SELECT value FROM settings WHERE key = 'channel:bot_logs'").fetchone()
        copy.close()
        assert row == ("700",)
        await cog.backup(NOW + DAY)
        assert channel.send.await_count == 2

    run(scenario)


def test_failed_backup_is_repeated():
    async def scenario(cog, channel):
        channel.send.side_effect = [discord.HTTPException(MagicMock(status=500), ""), None]
        with pytest.raises(discord.HTTPException):
            await cog.backup(NOW)
        await cog.backup(NOW + 3600)
        assert channel.send.await_count == 2

    run(scenario)


def test_backup_never_goes_to_public_channel():
    async def scenario(cog, channel):
        await cog.backup(NOW)
        channel.send.assert_not_awaited()

    run(scenario, public=True)


def test_renewal_reminder_every_three_days():
    async def scenario(cog, channel):
        for hours, sent in ((0, 0), (71, 0), (72, 1), (73, 1), (144, 2)):
            await cog.remind(NOW + hours * 3600)
            assert channel.send.await_count == sent
        assert channel.send.await_args.kwargs["content"] == "<@99>"

    run(scenario)


def test_no_reminder_outside_hosting():
    async def scenario(cog, channel):
        await cog.remind(NOW)
        await cog.remind(NOW + 30 * DAY)
        channel.send.assert_not_awaited()

    run(scenario, days=0)


def test_reminder_days_are_validated():
    env = {"DISCORD_BOT_TOKEN": "x", "DISCORD_GUILD_ID": "1"}
    assert BotSettings.from_env(env).renewal_days == 0
    assert BotSettings.from_env(env | {"RENEWAL_REMINDER_DAYS": "3"}).renewal_days == 3
    with pytest.raises(ConfigError, match="RENEWAL_REMINDER_DAYS"):
        BotSettings.from_env(env | {"RENEWAL_REMINDER_DAYS": "trzy"})


def test_hosting_requirements_match_project():
    def names(lines):
        found = (re.match(r"[A-Za-z0-9._-]+", line) for line in lines)
        return {match.group() for match in found if match}

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert names(lines) == names(project["dependencies"])
