import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from test_roles_cog import IDS, OWNER, Role, world

from rok_manager.bot.cogs.events import (
    Announcement,
    Events,
    event_view,
    refreshed,
    signup_embed,
)
from rok_manager.bot.cogs.publishing import (
    BANNERS,
    KINDS,
    MAX_TEXT,
    Draft,
    DraftModal,
    Publishing,
    draft_embeds,
    parse_start,
)
from rok_manager.bot.cogs.server_admin import ACCESS, ServerAdmin, full_name
from rok_manager.bot.confirm import ConfirmView
from rok_manager.bot.language import pick
from rok_manager.database.connection import open_database
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import CATEGORIES
from rok_manager.services.protection import Protection
from rok_manager.services.translator import Translator

FUTURE = 4_000_000_000
CHANNEL_KEYS = {ch.key for c in CATEGORIES for ch in c.channels}


@asynccontextmanager
async def database_bot():
    db = await open_database(":memory:")
    try:
        await SettingsRepository(db).save(
            {f"role:{key}": value for key, value in IDS.items()}
            | {
                "channel:gift_codes": 500,
                "channel:gift_codes_en": 510,
                "channel:events": 501,
                "channel:game_guides": 502,
            }
        )
        bot = MagicMock(db=db, protection=Protection())
        bot.get_channel.return_value = None
        yield bot
    finally:
        await db.close()


def run(scenario):
    async def main():
        async with database_bot() as bot:
            await scenario(bot)

    asyncio.run(main())


def click(w, *roles, user_id=5):
    item = w.interaction(w.member(user_id, *roles))
    item.message = MagicMock(embeds=[])
    item.response.edit_message = AsyncMock()
    item.edit_original_response = AsyncMock()
    return item


# Treści


def test_templates_point_to_existing_channels_and_banners():
    for kind in KINDS.values():
        assert kind.channel in CHANNEL_KEYS
        assert not kind.banner or (BANNERS / f"{kind.banner}.png").is_file()
        assert kind.alert is None or kind.alert in IDS


@pytest.mark.parametrize("key", KINDS)
def test_form_fits_discord_limits(key):
    async def scenario():
        for translate in (True, False):
            payload = DraftModal(MagicMock(), Draft(key, translate=translate)).to_dict()
            assert len(payload["title"]) <= 45
            languages = 1 if translate else 2
            source = bool(KINDS[key].tags) or key == "supplement"
            assert len(payload["components"]) == languages * (2 - KINDS[key].plain) + source
            assert all(len(item["label"]) <= 45 for item in payload["components"])

    asyncio.run(scenario())


def test_longest_preview_fits_embed_limit():
    draft = Draft("guide", False, "a" * 90, "b" * MAX_TEXT, "c" * 90, "d" * MAX_TEXT, "e" * 300)
    signup = signup_embed(FUTURE, {"yes": [], "maybe": [], "no": []}, "pl")
    embeds = [*draft_embeds(draft, "pl"), *draft_embeds(draft, "en")[1:], signup]
    assert sum(map(len, embeds)) <= 6000


def test_user_text_is_not_treated_as_a_template():
    embeds = draft_embeds(Draft("announcement", False, "T", "{rules} {0.__class__}"), "pl")
    assert embeds[1].description == "{rules} {0.__class__}"
    assert len(embeds) == 2


def shown(item):
    return item.edit_original_response.await_args.kwargs


def test_translation_is_added_to_preview_and_can_be_corrected():
    async def scenario(bot):
        bot.translator.translate = AsyncMock(return_value=("Title", "Text"))
        cog, item = Publishing(bot), click(world(), "r4")
        await cog.preview(item, Draft("announcement", title_pl="Tytuł", text_pl="Treść"))

        assert [e.title for e in shown(item)["embeds"][1:]] == ["Tytuł", "Title"]
        assert "PL i EN" in shown(item)["content"]
        modal = shown(item)["view"]._edit()
        assert modal.inputs["title_en"].default == "Title"

    run(scenario)


