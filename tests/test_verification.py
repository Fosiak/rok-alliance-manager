import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from rok_manager.bot.cogs.verification import (
    DecisionButton,
    PanelView,
    Verification,
    VerificationModal,
    decision_view,
)
from rok_manager.database.connection import MIGRATIONS, open_database
from rok_manager.database.settings import SettingsRepository
from rok_manager.database.verification import (
    VerificationError,
    VerificationRepository,
    VerificationSettings,
)
from rok_manager.services.protection import Protection

ROLE_ID, STAFF_ID, USER_ID, STAFF_USER = 10, 20, 30, 40
OFFICER_ROLE = 14


def fake_role(role_id=ROLE_ID, position=1, managed=False, default=False, **permissions):
    role = MagicMock(id=role_id, position=position, managed=managed)
    role.name = "Członek"
    role.is_default.return_value = default
    role.permissions = discord.Permissions(**permissions)
    role.__ge__ = lambda self, other: self.position >= other.position
    return role


def world(role=None, bot_can_manage=True, staff_role=OFFICER_ROLE, member_roles=()):
    """Serwer z rolą, kanałem administracji i osobą oczekującą na weryfikację."""
    member = MagicMock(
        id=USER_ID, mention=f"<@{USER_ID}>", add_roles=AsyncMock(), send=AsyncMock()
    )
    member.roles = []
    member.display_avatar.url = "https://cdn.example/avatar.png"
    guild = MagicMock()
    guild.owner_id = 1
    guild.name = "Faryzeusze [BZW]"
    guild.me.guild_permissions = discord.Permissions(manage_roles=bot_can_manage)
    guild.me.top_role = fake_role(99, position=5)
    guild.get_role.return_value = role or fake_role()
    guild.fetch_member = AsyncMock(return_value=member)
    channel = MagicMock(send=AsyncMock())
    guild.get_channel.return_value = channel

    def interaction(user_id=USER_ID):
        done = [False]
        item = MagicMock(guild=guild)
        item.user = SimpleNamespace(
            id=user_id,
            mention=f"<@{user_id}>",
            guild=guild,
            roles=[
                SimpleNamespace(id=r, permissions=discord.Permissions.none())
                for r in (member_roles if user_id == USER_ID else [staff_role])
            ],
        )

        async def finish(*args, **kwargs):
            done[0] = True

        item.response.is_done = lambda: done[0]
        item.response.defer = AsyncMock(side_effect=finish)
        item.response.send_message = AsyncMock(side_effect=finish)
        item.response.send_modal = AsyncMock(side_effect=finish)
        item.followup.send = AsyncMock()
        item.edit_original_response = AsyncMock()
        return item

    return SimpleNamespace(guild=guild, member=member, channel=channel, interaction=interaction)


def run(scenario):
    async def main():
        db = await open_database(":memory:")
        try:
            repository = VerificationRepository(db)
            await repository.save_settings(VerificationSettings(ROLE_ID, STAFF_ID))
            settings = SettingsRepository(db)
            await settings.save({"role:r1": 11, "role:r4": OFFICER_ROLE})
            bot = MagicMock(protection=Protection())
            return await scenario(Verification(bot, repository, settings), repository)
        finally:
            await db.close()

    return asyncio.run(main())


def answer(interaction):
    calls = interaction.followup.send.await_args_list
    calls += interaction.response.send_message.await_args_list
    assert all(call.kwargs["ephemeral"] for call in calls)
    return calls[-1].args[0]


def test_approval_grants_only_configured_role():
    async def scenario(cog, repository):
        w = world()
        await cog.submit(w.interaction(), " 12345678 ", "Gracz")
        w.channel.send.assert_awaited_once()
        decision = w.interaction(STAFF_USER)
        await cog.decide(decision, 1, "approve")

        assert w.member.add_roles.await_args.args == (w.guild.get_role.return_value,)
        assert (await repository.get(1)).status == "approved"
        assert decision.edit_original_response.await_args.kwargs["view"] is None

    run(scenario)


