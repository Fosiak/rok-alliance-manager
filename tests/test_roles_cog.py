import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from rok_manager.bot.access import access_changes
from rok_manager.bot.cogs.roles import Roles, SelfRoleView
from rok_manager.database.connection import open_database
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import ROLES
from rok_manager.services.protection import Protection
from rok_manager.services.self_roles import SELF_ROLE_GROUPS, SELF_ROLES

OWNER, DEV_USER = 1, 2
KEYS = [spec.key for spec in ROLES if spec.create] + [role.key for role in SELF_ROLES]
IDS = {key: number for number, key in enumerate(KEYS, start=100)}


class Role:
    def __init__(self, key, position=1, managed=False, **permissions):
        names = {s.key: s.name for s in ROLES} | {r.key: r.name for r in SELF_ROLES}
        self.id, self.name = IDS.get(key, 999), names.get(key, key)
        self.position, self.managed = position, managed
        self.permissions = discord.Permissions(**permissions)

    def is_default(self):
        return False

    def __ge__(self, other):
        return self.position >= other.position


def world(**overrides):
    roles = {key: Role(key) for key in KEYS} | overrides
    guild = MagicMock(owner_id=OWNER, roles=list(roles.values()), text_channels=[])
    guild.get_role.side_effect = {role.id: role for role in roles.values()}.get
    guild.get_channel.return_value = None
    guild.fetch_member = AsyncMock(
        return_value=MagicMock(id=0, roles=[], add_roles=AsyncMock(), remove_roles=AsyncMock())
    )
    guild.me.top_role = Role("bot", position=50)
    guild.me.guild_permissions = discord.Permissions(manage_roles=True)

    def member(user_id, *keys, extra=()):
        return SimpleNamespace(
            id=user_id,
            bot=False,
            guild=guild,
            mention=f"<@{user_id}>",
            roles=[roles[key] for key in keys] + list(extra),
            add_roles=AsyncMock(),
            remove_roles=AsyncMock(),
        )

    def interaction(user):
        return SimpleNamespace(
            user=user,
            guild=guild,
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

    return SimpleNamespace(guild=guild, roles=roles, member=member, interaction=interaction)


def run(scenario, saved=IDS):
    async def main():
        db = await open_database(":memory:")
        try:
            settings = SettingsRepository(db)
            await settings.save({f"role:{key}": value for key, value in saved.items()})
            bot = MagicMock(protection=Protection(dev_user_id=DEV_USER))
            return await scenario(Roles(bot, settings), settings)
        finally:
            await db.close()

    return asyncio.run(main())


@pytest.mark.parametrize("actor", ["r4", "r5"])
def test_officer_replaces_rank(actor):
    async def scenario(cog, _settings):
        w = world()
        target = w.member(7, "verified", "r1")
        text = await cog.change_rank(w.interaction(w.member(5, actor)), target, "r2")

        assert "R2" in text
        assert target.add_roles.await_args.args == (w.roles["r2"],)
        assert target.remove_roles.await_args.args == (w.roles["r1"],)

    run(scenario)


@pytest.mark.parametrize("actor", ["r1", "r3", "verified"])
def test_regular_member_cannot_change_ranks(actor):
    async def scenario(cog, _settings):
        w = world()
        target = w.member(7, "r1")
        text = await cog.change_rank(w.interaction(w.member(5, actor)), target, "r3")

        assert "tylko R4 i R5" in text
        target.add_roles.assert_not_awaited()

    run(scenario)


def test_leaders_and_dev_are_protected():
    async def scenario(cog, _settings):
        w = world()
        admin = Role("dev", administrator=True)
        targets = [
            w.member(OWNER),
            w.member(DEV_USER),
            w.member(8, extra=[admin]),
            w.member(9, "r4"),
            w.member(10, "r5"),
        ]
        for target in targets:
            text = await cog.change_rank(w.interaction(w.member(5, "r5")), target, "r1")
            assert "nie zmienia" in text
            target.add_roles.assert_not_awaited()
            target.remove_roles.assert_not_awaited()

    run(scenario)


def test_rank_with_risky_permissions_is_not_granted():
    async def scenario(cog, _settings):
        w = world(r2=Role("r2", manage_guild=True))
        target = w.member(7)
        text = await cog.change_rank(w.interaction(w.member(5, "r4")), target, "r2")

        assert "nie są gotowe" in text
        target.add_roles.assert_not_awaited()

    run(scenario)


def test_self_roles_change_only_their_group():
    async def scenario(cog, _settings):
        w = world()
        user = w.member(7, "verified", "r1", "infantry", "polish")
        await cog.choose(w.interaction(user), SELF_ROLE_GROUPS[0], {"cavalry"})

        assert user.add_roles.await_args.args == (w.roles["cavalry"],)
        assert user.remove_roles.await_args.args == (w.roles["infantry"],)

    run(scenario)


def test_self_roles_refuse_role_with_power():
    async def scenario(cog, _settings):
        w = world(cavalry=Role("cavalry", administrator=True))
        user = w.member(7)
        await cog.choose(w.interaction(user), SELF_ROLE_GROUPS[0], {"cavalry"})

        user.add_roles.assert_not_awaited()

    run(scenario)


def test_sync_saves_ids_and_reports_missing():
    async def scenario(cog, settings):
        w = world()
        w.guild.roles.remove(w.roles["r3"])
        interaction = w.interaction(w.member(OWNER))
        await cog.sync_roles.callback(cog, interaction)

        saved = await settings.load("role:")
        assert saved["r5"] == IDS["r5"]
        assert "r3" not in saved
        assert "R3・Veteran" in interaction.response.send_message.await_args.args[0]

    run(scenario, saved={})


def test_panel_survives_restart():
    async def scenario(cog, _settings):
        assert SelfRoleView(cog).is_persistent()

    run(scenario)


@pytest.mark.parametrize(
    ("owned", "add", "remove"),
    [
        (("verified", "polish"), set(), set()),
        (("verified",), {"polish", "english"}, set()),
        (("r1", "polish"), {"alliance_pl"}, set()),
        (("r1", "english", "alliance_pl"), {"alliance_en"}, {"alliance_pl"}),
        (("verified", "polish", "alliance_pl"), set(), {"alliance_pl"}),
        (("polish", "alliance_pl"), set(), {"polish", "alliance_pl"}),
        (("guest",), set(), set()),
        ((), set(), set()),
    ],
)
def test_language_access_needs_verification_and_rank(owned, add, remove):
    assert access_changes({IDS[key] for key in owned}, IDS) == (add, remove)


def test_removing_access_takes_every_role():
    async def scenario(cog, _settings):
        w = world()
        target = w.member(7, "verified", "r2", "polish")
        w.guild.fetch_member.return_value = after = w.member(7, "polish", "alliance_pl")
        text = await cog.change_rank(w.interaction(w.member(5, "r4")), target, "out")

        assert "bez dostępu" in text
        assert set(target.remove_roles.await_args.args) == {w.roles["verified"], w.roles["r2"]}
        assert set(after.remove_roles.await_args.args) == {
            w.roles["polish"],
            w.roles["alliance_pl"],
        }

    run(scenario)


def test_self_roles_never_include_ranks():
    ranks = {spec.name for spec in ROLES}
    assert not ranks & {role.name for role in SELF_ROLES}