@pytest.mark.parametrize(("both", "translate"), [(False, True), (True, False)])
def test_translation_is_skipped_on_request(both, translate):
    async def scenario(bot):
        bot.translator.translate = AsyncMock()
        draft = Draft("announcement", title_en="T", language="en", both=both, translate=translate)
        await Publishing(bot).preview(item := click(world(), "r4"), draft)
        bot.translator.translate.assert_not_awaited()
        assert "**EN**" in shown(item)["content"]

    run(scenario)


def test_failed_translation_offers_manual_form():
    async def scenario(bot):
        bot.translator = Translator("")
        draft = Draft("announcement", title_pl="Tytuł", text_pl="Treść")
        await Publishing(bot).preview(item := click(world(), "r4"), draft)
        assert "Brak klucza DeepL" in shown(item)["content"]
        assert "title_en" in shown(item)["view"]._edit().inputs

    run(scenario)


def test_translator_keeps_layout_and_game_terms():
    async def scenario():
        translator = Translator("klucz")
        sent = []

        async def fake(texts, source, target, context):
            sent.extend(texts)
            return [text.replace("zbieraj", "save") for text in texts]

        translator._request = fake
        text = "**I.** zbieraj na More Than Gems & VIP\n\n```\nzbieraj\n```\n<#123>"
        title, result = await translator.translate("zbieraj", text, "en")
        assert title == "save"
        assert result == "**I.** save na More Than Gems & VIP\n\n```\nzbieraj\n```\n<#123>"
        assert len(sent) == 2
        assert "<b><x>I.</x></b>" in sent[1]
        assert "<x>More Than Gems</x>" in sent[1]

    asyncio.run(scenario())


def test_start_is_utc_and_in_the_future():
    now = datetime(2026, 12, 27, 12, tzinfo=UTC)
    assert parse_start("30.12.2026 19:00", now) == 1798657200
    for wrong in ("2026-12-30", "27.12.2026 11:00", "30.12.2028 19:00"):
        with pytest.raises(ValueError):
            parse_start(wrong, now)


@pytest.mark.parametrize(
    ("roles", "allowed"), [(("r4",), True), (("r5",), True), (("r3",), False), ((), False)]
)
def test_only_leaders_use_commands(roles, allowed):
    async def scenario(bot):
        for cog in (Publishing(bot), ServerAdmin(bot)):
            assert await cog.interaction_check(click(world(), *roles)) is allowed

    run(scenario)


def test_owner_can_use_commands():
    async def scenario(bot):
        assert await Publishing(bot).interaction_check(click(world(), user_id=OWNER))

    run(scenario)


def test_code_is_published_and_pings_only_its_role():
    async def scenario(bot):
        w = world()
        role = w.roles["alert_codes"]
        role.mention, role.edit = "<@&1>", AsyncMock()
        channel = MagicMock(send=AsyncMock(return_value=MagicMock(jump_url="link-pl")))
        other = MagicMock(send=AsyncMock(return_value=MagicMock(jump_url="link-en")))
        w.guild.get_channel.side_effect = {500: channel, 510: other}.get
        draft = Draft("code", True, "Kod", "x", "Code", "x")
        text = await Publishing(bot).publish(click(w, "r4"), draft)

        assert "link-pl" in text
        assert "link-en" in text
        assert other.send.await_args.kwargs["embeds"][1].title == "Code"
        sent = channel.send.await_args.kwargs
        assert sent["allowed_mentions"].roles == [role]
        assert sent["allowed_mentions"].everyone is False
        assert [c.kwargs["mentionable"] for c in role.edit.await_args_list] == [True, False]

    run(scenario)


def test_role_stops_being_mentionable_after_failed_send():
    async def scenario(bot):
        w = world()
        role = w.roles["alert_codes"]
        role.mention, role.edit = "<@&1>", AsyncMock()
        channel = MagicMock(send=AsyncMock(side_effect=RuntimeError))
        w.guild.get_channel.side_effect = {500: channel}.get
        with pytest.raises(RuntimeError):
            await Publishing(bot).publish(click(w, "r4"), Draft("code", True, "K", "x"))
        assert role.edit.await_args.kwargs["mentionable"] is False

    run(scenario)


def test_demoted_person_cannot_publish_old_preview():
    async def scenario(bot):
        w = world()
        assert "tylko R4" in await Publishing(bot).publish(click(w, "r1"), Draft("code"))

    run(scenario)


