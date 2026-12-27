import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from rok_manager.server_setup.__main__ import BANNERS
from rok_manager.server_setup.content import POSTS
from rok_manager.server_setup.layout import CATEGORIES
from rok_manager.server_setup.planner import IdStore
from rok_manager.server_setup.publisher import build_embeds, plan_posts

KEYS = [ch.key for category in CATEGORIES for ch in category.channels]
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


@pytest.mark.parametrize("post", POSTS, ids=lambda post: post.channel)
def test_post_fits_discord_limits(post):
    embeds = build_embeds(post, LINKS)

    assert (BANNERS / f"{post.banner}.png").is_file()
    assert sum(map(len, embeds)) <= 6000
    assert all(len(e.title or "") <= 256 and len(e.description or "") <= 4096 for e in embeds)
    assert "{" not in (embeds[1].description + embeds[2].description)


def test_each_channel_has_one_post():
    assert len({post.channel for post in POSTS}) == len(POSTS)


def test_second_run_publishes_nothing(world):
    assert len(publish(*world).steps) == len(POSTS)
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
