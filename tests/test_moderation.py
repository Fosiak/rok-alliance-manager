import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from test_leader_commands import database_bot
from test_roles_cog import IDS, OWNER, Role, world

from rok_manager.bot.cogs.help import Help
from rok_manager.bot.cogs.messages import Messages
from rok_manager.bot.cogs.moderation import ACTIONS, WRITE_FLAGS, Moderation
from rok_manager.database.verification import VerificationRepository

ALL = discord.Permissions.all()


def run(scenario):
    async def main():
        async with database_bot() as bot:
            bot.user.id = 1000
            await scenario(bot)

    asyncio.run(main())


def person(w, user_id, *keys, extra=()):
    """Member z prawdziwą klasą, bo ochrona zarządu sprawdza typ."""
    member = MagicMock(spec=discord.Member)
    member.id, member.bot, member.guild = user_id, False, w.guild
    member.mention, member.display_name = f"<@{user_id}>", f"gracz{user_id}"
    member.roles = [w.roles[key] for key in keys] + list(extra)
    member.top_role = max(member.roles, key=lambda role: role.position, default=Role("x", 0))
    member.display_avatar.url = "https://cdn.example/a.png"
    member.joined_at = None
    return member


def server():
    w = world()
    w.guild.me.guild_permissions = ALL
    w.guild.kick, w.guild.ban, w.guild.unban = AsyncMock(), AsyncMock(), AsyncMock()
    return w


def click(w, *keys, user_id=5):
    item = MagicMock(guild=w.guild, user=person(w, user_id, *keys))
    done = [False]

    async def finish(*args, **kwargs):
        done[0] = True

    item.response.is_done = lambda: done[0]
    item.response.defer = AsyncMock(side_effect=finish)
    item.response.send_message = AsyncMock(side_effect=finish)
    item.response.send_modal = AsyncMock(side_effect=finish)
    item.followup.send = AsyncMock()
    return item


def answer(item):
    calls = item.response.send_message.await_args_list + item.followup.send.await_args_list
    assert all(call.kwargs["ephemeral"] for call in calls)
    return calls[-1].args[0] if calls[-1].args else calls[-1].kwargs["embed"].description


def call(cog, name, item, *args, **kwargs):
    return getattr(type(cog), name).callback(cog, item, *args, **kwargs)


def test_everyone_important_is_protected():
    async def scenario(bot):
        w, cog = server(), Moderation(bot)
        admin = Role("dev", administrator=True)
        robot = person(w, 20)
        robot.bot = True
        targets = [
            person(w, OWNER),
            person(w, 11, "r4"),
            person(w, 12, "r5"),
            person(w, 13, extra=[admin]),
            person(w, 5),
            robot,
            person(w, 14, extra=[Role("wysoka", 60)]),
        ]
        for target in targets:
            for name in ("warn", "kick", "ban"):
                item = click(w, "r5")
                await call(cog, name, item, target, "powód")
                assert "view" not in item.response.send_message.await_args.kwargs
            assert await cog.cases.history(target.id) == []
        w.guild.kick.assert_not_awaited()
        w.guild.ban.assert_not_awaited()

    run(scenario)


def test_owner_outside_server_cache_cannot_be_banned():
    async def scenario(bot):
        w, cog = server(), Moderation(bot)
        stranger = MagicMock(spec=discord.User, id=OWNER, bot=False)
        assert "chroniona" in await cog.problem(click(w, "r5"), stranger, "ban_members", True)

    run(scenario)


@pytest.mark.parametrize(("rank", "allowed"), [("r5", True), ("r4", False), ("r3", False)])
def test_only_r5_removes_people(rank, allowed):
    async def scenario(bot):
        w, cog, target = server(), Moderation(bot), None
        target = person(w, 7, "r1")
        item = click(w, rank)
        await call(cog, "ban", item, target, "spam", 1)
        view = item.response.send_message.await_args.kwargs.get("view")
        assert (view is not None) is allowed
        w.guild.ban.assert_not_awaited()  # jeszcze bez potwierdzenia
        if allowed:
            assert "sprawa 1" in await view._confirm(click(w, rank))
            assert w.guild.ban.await_args.kwargs["delete_message_seconds"] == 86400
            assert "sprawa" not in await view._confirm(click(w, "r4"))
            assert w.guild.ban.await_count == 1

    run(scenario)


def test_missing_bot_permission_is_explained():
    async def scenario(bot):
        w, cog = server(), Moderation(bot)
        w.guild.me.guild_permissions = discord.Permissions(manage_roles=True)
        target = person(w, 7, "r1")
        item = click(w, "r4")
        choice = SimpleNamespace(name="1 godzina", value=60)
        await call(cog, "timeout", item, target, choice, "spam")
        assert "Wyślij członka na przerwę" in answer(item)
        target.timeout.assert_not_awaited()

    run(scenario)