def test_guide_gets_tags():
    async def scenario(bot):
        w = world()
        forum = MagicMock(spec=discord.ForumChannel)
        forum.available_tags = [discord.ForumTag(name=n) for n in ("City", "PL", "EN", "KvK 1")]
        created = MagicMock()
        created.thread.jump_url = "link"
        forum.create_thread = AsyncMock(return_value=created)
        w.guild.get_channel.side_effect = {502: forum}.get
        draft = Draft("guide", title_pl="T", tags=(("City", "City"),))
        await Publishing(bot).publish(click(w, "r5"), draft)
        tags = forum.create_thread.await_args.kwargs["applied_tags"]
        assert [tag.name for tag in tags] == ["City", "PL"]

    run(scenario)


def place(kind, number, parent=None, writable=True):
    channel = MagicMock(spec=kind, id=number, parent_id=parent)
    channel.name = f"Poradnik {number}"
    channel.send = AsyncMock(return_value=MagicMock(jump_url=f"link-{number}"))
    channel.permissions_for.return_value = discord.Permissions(
        view_channel=True, send_messages=writable, send_messages_in_threads=writable
    )
    return channel


def with_places(w, *places):
    w.guild.get_channel_or_thread.side_effect = {p.id: p for p in places}.get
    w.guild.threads = [p for p in places if isinstance(p, discord.Thread)]
    w.guild.get_channel.side_effect = lambda _id: None


async def opened(cog, command, item, **options):
    """Uruchamia komendę i zwraca wpis przekazany do formularza."""
    await getattr(Publishing, command).callback(cog, item, **options)
    return item.response.send_modal.await_args.args[0].draft


def test_plain_message_goes_to_chosen_channel_without_mentions():
    async def scenario(bot):
        w, cog = world(), Publishing(bot)
        general = place(discord.TextChannel, 700)
        with_places(w, general)
        item = click(w, "r4")
        item.response.send_modal = AsyncMock()
        draft = await opened(cog, "write", item, kanal=SimpleNamespace(id=700))
        assert not draft.both
        text = await cog.publish(click(w, "r4"), replace(draft, text_pl="Cześć @everyone"))
        assert "link-700" in text
        sent = general.send.await_args
        assert sent.args == ("Cześć @everyone",)
        assert sent.kwargs["files"] == []
        assert sent.kwargs["allowed_mentions"].everyone is False

    run(scenario)


def test_message_on_language_channel_goes_to_both():
    async def scenario(bot):
        w, cog = world(), Publishing(bot)
        polish, english = place(discord.TextChannel, 500), place(discord.TextChannel, 510)
        with_places(w, polish, english)
        bot.translator.translate = AsyncMock(return_value=("", "Hello"))
        item = click(w, "r4")
        item.response.send_modal, item.channel_id = AsyncMock(), 510
        draft = await opened(cog, "write", item, jezyk="pl")
        translated = await cog._translated(replace(draft, text_pl="Cześć"))
        await cog.publish(click(w, "r4"), translated)
        assert polish.send.await_args.args == ("Cześć",)
        assert english.send.await_args.args == ("Hello",)
        # Bez drugiej wersji decyduje wybrany kanał, a nie język.
        alone = await opened(cog, "write", item, jezyk="pl", oba=False)
        assert alone.places == (("pl", 510),)

    run(scenario)


def test_leader_cannot_write_where_they_have_no_access():
    async def scenario(bot):
        w = world()
        with_places(w, place(discord.TextChannel, 700, writable=False))
        item = click(w, "r4")
        item.response.send_modal, item.channel_id = AsyncMock(), 700
        await Publishing.write.callback(Publishing(bot), item)
        item.response.send_modal.assert_not_awaited()

    run(scenario)


