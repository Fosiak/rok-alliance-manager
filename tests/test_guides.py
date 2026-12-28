import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from test_leader_commands import click, database_bot, place, shown, with_places
from test_roles_cog import world

from rok_manager.bot.cogs.guides import Guides
from rok_manager.bot.cogs.publishing import GUIDE_PL, Publishing, draft_embeds, suggestions
from rok_manager.services.translator import TranslationError

WORDS = {"Ekwipunek": "Equipment", "Zbroja": "Armour"}


def forum(number, *names):
    """Forum, które jak Discord nadaje ID nowym tagom."""
    channel = MagicMock(spec=discord.ForumChannel, id=number)
    channel.available_tags = []

    def store(tags):
        for tag in tags:
            tag.id = tag.id or 1000 + sum(ord(c) for c in tag.name)
        channel.available_tags = tags

    store([discord.ForumTag(name=name) for name in names])

    async def edit(available_tags, reason):
        assert len(available_tags) <= 20
        store(list(available_tags))
        return channel

    channel.edit = AsyncMock(side_effect=edit)
    thread = MagicMock()
    thread.thread.id, thread.thread.jump_url = number * 10, "link"
    channel.create_thread = AsyncMock(return_value=thread)
    return channel


def run(scenario, *names):
    async def main():
        async with database_bot() as bot:
            w = world()
            names_ = names or ("City", "PL", "EN")
            forums = {502: forum(502, *names_), 512: forum(512, *names_)}
            w.guild.get_channel.side_effect = forums.get

            async def translate(title, text, target):
                if title not in WORDS:
                    raise TranslationError("brak")
                return WORDS[title], text

            bot.translator.translate = AsyncMock(side_effect=translate)
            await Publishing(bot).settings.save({"channel:game_guides_en": 512})
            await scenario(bot, w, forums[502], forums[512])

    asyncio.run(main())


def leader(w):
    item = click(w, "r4")
    done = [False]

    async def finish(*args, **kwargs):
        done[0] = True

    item.response.is_done = lambda: done[0]
    item.response.defer = AsyncMock(side_effect=finish)
    item.response.send_modal = AsyncMock(side_effect=finish)
    item.followup.send = AsyncMock()
    return item


async def write_guide(cog, w, kind, *tags, **options):
    item = leader(w)
    await Publishing.guide.callback(cog, item, kind, *tags, **options)
    return item


def names(channel):
    return [tag.name for tag in channel.available_tags]


def test_new_kind_and_tag_are_created_only_after_confirmation():
    async def scenario(bot, w, polish, english):
        cog = Publishing(bot)
        item = await write_guide(cog, w, "Zbroja", "city", "Ekwipunek")
        modal = item.response.send_modal.await_args.args[0]
        assert modal.inputs["text_pl"].default == GUIDE_PL
        draft = modal.draft

        filled = replace(draft, title_pl="T", text_pl="x", title_en="T", text_en="x")
        preview = leader(w)
        await cog.preview(preview, filled)
        text = shown(preview)["content"]
        assert "Nowy rodzaj: **Zbroja** (EN: Armour)" in text
        assert "Nowe tagi PL: **Ekwipunek**" in text
        assert "Nowe tagi EN: **Equipment**" in text
        polish.edit.assert_not_awaited()
        assert await cog.catalog.repository.kinds() == []

        await shown(preview)["view"]._confirm(leader(w))
        assert names(polish) == ["City", "PL", "EN", "Ekwipunek"]
        assert names(english) == ["City", "PL", "EN", "Equipment"]
        for channel, own in ((polish, ["City", "Ekwipunek", "PL"]), (english, None)):
            sent = channel.create_thread.await_args.kwargs
            assert all(tag.id for tag in sent["applied_tags"])
            if own:
                assert [tag.name for tag in sent["applied_tags"]] == own
        assert english.create_thread.await_args.kwargs["embeds"][1].author.name == "📘 Armour"
        [kind] = await cog.catalog.repository.kinds()
        assert (kind.name_pl, kind.name_en) == ("Zbroja", "Armour")

        # Drugi raz nic nowego nie powstaje, także od strony angielskiej.
        again = await write_guide(cog, w, "armour", "equipment", jezyk="en")
        second = again.response.send_modal.await_args.args[0].draft
        assert second.custom.id == kind.id
        assert second.tags == (("Ekwipunek", "Equipment"),)

    run(scenario)


def test_full_forum_refuses_new_tag():
    async def scenario(bot, w, polish, english):
        cog = Publishing(bot)
        item = await write_guide(cog, w, "Poradnik o grze", "Nowy")
        item.response.send_modal.assert_not_awaited()
        assert "usun-tag" in item.response.send_message.await_args.args[0]
        item = await write_guide(cog, w, "Poradnik o grze", "t1")
        item.response.send_modal.assert_awaited_once()

    run(scenario, *(f"t{number}" for number in range(20)))


def test_suggestions_offer_new_name_only_when_missing():
    assert [c.name for c in suggestions(["City"], "ci", "Nowy tag", 20)][0] == "City"
    assert suggestions(["City"], "CITY", "Nowy tag", 20)[-1].value == "City"
    assert suggestions(["City"], "Miasto", "Nowy tag", 20)[-1].name == "➕ Nowy tag: Miasto"
    assert suggestions([], "x" * 21, "Nowy tag", 20) == []


