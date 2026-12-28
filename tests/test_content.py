import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from rok_manager.server_setup.__main__ import BANNERS
from rok_manager.server_setup.guides import GUIDES
from rok_manager.server_setup.layout import CATEGORIES, LOCALIZED
from rok_manager.server_setup.planner import IdStore
from rok_manager.server_setup.publisher import ALL_POSTS, build_targets, find_missing, plan_posts

KEYS = [ch.key for category in CATEGORIES for ch in category.channels]
MESSAGES = len(ALL_POSTS) + sum(post.channel in LOCALIZED for post in ALL_POSTS)
LINKS = {key: f"<#{number}>" for number, key in enumerate(KEYS)}


@pytest.fixture
def world(tmp_path):
    """Wszystkie kanały z układu. Zapisane ID odpowiadają kolejności w LINKS."""
    store = IdStore(tmp_path / "ids.json")
    channels = []
    kinds = {ch.key: ch.kind for category in CATEGORIES for ch in category.channels}
    for number, key in enumerate(KEYS, start=1):
        forum = kinds[key] == "forum"
        channel = MagicMock(spec=discord.ForumChannel if forum else discord.TextChannel)
        channel.id, channel.name, channel.mention = number, key, f"<#{number}>"
        channel.guild = MagicMock(fetch_channel=AsyncMock())
        channel.available_tags = [discord.ForumTag(name="Early Game")]
        channel.send = AsyncMock(return_value=MagicMock(id=number + 100))
        channel.create_thread = AsyncMock(
            return_value=MagicMock(thread=MagicMock(id=number + 100))
        )
        store.set(f"channel:{key}", number)
        channels.append(channel)
    return store, channels


def publish(store, channels):
    plan = plan_posts(channels, store, BANNERS)

    async def apply():
        for step in plan.steps:
            await step.apply()

    asyncio.run(apply())
    return plan


@pytest.mark.parametrize("post", ALL_POSTS, ids=lambda post: post.id)
def test_post_fits_discord_limits(post):
    assert (BANNERS / f"{post.banner}.png").is_file()
    for target in build_targets(post, LINKS):
        embeds = target.embeds
        assert sum(map(len, embeds)) <= 6000
        assert all(len(e.title or "") <= 256 and len(e.description or "") <= 4096 for e in embeds)
        assert "{" not in "".join(e.description or "" for e in embeds)
        assert len(target.title) <= 100


def test_language_versions_link_to_their_own_channels():
    kvk = next(post for post in ALL_POSTS if post.id == "guide_kvk1")
    polish, english = build_targets(kvk, LINKS)
    assert LINKS["orders"] in polish.embeds[1].description
    assert LINKS["orders_en"] in english.embeds[1].description
    assert (polish.channel, english.channel) == ("game_guides", "game_guides_en")
    assert "EN" not in polish.tags
    assert "PL" not in english.tags


def test_posts_have_unique_ids():
    assert len({post.id for post in ALL_POSTS}) == len(ALL_POSTS)


def test_guides_have_sources_and_existing_tags(world):
    specs = {ch.key: ch for category in CATEGORIES for ch in category.channels}
    for guide in GUIDES:
        assert guide.sources
        assert 1 <= len(guide.tags) <= 5
        assert set(guide.tags) <= set(specs[guide.channel].tags)

    store, channels = world
    publish(store, channels)
    forum = next(c for c in channels if c.name == "game_guides")
    sent = [call.kwargs["applied_tags"] for call in forum.create_thread.await_args_list]
    assert ["Early Game"] in [[tag.name for tag in tags] for tags in sent]


def test_second_run_publishes_nothing(world):
    assert len(publish(*world).steps) == MESSAGES
    assert publish(*world).steps == []


def test_changed_text_edits_existing_message(world):
    store, channels = world
    publish(store, channels)
    rules = next(c for c in channels if c.name == "rules")
    message = MagicMock(edit=AsyncMock())
    rules.get_partial_message.return_value = message
    store.set("hash:rules", 1)

    [step] = publish(store, channels).steps
    assert step.summary.startswith("~")
    message.edit.assert_awaited_once()
    assert rules.send.await_count == 1


def test_deleted_posts_are_published_again(world):
    store, channels = world
    publish(store, channels)
    rules = next(c for c in channels if c.name == "rules")
    lost = store.get("message:rules")
    gone = discord.NotFound(MagicMock(status=404, reason=""), "")
    for channel in channels:
        channel.fetch_message = AsyncMock()
        channel.guild.fetch_channel = AsyncMock(return_value=MagicMock(fetch_message=AsyncMock()))
    rules.fetch_message.side_effect = gone

    missing = asyncio.run(find_missing(channels, store))
    assert missing == {lost}
    [step] = plan_posts(channels, store, BANNERS, missing).steps
    assert step.summary.startswith("+")