def test_supplement_reaches_both_guide_versions():
    async def scenario(bot):
        w, cog = world(), Publishing(bot)
        await cog.settings.save({"channel:game_guides_en": 512})
        polish = place(discord.Thread, 900, parent=502)
        english = place(discord.Thread, 910, parent=512)
        with_places(w, polish, english, place(discord.Thread, 920, parent=1))
        item = click(w, "r4")
        item.response.send_modal = AsyncMock()

        names = [c.name for c in await cog.suggest_guides(item, "poradnik")]
        assert names == ["[PL] Poradnik 900", "[EN] Poradnik 910"]
        assert await cog.suggest_guides(click(w, "r1"), "") == []

        single = await opened(cog, "supplement", item, poradnik="900")
        assert (single.both, single.places) == (False, (("pl", 900),))
        await opened(cog, "supplement", item, poradnik="900", druga_wersja="910")
        # Para została zapamiętana, więc działa też od strony wersji EN.
        draft = await opened(cog, "supplement", item, poradnik="910")
        assert draft.language == "en"
        assert dict(draft.places) == {"pl": 900, "en": 910}

        full = replace(draft, title_en="Part 2", text_en="x", title_pl="Część 2", text_pl="y")
        await cog.publish(click(w, "r4"), full)
        assert polish.send.await_args.kwargs["embeds"][0].title == "Część 2"
        assert english.send.await_args.kwargs["embeds"][0].title == "Part 2"

    run(scenario)


@pytest.mark.parametrize("value", ["abc", "920", "1"])
def test_supplement_needs_existing_guide(value):
    async def scenario(bot):
        w = world()
        with_places(w, place(discord.Thread, 920, parent=1))
        item = click(w, "r4")
        item.response.send_modal = AsyncMock()
        await Publishing.supplement.callback(Publishing(bot), item, value)
        item.response.send_modal.assert_not_awaited()

    run(scenario)


def test_new_guide_versions_are_paired():
    async def scenario(bot):
        w, cog = world(), Publishing(bot)
        await cog.settings.save({"channel:game_guides_en": 512})
        forums = {}
        for number, thread in ((502, 900), (512, 910)):
            created = MagicMock()
            created.thread.id, created.thread.jump_url = thread, "link"
            forums[number] = MagicMock(spec=discord.ForumChannel, available_tags=[])
            forums[number].create_thread = AsyncMock(return_value=created)
        w.guild.get_channel.side_effect = forums.get
        await cog.publish(click(w, "r5"), Draft("guide", title_pl="T", title_en="T"))
        assert await cog.settings.load("guide:") == {"900": 910}

    run(scenario)


def recipient(w, *roles):
    person = MagicMock(spec=discord.Member, id=7, bot=False, mention="<@7>")
    person.guild = MagicMock(icon=None)
    person.guild.name = "Faryzeusze"
    person.send = AsyncMock()
    person.roles = [w.roles[key] for key in roles]
    return person


@pytest.mark.parametrize(("signed", "name"), [(True, "Wódz"), (False, "R4 / R5")])
def test_private_message_is_previewed_and_sent_once_confirmed(signed, name):
    async def scenario(bot):
        w, cog, item = world(), Publishing(bot), click(world(), "r4")
        person = recipient(w)
        item.user.display_name = "Wódz"
        item.response.send_modal = AsyncMock()
        draft = await opened(cog, "write_private", item, osoba=person, podpis=signed)
        preview = click(w, "r4")
        await cog.preview(preview, replace(draft, title_pl="Brawo", text_pl="Dobra robota"))
        assert "<@7>" in shown(preview)["content"]
        person.send.assert_not_awaited()

        confirm = shown(preview)["view"]._confirm
        assert "R4" in await confirm(click(w, "r1"))
        person.send.assert_not_awaited()
        assert "Wysłano" in await confirm(click(w, "r4"))
        banner, body = person.send.await_args.kwargs["embeds"]
        assert banner.image.url == "attachment://leadership.png"
        assert (body.title, body.author.name) == ("Brawo", "Faryzeusze")
        assert name in body.fields[0].name

    run(scenario)


