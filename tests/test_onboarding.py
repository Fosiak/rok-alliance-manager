import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
from test_leader_commands import database_bot
from test_roles_cog import IDS, world

from rok_manager.bot.cogs.onboarding import STEPS, Onboarding, OnboardingView
from rok_manager.bot.cogs.roles import FINISH_ID, Roles, SelfRoleView
from rok_manager.bot.cogs.verification import Verification
from rok_manager.database.settings import SettingsRepository
from rok_manager.database.verification import VerificationRepository, VerificationSettings
from rok_manager.services.self_roles import SELF_ROLE_GROUPS

CHOICES = {"languages": {"polish"}, "units": {"cavalry"}, "alerts": set()}


def run(scenario):
    async def main():
        async with database_bot() as bot:
            bot.user.id = 1000
            requests, settings = VerificationRepository(bot.db), SettingsRepository(bot.db)
            await requests.save_settings(VerificationSettings(IDS["verified"], 600))
            cogs = {
                "Onboarding": Onboarding(bot),
                "Verification": Verification(bot, requests, settings),
                "Roles": Roles(bot, settings),
            }
            bot.get_cog.side_effect = cogs.get
            await scenario(SimpleNamespace(**cogs, requests=requests, settings=settings), world())

    asyncio.run(main())


def person(w, *keys, user_id=7):
    """Osoba, której role zmieniają się tak jak na Discordzie."""
    member = w.member(user_id, *keys)
    member.send = AsyncMock()
    member.display_avatar = SimpleNamespace(url="https://cdn.example/a.png")

    async def add(*roles, reason):
        member.roles += [role for role in roles if role not in member.roles]

    async def remove(*roles, reason):
        member.roles = [role for role in member.roles if role not in roles]

    member.add_roles.side_effect, member.remove_roles.side_effect = add, remove
    w.guild.fetch_member.return_value = member
    w.guild.name = "Faryzeusze"
    return member


def click(w, user):
    item = w.interaction(user)
    done = [False]

    async def finish(*args, **kwargs):
        done[0] = True

    item.response = SimpleNamespace(
        is_done=lambda: done[0],
        defer=AsyncMock(side_effect=finish),
        send_message=AsyncMock(side_effect=finish),
        edit_message=AsyncMock(side_effect=finish),
        send_modal=AsyncMock(side_effect=finish),
    )
    item.edit_original_response = AsyncMock()
    return item


def owned(member):
    names = {value: key for key, value in IDS.items()}
    return {names[role.id] for role in member.roles}


async def approve(cogs, w, member, action="r1"):
    request = await cogs.requests.create(member.id, "12345678", "Gracz", "polish")
    staff = MagicMock(send=AsyncMock())
    w.guild.get_channel.return_value = staff
    await cogs.Verification.decide(click(w, w.member(5, "r4")), request.id, action)
    return staff


def test_full_path_gives_access_only_at_the_end():
    async def scenario(cogs, w):
        member = person(w)
        await approve(cogs, w, member, "r2")
        assert owned(member) == {"newcomer"}
        assert "Dokończ wejście" in member.send.await_args.kwargs["embed"].description

        item = click(w, member)
        await cogs.Onboarding.begin(item)
        view = item.response.send_message.await_args.kwargs["view"]
        assert view.choices["languages"] == {"polish"}

        done, _ = await cogs.Onboarding.complete(click(w, member), CHOICES)
        assert done
        assert owned(member) == {"verified", "r2", "polish", "alliance_pl", "cavalry"}
        # Drugie kliknięcie niczego nie zmienia.
        done, _ = await cogs.Onboarding.complete(click(w, member), CHOICES)
        assert not done

    run(scenario)


def test_units_are_required():
    async def scenario(cogs, w):
        member = person(w)
        await approve(cogs, w, member)
        done, _ = await cogs.Onboarding.complete(click(w, member), CHOICES | {"units": set()})
        assert not done
        assert owned(member) == {"newcomer"}

    run(scenario)