def test_warnings_are_counted_and_revoked():
    async def scenario(bot):
        w, cog, target = server(), Moderation(bot), None
        target = person(w, 7, "r1", "polish")
        for number in (1, 2, 3):
            item = click(w, "r4")
            await call(cog, "warn", item, target, "spam *x*")
            assert f"Aktywne ostrzeżenia: {number}" in answer(item)
        assert "trzecie" in answer(item)
        private = target.send.await_args.kwargs["embed"]
        assert private.title == "⚠️ Ostrzeżenie"
        assert r"\*x\*" in private.description

        await call(cog, "revoke", click(w, "r4"), 2)
        again = click(w, "r4")
        await call(cog, "revoke", again, 2)
        assert "Nie ma aktywnego" in answer(again)
        assert [case.revoked for case in await cog.cases.history(7)] == [0, 1, 0]
        shown = click(w, "r4")
        await call(cog, "history", shown, target)
        assert "cofnięte" in answer(shown)

    run(scenario)


def text_channel(w, everyone_deny=()):
    channel = MagicMock(spec=discord.TextChannel, id=77, mention="<#77>")
    channel.overwrites = {
        w.guild.default_role: discord.PermissionOverwrite(
            view_channel=False, **dict.fromkeys(everyone_deny, False)
        ),
        w.roles["r1"]: discord.PermissionOverwrite(view_channel=True),
        w.roles["r4"]: discord.PermissionOverwrite(view_channel=True),
    }
    return channel


def locked_world():
    w = server()
    everyone, bot_role = MagicMock(id=99), Role("BZW Bot", 50, managed=True)
    bot_role.id = 1
    w.guild.default_role = everyone
    w.guild.me.roles = [bot_role]
    known = {r.id: r for r in w.roles.values()} | {99: everyone, 1: bot_role}
    w.guild.get_role.side_effect = known.get
    return w, bot_role


def test_lock_is_fully_reversible():
    async def scenario(bot):
        (w, bot_role), cog = locked_world(), Moderation(bot)
        channel = text_channel(w)
        before = {role: value.pair() for role, value in channel.overwrites.items()}
        item = click(w, "r4")
        item.channel = channel
        await call(cog, "lock", item, "kłótnia")

        locked = channel.edit.await_args.kwargs["overwrites"]
        assert locked[w.guild.default_role].send_messages is False
        assert locked[w.guild.default_role].view_channel is False
        for role in (w.roles["r4"], w.roles["r5"], bot_role):
            assert locked[role].send_messages is True
        # Blokada nie może nikomu otworzyć kanału.
        assert locked[w.roles["r5"]].view_channel is None
        assert locked[w.roles["r1"]].pair() == before[w.roles["r1"]]

        channel.overwrites = locked
        item = click(w, "r4")
        item.channel = channel
        await call(cog, "unlock", item)
        restored = channel.edit.await_args.kwargs["overwrites"]
        for role, value in restored.items():
            empty = discord.PermissionOverwrite().pair()
            assert value.pair() == before.get(role, empty)
        assert await cog.cases.load_lock(77) is None

    run(scenario)


def test_read_only_channel_is_not_locked():
    async def scenario(bot):
        (w, _), cog = locked_world(), Moderation(bot)
        item = click(w, "r4")
        item.channel = text_channel(w, WRITE_FLAGS)
        await call(cog, "lock", item, "test")
        item.channel.edit.assert_not_awaited()

    run(scenario)


@pytest.mark.parametrize("scope", [None, "all"])
def test_purge_scope(scope):
    async def scenario(bot):
        w, cog = server(), Moderation(bot)
        item = click(w, "r4")
        item.channel = MagicMock(id=77, purge=AsyncMock(return_value=[1, 2]), mention="<#77>")
        await call(cog, "purge", item, scope)
        item.channel.purge.assert_not_awaited()
        view = item.response.send_message.await_args.kwargs["view"]
        assert "2" in await view._confirm(click(w, "r4"))
        options = item.channel.purge.await_args.kwargs
        assert options["limit"] is None

        def deleted(pinned=False, robot=False):
            message = SimpleNamespace(pinned=pinned, author=SimpleNamespace(bot=robot))
            return options["check"](message)

        assert deleted()
        assert deleted(pinned=True) is (scope == "all")
        assert deleted(robot=True) is (scope == "all")

    run(scenario)


@pytest.mark.parametrize(("user_id", "allowed"), [(5, False), (OWNER, True)])
def test_only_owner_clears_staff_records(user_id, allowed):
    async def scenario(bot):
        w, cog = server(), Moderation(bot)
        await cog.settings.save({"channel:moderation_logs": 88})
        item = click(w, "r5", user_id=user_id)
        item.channel = MagicMock(id=88, mention="<#88>")
        await call(cog, "purge", item)
        assert ("view" in item.response.send_message.await_args.kwargs) is allowed

    run(scenario)