@pytest.mark.parametrize(
    ("roles", "language", "version", "expected"),
    [
        (("english",), "pl", None, ["Title"]),
        (("polish",), "pl", None, ["Tytuł"]),
        (("polish",), "en", None, ["Tytuł"]),
        (("polish", "english"), "pl", None, ["Tytuł"]),
        ((), "pl", None, ["Tytuł"]),
        ((), "pl", "translated", ["Title"]),
        (("english",), "pl", "own", ["Tytuł"]),
        (("english",), "pl", "both", ["Tytuł", "Title"]),
    ],
)
def test_private_message_matches_recipient_language(roles, language, version, expected):
    async def scenario(bot):
        w, cog = world(), Publishing(bot)
        person, item = recipient(w, *roles), click(w, "r4")
        item.user.display_name = "Wódz"
        item.response.send_modal = AsyncMock()
        titles = {"pl": ("Tytuł", "Treść"), "en": ("Title", "Text")}
        bot.translator.translate = AsyncMock(side_effect=lambda _t, _x, target: titles[target])
        draft = await opened(
            cog, "write_private", item, osoba=person, jezyk=language, wersja=version
        )
        title, text = titles[language]
        draft = replace(draft, **{f"title_{language}": title, f"text_{language}": text})
        preview = click(w, "r4")
        await cog.preview(preview, draft)
        assert "Wysłano" in await shown(preview)["view"]._confirm(click(w, "r4"))
        sent = person.send.await_args.kwargs["embeds"][1:]
        assert [e.title for e in sent] == [e.title for e in shown(preview)["embeds"][1:]]
        assert [e.title for e in sent] == expected

    run(scenario)


def test_failed_translation_never_sends_polish_text_instead():
    async def scenario(bot):
        bot.translator = Translator("")
        w, cog = world(), Publishing(bot)
        person, preview = recipient(w, "english"), click(w, "r4")
        draft = Draft(
            "dm_info", title_pl="T", text_pl="x", recipient=person, only_translation=True
        )
        await cog.preview(preview, draft)
        assert "Brakuje wersji EN" in shown(preview)["content"]
        view = shown(preview)["view"]
        assert view.accept not in view.children
        assert "title_en" in view._edit().inputs
        assert "nic nie wysłano" in await cog.publish(click(w, "r4"), draft)
        person.send.assert_not_awaited()

    run(scenario)


def test_closed_private_messages_are_explained():
    async def scenario(bot):
        w = world()
        person = recipient(w)
        person.send.side_effect = discord.Forbidden(MagicMock(status=403, reason=""), "")
        draft = Draft("dm_info", title_pl="T", text_pl="x", recipient=person, signature="W")
        assert "nic nie wysłano" in await Publishing(bot).publish(click(w, "r4"), draft)

    run(scenario)


def test_double_click_runs_once():
    async def scenario():
        confirm = AsyncMock(return_value="ok")
        view = ConfirmView(confirm)
        w = world()
        await view.accept.callback(click(w))
        await view.accept.callback(click(w))
        assert confirm.await_count == 1
        assert "Popraw" not in [item.label for item in view.children]

    asyncio.run(scenario())


# Wydarzenia


async def two_channel_event(bot):
    """Wydarzenie na kanałach 501 (PL, wiadomość 900) i 511 (EN, wiadomość 910)."""
    cog, channels = Events(bot), {}
    for number, message in ((501, 900), (511, 910)):
        sent = MagicMock(id=message, embeds=[discord.Embed()], edit=AsyncMock())
        channels[number] = MagicMock(
            id=number, send=AsyncMock(return_value=sent), fetch_message=AsyncMock(return_value=sent)
        )
    items = [
        Announcement(channels[501], "pl", "Fort PL", [discord.Embed()], {}),
        Announcement(channels[511], "en", "Fort EN", [discord.Embed()], {}),
    ]
    await cog.publish(FUTURE, 5, items)
    bot.get_channel.side_effect = channels.get
    return cog, channels


def press(w, *roles, channel, message, user_id=7):
    item = click(w, *roles, user_id=user_id)
    item.channel_id, item.message.id = channel, message
    return item


def test_signup_is_shared_between_languages_and_reminds_once():
    async def scenario(bot):
        w = world()
        cog, channels = await two_channel_event(bot)
        await cog.press(press(w, "r1", channel=501, message=900), 1, "yes")
        await cog.press(press(w, "r1", channel=501, message=900), 1, "maybe")
        await cog.press(press(w, "r1", channel=511, message=910, user_id=8), 1, "yes")
        await cog.press(press(w, "r1", channel=511, message=910, user_id=9), 1, "no")
        assert await cog.repository.answers(1) == {"yes": [8], "maybe": [7], "no": [9]}
        polish = channels[501].send.return_value.edit.await_args.kwargs["embeds"][-1]
        assert polish.title == "📋 Zapisy"
        assert "<@8>" in polish.fields[0].value

        for channel in channels.values():
            channel.send.reset_mock()
        await cog.send_reminders(FUTURE - 3600)
        channels[501].send.assert_not_awaited()
        await cog.send_reminders(FUTURE - 60)
        await cog.send_reminders(FUTURE - 30)
        for number, person, title in ((501, "<@7>", "⏰ Fort PL"), (511, "<@8>", "⏰ Fort EN")):
            assert channels[number].send.await_count == 1
            sent = channels[number].send.await_args.kwargs
            assert (sent["content"], sent["embed"].title) == (person, title)

    run(scenario)