def test_unverified_person_cannot_finish():
    async def scenario(cogs, w):
        member = person(w)
        item = click(w, member)
        await cogs.Onboarding.begin(item)
        assert "view" not in item.response.send_message.await_args.kwargs
        done, _ = await cogs.Onboarding.complete(click(w, member), CHOICES)
        assert not done
        # Sama rola bez zatwierdzonego zgłoszenia też nie wystarcza.
        member.roles = [w.roles["newcomer"]]
        done, _ = await cogs.Onboarding.complete(click(w, member), CHOICES)
        assert not done
        assert owned(member) == {"newcomer"}

    run(scenario)


def test_guest_skips_role_choice():
    async def scenario(cogs, w):
        member = person(w)
        await approve(cogs, w, member, "guest")
        assert owned(member) == {"guest"}

    run(scenario)


def test_closed_private_messages_use_channel_instead():
    async def scenario(cogs, w):
        member = person(w)
        member.send.side_effect = discord.Forbidden(MagicMock(status=403, reason=""), "")
        channel = await approve(cogs, w, member)
        assert channel.send.await_args.kwargs["content"] == "<@7>"
        assert channel.send.await_args.kwargs["delete_after"]

    run(scenario)


def test_newcomer_cannot_open_channels_with_language_menu():
    async def scenario(cogs, w):
        member = person(w, "newcomer")
        await cogs.Roles.choose(click(w, member), SELF_ROLE_GROUPS[2], {"polish"})
        assert owned(member) == {"newcomer"}

    run(scenario)


def test_verification_button_opens_role_choice_for_newcomer():
    async def scenario(cogs, w):
        item = click(w, person(w, "newcomer"))
        await cogs.Verification.start(item)
        item.response.send_modal.assert_not_awaited()
        assert item.response.send_message.await_args.kwargs["view"]

    run(scenario)


def test_leader_can_let_in_or_remove_stuck_person():
    async def scenario(cogs, w):
        for rank, expected in (("r1", {"r1", "verified"}), ("none", {"verified"}), ("out", set())):
            member = person(w, "newcomer")
            await cogs.Roles.change_rank(click(w, w.member(5, "r4")), member, rank)
            assert owned(member) - {"polish", "english", "alliance_pl", "alliance_en"} == expected

    run(scenario)


def test_steps_require_choice_before_next():
    async def scenario(cogs, w):
        view = OnboardingView(cogs.Onboarding, set())

        def buttons():
            return [item for item in view.children if isinstance(item, discord.ui.Button)]

        assert buttons()[-1].disabled
        view.choices["languages"] = {"english"}
        await view.forward(click(w, person(w)))
        assert view.embed().title == "🏰 Step 2 of 3"
        assert buttons()[-1].disabled
        view.choices["units"] = {"archer"}
        await view.forward(click(w, person(w)))
        assert [b.label for b in buttons()] == ["Back", "Finish"]
        assert not buttons()[-1].disabled
        for step, _ in enumerate(STEPS):
            view.step = step
            view.build()
            assert view.to_components()

    run(scenario)


def panel(cogs, *custom_ids, author=1000):
    row = SimpleNamespace(children=[SimpleNamespace(custom_id=i) for i in custom_ids])
    return MagicMock(author=SimpleNamespace(id=author), components=[row], edit=AsyncMock())


def test_old_panel_gets_finish_button_once():
    async def scenario(cogs, w):
        await cogs.settings.save({"channel:select_roles": 700})
        channel = MagicMock(send=AsyncMock())
        w.guild.get_channel.return_value = channel
        old = panel(cogs, "bzw:selfrole:units")
        new = panel(cogs, "bzw:selfrole:units", FINISH_ID)
        for message, edits, sends in ((old, 1, 0), (new, 0, 0), (None, 0, 1)):

            async def history(limit, message=message):
                if message:
                    yield message

            channel.history = history
            channel.send.reset_mock()
            await cogs.Roles.refresh_panel(w.guild)
            assert channel.send.await_count == sends
            if message:
                assert message.edit.await_count == edits
        assert FINISH_ID in [item.custom_id for item in SelfRoleView(cogs.Roles).children]

    run(scenario)