def test_player_is_found_by_governor_id_and_nick():
    async def scenario(bot):
        w, cog = server(), Moderation(bot)
        players = VerificationRepository(bot.db)
        request = await players.create(7, "12345678", "Wielki_Khan")
        await players.decide(request.id, True, 5)
        for text in ("12345678", "khan"):
            item = click(w, "r4")
            await call(cog, "find", item, text)
            assert "<@7>" in answer(item)
        item = click(w, "r4")
        await call(cog, "find", item, "1234")
        assert "Nikogo" in answer(item)

    run(scenario)


# Menu wiadomości


def post(author=1000):
    banner = discord.Embed().set_image(url="https://cdn.example/1/rules.png?x=1")
    message = MagicMock(id=300, embeds=[banner, discord.Embed(title="Stary", description="tekst")])
    message.author.id = author
    message.edit, message.delete = AsyncMock(), AsyncMock()
    return message


def test_leader_edits_only_posts_from_this_bot():
    async def scenario(bot):
        w, cog = server(), Messages(bot)
        for item, message in ((click(w, "r1"), post()), (click(w, "r4"), post(author=2000))):
            await cog.edit(item, message)
            item.response.send_modal.assert_not_awaited()

        item, message = click(w, "r4"), post()
        await cog.edit(item, message)
        modal = item.response.send_modal.await_args.args[0]
        assert [field.default for field in modal.inputs] == ["Stary", "tekst"]
        await modal._submit(click(w, "r4"), "Nowy", "treść")
        sent = message.edit.await_args.kwargs["embeds"]
        assert (sent[1].title, sent[1].description) == ("Nowy", "treść")
        assert sent[0].image.url == "attachment://rules.png"

    run(scenario)


def test_plain_message_and_guide_supplement_can_be_edited():
    async def scenario(bot):
        w, cog = server(), Messages(bot)
        plain = MagicMock(id=301, content="stary", embeds=[], edit=AsyncMock())
        part = MagicMock(id=302, content="", embeds=[discord.Embed(title="Część")])
        part.edit = AsyncMock()
        part.channel = MagicMock(spec=discord.Thread)
        logs = MagicMock(content="", embeds=[discord.Embed(title="Dziennik")])
        for message in (plain, part, logs):
            message.author.id = 1000

        item = click(w, "r4")
        await cog.edit(item, plain)
        await item.response.send_modal.await_args.args[0]._submit(click(w, "r4"), "nowy")
        assert plain.edit.await_args.kwargs["content"] == "nowy"
        item = click(w, "r4")
        await cog.edit(item, part)
        await item.response.send_modal.await_args.args[0]._submit(click(w, "r4"), "Nowa", "x")
        assert part.edit.await_args.kwargs["embeds"][0].title == "Nowa"
        assert await cog.problem(item, logs)

    run(scenario)


def test_delete_needs_confirmation():
    async def scenario(bot):
        w, cog, message = server(), Messages(bot), post()
        item = click(w, "r4")
        item.channel_id = 77
        await cog.delete(item, message)
        message.delete.assert_not_awaited()
        view = item.response.send_message.await_args.kwargs["view"]
        await view._confirm(click(w, "r4"))
        message.delete.assert_awaited_once()

    run(scenario)


def test_report_reaches_staff_channel_with_escaped_text():
    async def scenario(bot):
        w, cog, channel = server(), Messages(bot), MagicMock(send=AsyncMock())
        bot.get_channel.return_value = channel
        message = MagicMock(content="**obraza**", jump_url="link")
        message.author.mention = "<@9>"
        item = click(w, "verified")
        await cog.report(item, message)
        modal = item.response.send_modal.await_args.args[0]
        await modal._submit(click(w, "verified"), "obraża")
        fields = {f.name: f.value for f in channel.send.await_args.kwargs["embed"].fields}
        assert fields["Treść"] == r"\*\*obraza\*\*"

    run(scenario)


# Pomoc


@pytest.mark.parametrize(
    ("keys", "user_id", "fields"), [(("r1", "polish"), 5, 0), (("r4",), 5, 4), ((), OWNER, 5)]
)
def test_help_shows_only_available_commands(keys, user_id, fields):
    async def scenario(bot):
        item = click(server(), *keys, user_id=user_id)
        await call(Help(bot), "show", item)
        embed = item.response.send_message.await_args.kwargs["embed"]
        assert len(embed.fields) == fields
        assert len(embed) <= 6000

    run(scenario)


def test_case_names_cover_every_action():
    assert set(ACTIONS) == {"warn", "timeout", "untimeout", "kick", "ban", "unban"}
    assert IDS["r5"]