def test_only_leader_cancels_event_in_both_languages():
    async def scenario(bot):
        w = world()
        cog, channels = await two_channel_event(bot)
        await cog.press(press(w, "r1", channel=501, message=900), 1, "cancel")
        assert (await cog.repository.get(1)).status == "open"
        await cog.press(press(w, "r4", channel=501, message=900), 1, "cancel")
        assert (await cog.repository.get(1)).status == "cancelled"
        other = channels[511].send.return_value.edit.await_args.kwargs
        assert (other["embeds"][-1].title, other["view"]) == ("❌ Cancelled", None)
        late = press(w, "r1", channel=501, message=900)
        await cog.press(late, 1, "yes")
        late.response.edit_message.assert_not_awaited()

    run(scenario)


def test_banner_stays_inside_embed_after_signup():
    banner = discord.Embed().set_image(url="https://cdn.example/1/2/events.png?ex=1")
    last = discord.Embed(title="nowe")
    result = refreshed([banner, discord.Embed(title="stare")], last)
    assert result[0].image.url == "attachment://events.png"
    assert result[1:] == [last]


def test_event_buttons_survive_restart():
    async def scenario():
        assert event_view(3).is_persistent()

    asyncio.run(scenario())


# Kanały


def test_names_follow_server_style():
    assert full_name("rally  plan", "⚔️") == "⚔️・rally plan"
    assert full_name("wojna", "⚔️", category=True) == "⚔️ WOJNA"


def server_world():
    w = world()
    for name, number in (("BZW Bot", 1), ("BZW Admin", 2)):
        bot_role = Role(name, position=50, managed=True)
        bot_role.id = number
        w.guild.roles.append(bot_role)
    w.guild.default_role = MagicMock(id=99)
    w.guild.categories = []
    return w


@pytest.mark.parametrize("access", ACCESS)
def test_templates_never_open_channel_to_everyone(access):
    async def scenario(bot):
        w = server_world()
        overwrites = await ServerAdmin(bot)._overwrites(w.guild, access)
        by_id = {target.id: value for target, value in overwrites.items()}
        assert by_id[99].view_channel is False
        assert by_id[1].view_channel and by_id[2].view_channel
        risky = ("manage_channels", "manage_roles", "mention_everyone", "administrator")
        assert not any(getattr(v, name) for v in overwrites.values() for name in risky)
        assert (IDS["guest"] in by_id) is (access == "community")

    run(scenario)


def test_missing_rank_stops_channel_creation():
    async def scenario(bot):
        w = server_world()
        w.guild.get_role.side_effect = lambda _id: None
        assert await ServerAdmin(bot)._overwrites(w.guild, "alliance") is None

    run(scenario)


def test_leader_cannot_add_channel_to_hidden_category():
    async def scenario(bot):
        w = server_world()
        category = MagicMock(channels=[])
        category.permissions_for.return_value = discord.Permissions.none()
        item = click(w, "r5")
        kind = SimpleNamespace(value="text")
        await ServerAdmin.channel.callback(ServerAdmin(bot), item, "test", category, kind)
        assert "Nie masz dostępu" in item.response.send_message.await_args.args[0]
        w.guild.create_text_channel.assert_not_called()

    run(scenario)


# Język


@pytest.mark.parametrize(
    ("roles", "expected"),
    [(("polish",), "tak"), (("english",), "yes"), ((), "tak / yes"),
     (("polish", "english"), "tak / yes")],
)  # fmt: skip
def test_reply_language_follows_role(roles, expected):
    assert pick(world().member(7, *roles), IDS, "tak", "yes") == expected