def test_members_get_no_suggestions():
    async def scenario(bot, w, polish, english):
        item = click(w, "r1")
        item.namespace = SimpleNamespace()
        assert await Publishing(bot).suggest_tags(item, "") == []
        assert await Publishing(bot).suggest_kinds(item, "") == []
        item = click(w, "r4")
        item.namespace = SimpleNamespace(rodzaj="", jezyk="en")
        assert [c.value for c in await Publishing(bot).suggest_tags(item, "")] == ["City"]

    run(scenario)


def test_tag_is_created_renamed_and_deleted_in_both_languages():
    async def scenario(bot, w, polish, english):
        cog = Guides(bot)
        await Guides.tag.callback(cog, leader(w), "Ekwipunek")
        assert (names(polish)[-1], names(english)[-1]) == ("Ekwipunek", "Equipment")
        tag_id = polish.available_tags[-1].id

        await Guides.rename_tag.callback(cog, leader(w), "Equipment", "Sprzęt", po_angielsku="Gear")
        assert (names(polish)[-1], names(english)[-1]) == ("Sprzęt", "Gear")
        assert polish.available_tags[-1].id == tag_id
        assert await cog.catalog.repository.tag_pairs("game_guides") == [("Sprzęt", "Gear")]

        # Nazwa zajęta przez inny tag
        await Guides.rename_tag.callback(cog, leader(w), "Sprzęt", "City")
        assert names(polish)[-1] == "Sprzęt"

        item = leader(w)
        await Guides.delete_tag.callback(cog, item, "Sprzęt")
        assert names(polish)[-1] == "Sprzęt"
        await item.response.send_message.await_args.kwargs["view"]._confirm(leader(w))
        assert "Sprzęt" not in names(polish)
        assert "Gear" not in names(english)
        assert await cog.catalog.repository.tag_pairs("game_guides") == []

    run(scenario)


def test_language_tag_can_be_removed_but_not_renamed():
    async def scenario(bot, w, polish, english):
        cog = Guides(bot)
        await Guides.rename_tag.callback(cog, leader(w), "PL", "Polski")
        assert "PL" in names(polish)
        item = leader(w)
        await Guides.delete_tag.callback(cog, item, "PL")
        await item.response.send_message.await_args.kwargs["view"]._confirm(leader(w))
        assert "PL" not in names(polish) + names(english)

    run(scenario)


def test_kind_template_is_saved_edited_and_deleted():
    async def scenario(bot, w, polish, english):
        cog, publishing = Guides(bot), Publishing(bot)
        for text in ("pierwszy", "drugi"):
            item = leader(w)
            await Guides.kind.callback(cog, item, "Zbroja")
            await item.response.send_modal.await_args.args[0]._submit(leader(w), text, "en")
        [kind] = await cog.catalog.repository.kinds()
        assert (kind.name_en, kind.text_pl) == ("Armour", "drugi")

        item = await write_guide(publishing, w, "zbroja", "City")
        modal = item.response.send_modal.await_args.args[0]
        assert modal.inputs["text_pl"].default == "drugi"
        assert draft_embeds(modal.draft, "pl")[1].author.name == "📘 Zbroja"

        item = leader(w)
        await Guides.delete_kind.callback(cog, item, "Zbroja")
        await item.response.send_message.await_args.kwargs["view"]._confirm(leader(w))
        assert await cog.catalog.repository.kinds() == []

    run(scenario)


@pytest.mark.parametrize("name", ["dowódca", "Poradnik o grze"])
def test_builtin_kind_cannot_be_replaced(name):
    async def scenario(bot, w, polish, english):
        item = leader(w)
        await Guides.kind.callback(Guides(bot), item, name)
        item.response.send_modal.assert_not_awaited()

    run(scenario)


@pytest.mark.parametrize(("both", "left"), [(True, []), (False, [5120])])
def test_guide_is_deleted_after_confirmation(both, left):
    async def scenario(bot, w, polish, english):
        cog, publishing = Guides(bot), Publishing(bot)
        bot.get_cog.return_value = publishing
        threads = [place(discord.Thread, 5020, 502), place(discord.Thread, 5120, 512)]
        for thread in threads:
            thread.delete, thread.mention = AsyncMock(), "<#1>"
        with_places(w, *threads)
        await publishing.settings.save({"guide:5020": 5120})

        item = leader(w)
        await Guides.delete_guide.callback(cog, item, "5020", both)
        threads[0].delete.assert_not_awaited()
        view = item.followup.send.await_args.kwargs["view"]
        assert "R4" in await view._confirm(click(w, "r1"))
        threads[0].delete.assert_not_awaited()

        assert await view._confirm(leader(w)) == "Poradnik usunięty."
        threads[0].delete.assert_awaited_once()
        assert threads[1].delete.await_count == int(both)
        # Druga wersja nie wskazuje już na usunięty wątek.
        for number in left:
            _, versions = await publishing.versions(threads[1])
            assert versions == {"en": number}

    run(scenario)