def test_approved_person_gets_personal_welcome():
    async def scenario(cog, repository):
        w = world()
        await cog.submit(w.interaction(), "12345678", "Gracz_*")
        w.channel.send.reset_mock()
        await repository.save_welcome_channel(50)
        await cog.decide(w.interaction(STAFF_USER), 1, "approve")

        private = w.member.send.await_args.kwargs["embed"]
        assert r"Gracz\_\*" in private.title
        assert private.fields[1].value == "12345678"
        public = w.channel.send.await_args.kwargs
        assert public["embed"].thumbnail.url == "https://cdn.example/avatar.png"
        assert "12345678" not in str(public["embed"].to_dict())
        mentions = public["allowed_mentions"]
        assert (mentions.everyone, mentions.roles, mentions.users) == (False, False, [w.member])

    run(scenario)


def test_welcome_failure_does_not_undo_approval():
    async def scenario(cog, repository):
        w = world()
        await cog.submit(w.interaction(), "12345678", "Gracz")
        await repository.save_welcome_channel(50)
        response = SimpleNamespace(status=403, reason="Forbidden")
        w.channel.send.side_effect = discord.Forbidden(response, "Missing Access")
        w.member.send.side_effect = discord.Forbidden(response, "Cannot send")
        await cog.decide(w.interaction(STAFF_USER), 1, "approve")

        assert (await repository.get(1)).status == "approved"

    run(scenario)


def test_approval_can_grant_rank():
    async def scenario(cog, repository):
        w = world()
        verified, rank = fake_role(), fake_role(11, position=2)
        w.guild.get_role.side_effect = {ROLE_ID: verified, 11: rank}.get
        await cog.submit(w.interaction(), "12345678", "Gracz")
        # R2 nie jest zapisane, więc nic nie zostaje nadane.
        click = w.interaction(STAFF_USER)
        await cog.decide(click, 1, "r2")
        assert "synchronizuj-role" in answer(click)
        w.member.add_roles.assert_not_awaited()

        await cog.decide(w.interaction(STAFF_USER), 1, "r1")
        assert w.member.add_roles.await_args.args == (verified, rank)
        assert (await repository.get(1)).status == "approved"

    run(scenario)


def test_chosen_language_is_granted_with_approval():
    async def scenario(cog, repository):
        w = world()
        verified, polish = fake_role(), fake_role(16)
        w.guild.get_role.side_effect = {ROLE_ID: verified, 16: polish}.get
        await cog.settings.save({"role:polish": 16})
        await cog.submit(w.interaction(), "12345678", "Gracz", ["polish"])
        await cog.decide(w.interaction(STAFF_USER), 1, "approve")
        assert w.member.add_roles.await_args_list[0].args == (verified, polish)

    run(scenario)


def test_guest_gets_only_guest_role_without_public_welcome():
    async def scenario(cog, repository):
        w = world()
        guest = fake_role(15)
        w.guild.get_role.side_effect = {ROLE_ID: fake_role(), 15: guest}.get
        await cog.settings.save({"role:guest": 15})
        await cog.submit(w.interaction(), "12345678", "Gracz")
        w.channel.send.reset_mock()
        await repository.save_welcome_channel(50)
        await cog.decide(w.interaction(STAFF_USER), 1, "guest")

        assert w.member.add_roles.await_args.args == (guest,)
        w.channel.send.assert_not_awaited()

    run(scenario)


def test_rejection_grants_nothing_and_allows_new_request():
    async def scenario(cog, repository):
        w = world()
        await cog.submit(w.interaction(), "12345678", "Gracz")
        await cog.decide(w.interaction(STAFF_USER), 1, "reject")
        await cog.submit(w.interaction(), "12345678", "Gracz")

        w.member.add_roles.assert_not_awaited()
        assert (await repository.get(1)).status == "rejected"
        assert (await repository.get(2)).status == "pending"

    run(scenario)


def test_member_without_permission_cannot_decide():
    async def scenario(cog, repository):
        w = world(staff_role=ROLE_ID)
        await cog.submit(w.interaction(), "12345678", "Gracz")
        click = w.interaction(STAFF_USER)
        await cog.decide(click, 1, "approve")

        assert "R4 i R5" in answer(click)
        w.member.add_roles.assert_not_awaited()
        assert (await repository.get(1)).status == "pending"

    run(scenario)


