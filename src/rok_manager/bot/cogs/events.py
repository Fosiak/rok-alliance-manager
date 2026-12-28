"""Zapisy na wydarzenia i przypomnienie 30 minut przed startem."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass

import discord
from discord.ext import commands, tasks

from rok_manager.bot.journal import journal
from rok_manager.bot.language import pick
from rok_manager.bot.role_safety import is_officer
from rok_manager.database.events import EventMessage, EventRepository
from rok_manager.database.settings import SettingsRepository
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)

REMINDER_LEAD = 30 * 60
SHOWN_PEOPLE = 25
MAX_MENTIONS = 80  # mieści się w limicie 2000 znaków i 100 wzmianek
LABELS = {
    "yes": ("✅", "Będę / Yes"),
    "maybe": ("❔", "Może / Maybe"),
    "no": ("❌", "Nie mogę / No"),
    "cancel": ("🗑️", "Odwołaj / Cancel"),
}


def signup_embed(
    starts_at: int, answers: dict[str, list[int]], language: str
) -> discord.Embed:
    """Czas w formacie Discorda, więc każdy widzi go w swojej strefie."""
    embed = themed_embed(
        "📋 Zapisy" if language == "pl" else "📋 Sign-up",
        f"⏳ **Start:** <t:{starts_at}:F> (<t:{starts_at}:R>)",
        Style.INFO,
    )
    for key, people in answers.items():
        emoji, label = LABELS[key]
        label = label.split(" / ")[language == "en"]
        names = " ".join(f"<@{user_id}>" for user_id in people[:SHOWN_PEOPLE])
        if len(people) > SHOWN_PEOPLE:
            names += f" +{len(people) - SHOWN_PEOPLE}"
        embed.add_field(name=f"{emoji} {label} ({len(people)})", value=names or "-", inline=False)
    return embed


@dataclass(frozen=True, slots=True)
class Announcement:
    """Treść wydarzenia dla jednego kanału."""

    channel: discord.TextChannel
    language: str
    title: str
    embeds: list[discord.Embed]
    options: dict[str, object]


def refreshed(embeds: list[discord.Embed], last: discord.Embed) -> list[discord.Embed]:
    """Zamienia listę zapisów. Baner musi znów wskazywać załącznik, inaczej pokaże się dwa razy."""
    for embed in embeds:
        if embed.image.url:
            name = embed.image.url.split("?")[0].rsplit("/", 1)[-1]
            embed.set_image(url=f"attachment://{name}")
    return [*embeds[:-1], last]


class EventButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"bzw:event:(?P<action>yes|maybe|no|cancel):(?P<id>[0-9]+)",
):
    """Numer wydarzenia jest w custom_id, więc przycisk przetrwa restart."""

    def __init__(self, action: str, event_id: int) -> None:
        emoji, label = LABELS[action]
        styles = {"yes": discord.ButtonStyle.success, "no": discord.ButtonStyle.danger}
        super().__init__(
            discord.ui.Button(
                emoji=emoji,
                label=label,
                style=styles.get(action, discord.ButtonStyle.secondary),
                custom_id=f"bzw:event:{action}:{event_id}",
            )
        )
        self.action = action
        self.event_id = event_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /
    ) -> EventButton:
        return cls(match["action"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("Events")
        await cog.press(interaction, self.event_id, self.action)


def event_view(event_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    for action in LABELS:
        view.add_item(EventButton(action, event_id))
    return view


class Events(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.repository = EventRepository(bot.db)
        self.settings = SettingsRepository(bot.db)

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(EventButton)

    async def cog_unload(self) -> None:
        self.reminders.cancel()
        self.bot.remove_dynamic_items(EventButton)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if not self.reminders.is_running():
            self.reminders.start()

    async def publish(
        self, starts_at: int, author: int, announcements: list[Announcement]
    ) -> list[str]:
        """Jedno wydarzenie z jedną listą zapisów, ogłoszone na każdym podanym kanale."""
        first = announcements[0]
        event_id = await self.repository.create(first.title, starts_at, first.channel.id, author)
        empty = await self.repository.answers(event_id)
        links: list[str] = []
        for item in announcements:
            try:
                message = await item.channel.send(
                    embeds=[*item.embeds, signup_embed(starts_at, empty, item.language)],
                    view=event_view(event_id),
                    **item.options,
                )
            except discord.HTTPException:
                if not links:
                    await self.repository.set_status(event_id, "failed")
                    raise
                log.warning("Wydarzenie %s nie trafiło na kanał %s", event_id, item.channel.id)
                continue
            links.append(message.jump_url)
            await self.repository.add_message(
                event_id, EventMessage(message.id, item.channel.id, item.language, item.title)
            )
        return links

    async def _update_others(
        self, messages: list[EventMessage], clicked: int, build, **options: object
    ) -> None:
        """Odświeża to samo wydarzenie na drugim kanale językowym."""
        for item in messages:
            channel = self.bot.get_channel(item.channel_id)
            if item.message_id == clicked or channel is None:
                continue
            try:
                message = await channel.fetch_message(item.message_id)
                embeds = refreshed(message.embeds, build(item.language))
                await message.edit(embeds=embeds, **options)
            except discord.HTTPException as error:
                log.warning("Nie udało się odświeżyć zapisów: %s", error)

    async def press(self, interaction: discord.Interaction, event_id: int, action: str) -> None:
        ids = await self.settings.load("role:")
        event = await self.repository.get(event_id)
        if event is None or event.status != "open" or event.starts_at <= time.time():
            text = pick(interaction.user, ids, "Zapisy są zamknięte.", "Sign-up is closed.")
            await interaction.response.send_message(text, ephemeral=True)
            return
        embeds = interaction.message.embeds
        clicked = interaction.message.id
        messages = await self.repository.messages(event_id)
        language = next((m.language for m in messages if m.message_id == clicked), "pl")
        if action == "cancel":
            if not is_officer(interaction.user, ids, self.bot.protection):
                text = pick(
                    interaction.user,
                    ids,
                    "Odwołać wydarzenie mogą tylko R4 i R5.",
                    "Only R4 and R5 can cancel an event.",
                )
                await interaction.response.send_message(text, ephemeral=True)
                return
            await self.repository.set_status(event_id, "cancelled")

            def closed(lang: str) -> discord.Embed:
                return themed_embed(
                    "❌ Odwołane" if lang == "pl" else "❌ Cancelled", style=Style.WAR
                )

            await interaction.response.edit_message(
                embeds=refreshed(embeds, closed(language)), view=None
            )
            await self._update_others(messages, clicked, closed, view=None)
            await journal(
                self.bot,
                "📅 Odwołane wydarzenie",
                {"Tytuł": event.title, "Kto": interaction.user.mention},
            )
            return
        await self.repository.answer(
            event_id, interaction.user.id, action, interaction.channel_id
        )
        answers = await self.repository.answers(event_id)

        def latest(lang: str) -> discord.Embed:
            return signup_embed(event.starts_at, answers, lang)

        await interaction.response.edit_message(embeds=refreshed(embeds, latest(language)))
        await self._update_others(messages, clicked, latest)

    @tasks.loop(minutes=1)
    async def reminders(self) -> None:
        try:
            await self.send_reminders(int(time.time()))
        except Exception:
            # Wyjątek zatrzymałby pętlę na stałe.
            log.exception("Błąd przypomnień")

    async def send_reminders(self, now: int) -> None:
        for event in await self.repository.due(now, REMINDER_LEAD):
            # Zapis przed wysłaniem: lepiej pominąć przypomnienie niż wysyłać je co minutę.
            await self.repository.mark_reminded(event.id)
            for item in await self.repository.messages(event.id):
                await self._remind(event.id, event.starts_at, item)

    async def _remind(self, event_id: int, starts_at: int, item: EventMessage) -> None:
        channel = self.bot.get_channel(item.channel_id)
        people = (await self.repository.attendees(event_id, item.channel_id))[:MAX_MENTIONS]
        if channel is None or not people:
            return
        if item.language == "pl":
            text = f"Zaczynamy <t:{starts_at}:R>. Szykujcie armie!"
        else:
            text = f"We start <t:{starts_at}:R>. Ready your armies!"
        try:
            await channel.send(
                content=" ".join(f"<@{user_id}>" for user_id in people),
                embed=themed_embed(f"⏰ {item.title}", text, Style.WAR),
                reference=channel.get_partial_message(item.message_id).to_reference(
                    fail_if_not_exists=False
                ),
                allowed_mentions=discord.AllowedMentions(
                    everyone=False,
                    roles=False,
                    replied_user=False,
                    users=[discord.Object(user_id) for user_id in people],
                ),
            )
        except discord.HTTPException as error:
            log.warning("Nie udało się wysłać przypomnienia %s: %s", event_id, error)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Events(bot))