def test_second_decision_is_refused():
    async def scenario(cog, _repository):
        w = world()
        await cog.submit(w.interaction(), "12345678", "Gracz")
        await cog.decide(w.interaction(STAFF_USER), 1, "reject")
        late = w.interaction(STAFF_USER)
        await cog.decide(late, 1, "approve")

        assert "już rozpatrzone" in answer(late)
        w.member.add_roles.assert_not_awaited()

    run(scenario)


@pytest.mark.parametrize(
    ("role", "bot_can_manage", "message"),
    [
        (fake_role(administrator=True), True, "ryzykowne"),
        (fake_role(position=9), True, "Przeciągnij"),
        (fake_role(managed=True), True, "zwykłą rolę"),
        (fake_role(), False, "Zarządzanie rolami"),
    ],
)
def test_unsafe_role_is_not_granted(role, bot_can_manage, message):
    async def scenario(cog, repository):
        w = world(role=role, bot_can_manage=bot_can_manage)
        await cog.submit(w.interaction(), "12345678", "Gracz")
        click = w.interaction(STAFF_USER)
        await cog.decide(click, 1, "approve")

        assert message in answer(click)
        w.member.add_roles.assert_not_awaited()
        assert (await repository.get(1)).status == "pending"

    run(scenario)


@pytest.mark.parametrize("governor_id", ["123", "12a45678", "١٢٣٤٥٦٧٨", "1234567890123"])
def test_invalid_governor_id_is_refused(governor_id):
    async def scenario(cog, repository):
        w = world()
        interaction = w.interaction()
        await cog.submit(interaction, governor_id, "Gracz")

        assert "cyfry" in answer(interaction)
        assert await repository.get(1) is None

    run(scenario)


def test_failed_delivery_does_not_block_next_request():
    async def scenario(cog, repository):
        w = world()
        response = SimpleNamespace(status=403, reason="Forbidden")
        w.channel.send.side_effect = [discord.Forbidden(response, "Missing Access"), None]
        await cog.submit(w.interaction(), "12345678", "Gracz")
        await cog.submit(w.interaction(), "12345678", "Gracz")

        assert (await repository.get(1)).status == "cancelled"
        assert (await repository.get(2)).status == "pending"

    run(scenario)


def test_pending_and_taken_governor_ids_are_refused():
    async def scenario(_cog, repository):
        await repository.create(1, "11111111", "A")
        with pytest.raises(VerificationError, match="już czeka"):
            await repository.create(1, "22222222", "A")
        await repository.create(2, "11111111", "B")
        await repository.decide(1, True, STAFF_USER)
        with pytest.raises(VerificationError, match="innej osoby"):
            await repository.decide(2, True, STAFF_USER)
        # Ta sama osoba może wrócić na serwer i zweryfikować się ponownie.
        again = await repository.create(1, "11111111", "A")
        await repository.decide(again.id, True, STAFF_USER)
        assert (await repository.get(1)).status == "replaced"

    run(scenario)


def test_start_opens_form_only_for_unverified():
    async def scenario(cog, _repository):
        new = world().interaction()
        await cog.start(new)
        assert isinstance(new.response.send_modal.await_args.args[0], VerificationModal)

        verified = world(member_roles=[ROLE_ID]).interaction()
        await cog.start(verified)
        verified.response.send_modal.assert_not_awaited()

    run(scenario)


def test_buttons_survive_restart():
    async def scenario(cog, _repository):
        assert PanelView(cog).is_persistent()
        ids = [item.custom_id for item in decision_view(7).children]
        assert ids == [
            f"bzw:verify:{action}:7" for action in ("r1", "r2", "r3", "approve", "guest", "reject")
        ]
        match = DecisionButton.__discord_ui_compiled_template__.fullmatch(ids[0])
        button = await DecisionButton.from_custom_id(None, None, match)
        assert (button.action, button.request_id) == ("r1", 7)

    run(scenario)


def test_migrations_run_once_and_data_survives(tmp_path):
    async def scenario():
        path = tmp_path / "data" / "test.db"
        db = await open_database(path)
        await VerificationRepository(db).create(1, "11111111", "A")
        await db.close()
        db = await open_database(path)
        try:
            async with db.execute("PRAGMA user_version") as cursor:
                assert (await cursor.fetchone())[0] == len(MIGRATIONS)
            assert (await VerificationRepository(db).get(1)).nick == "A"
        finally:
            await db.close()

    asyncio.run(scenario())
