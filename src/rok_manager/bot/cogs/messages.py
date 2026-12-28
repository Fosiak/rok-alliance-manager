"""Menu wiadomości (prawy przycisk → Aplikacje): poprawianie, usuwanie i zgłaszanie."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.cogs.events import refreshed
from rok_manager.bot.cogs.publishing import MAX_PLAIN, MAX_TEXT, MAX_TITLE
from rok_manager.bot.confirm import FAILED, ConfirmView
from rok_manager.bot.guide_catalog import GuideCatalog
from rok_manager.bot.journal import journal
from rok_manager.bot.language import pick
from rok_manager.bot.role_safety import is_officer
from rok_manager.database.events import EventRepository
from rok_manager.database.settings import SettingsRepository
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)


def text_embed(message: discord.Message) -> discord.Embed | None:
    """Embed z treścią: drugi po banerze albo jedyny w uzupełnieniu poradnika."""
    embeds = message.embeds
    if len(embeds) >= 2 and embeds[0].image.url and embeds[1].title:
        return embeds[1]
    if len(embeds) == 1 and embeds[0].title and isinstance(message.channel, discord.Thread):
        return embeds[0]
    return None


class TextModal(discord.ui.Modal):
    """Formularz z dowolnymi polami. Wynik trafia do funkcji submit."""

    def __init__(
        self,
        title: str,
        fields: list[tuple[str, str, int, bool]],
        submit: Callable[..., Awaitable[None]],
    ) -> None:
        super().__init__(title=title)
        self._submit = submit
        self.inputs = []
        for label, value, limit, long in fields:
            style = discord.TextStyle.paragraph if long else discord.TextStyle.short
            item = discord.ui.TextInput(style=style, max_length=limit, default=value or None)
            self.inputs.append(item)
            self.add_item(discord.ui.Label(text=label, component=item))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self._submit(interaction, *(item.value.strip() for item in self.inputs))


class Messages(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = SettingsRepository(bot.db)
        self.events = EventRepository(bot.db)
        self.menus = [
            app_commands.ContextMenu(name="Popraw wpis", callback=self.edit),
            app_commands.ContextMenu(name="Usuń wpis", callback=self.delete),
            app_commands.ContextMenu(name="Zgłoś / Report", callback=self.report),
        ]

    async def cog_load(self) -> None:
        for menu in self.menus:
            self.bot.tree.add_command(menu)

    async def cog_unload(self) -> None:
        for menu in self.menus:
            self.bot.tree.remove_command(menu.name, type=menu.type)

    async def problem(
        self, interaction: discord.Interaction, message: discord.Message
    ) -> str | None:
        ids = await self.settings.load("role:")
        if not is_officer(interaction.user, ids, self.bot.protection):
            return "To mogą zrobić tylko R4, R5 i DEV."
        plain = bool(message.content) and not message.embeds
        published = plain or text_embed(message)
        if message.author.id != self.bot.user.id or not published:
            return "To działa tylko na wpisach z komend /dodaj i /napisz."
        return None

    async def _tell(self, interaction: discord.Interaction, text: str) -> None:
        await interaction.response.send_message(text, ephemeral=True)

    async def edit(self, interaction: discord.Interaction, message: discord.Message) -> None:
        if problem := await self.problem(interaction, message):
            await self._tell(interaction, problem)
            return
        embed = text_embed(message)

        async def submit(sent: discord.Interaction, *values: str) -> None:
            await sent.response.defer(ephemeral=True)
            if problem := await self.problem(sent, message):
                await sent.followup.send(problem, ephemeral=True)
                return
            title = values[0]
            try:
                if embed is None:
                    await message.edit(
                        content=values[0], allowed_mentions=discord.AllowedMentions.none()
                    )
                else:
                    embed.title, embed.description = values
                    embeds = message.embeds
                    await message.edit(embeds=refreshed(embeds, embeds[-1]))
                if isinstance(sent.channel, discord.Thread) and sent.channel.id == message.id:
                    await sent.channel.edit(name=title)
            except discord.HTTPException as error:
                log.warning("Poprawka wpisu odrzucona: %s", error)
                await sent.followup.send(FAILED, ephemeral=True)
                return
            await self.events.rename_message(message.id, title)
            await journal(
                self.bot,
                "✏️ Poprawiony wpis",
                {"Kto": sent.user.mention, "Link": message.jump_url},
            )
            await sent.followup.send(
                "Wpis poprawiony. Jeśli ma drugą wersję językową, popraw ją tak samo.",
                ephemeral=True,
            )

        if embed is None:
            fields = [("Treść", message.content[:MAX_PLAIN], MAX_PLAIN, True)]
        else:
            fields = [
                ("Tytuł", embed.title[:MAX_TITLE], MAX_TITLE, False),
                ("Treść", (embed.description or "")[:MAX_TEXT], MAX_TEXT, True),
            ]
        await interaction.response.send_modal(TextModal("Popraw wpis", fields, submit))

    async def delete(self, interaction: discord.Interaction, message: discord.Message) -> None:
        problem = await self.problem(interaction, message)
        if problem is None and await self.events.is_open(message.id):
            problem = "To aktywne wydarzenie. Najpierw kliknij pod nim Odwołaj."
        if problem:
            await self._tell(interaction, problem)
            return
        embed = text_embed(message)
        title = embed.title if embed else message.content[:100]
        thread = interaction.channel if interaction.channel_id == message.id else None

        async def confirm(click: discord.Interaction) -> str:
            if problem := await self.problem(click, message):
                return problem
            if thread:
                # Wpis na forum to cały wątek, razem z komentarzami.
                await thread.delete()
                await GuideCatalog(self.bot).forget_guide(thread.id)
            else:
                await message.delete()
            await journal(
                self.bot,
                "🗑️ Usunięty wpis",
                {"Tytuł": discord.utils.escape_markdown(title), "Kto": click.user.mention},
            )
            return "Wpis usunięty."

        text = f"**{discord.utils.escape_markdown(title)}**\nTego nie da się cofnąć."
        if thread:
            text += "\nRazem z wpisem znikną wszystkie komentarze pod nim."
        await interaction.response.send_message(
            embed=themed_embed("🗑️ Usunąć ten wpis?", text, Style.WAR),
            view=ConfirmView(confirm),
            ephemeral=True,
        )

    @app_commands.checks.cooldown(3, 600)
    async def report(self, interaction: discord.Interaction, message: discord.Message) -> None:
        """Dla każdego: przekazuje wiadomość zarządowi. Autor się o tym nie dowie."""
        ids = await self.settings.load("role:")

        async def submit(sent: discord.Interaction, reason: str) -> None:
            await sent.response.defer(ephemeral=True)
            channels = await self.settings.load("channel:")
            channel = self.bot.get_channel(channels.get("moderation_logs", 0))
            embed = themed_embed("🚩 Zgłoszona wiadomość", style=Style.WAR)
            embed.add_field(name="Autor", value=message.author.mention)
            embed.add_field(name="Zgłasza", value=sent.user.mention)
            embed.add_field(name="Link", value=message.jump_url)
            embed.add_field(
                name="Powód", value=discord.utils.escape_markdown(reason)[:1024], inline=False
            )
            if message.content:
                content = discord.utils.escape_markdown(message.content)[:1024]
                embed.add_field(name="Treść", value=content, inline=False)
            try:
                if channel is None:
                    raise LookupError
                await channel.send(embed=embed)
            except (discord.HTTPException, LookupError):
                log.warning("Nie udało się przekazać zgłoszenia wiadomości")
                text = pick(
                    sent.user, ids, "Nie udało się wysłać.", "Could not send your report."
                )
            else:
                text = pick(
                    sent.user,
                    ids,
                    "Dziękujemy, zarząd sprawdzi tę wiadomość.",
                    "Thank you, the staff will review this message.",
                )
            await sent.followup.send(text, ephemeral=True)

        label = pick(interaction.user, ids, "Co jest nie tak?", "What is wrong?")
        await interaction.response.send_modal(
            TextModal("Zgłoś / Report", [(label, "", 500, True)], submit)
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Messages(bot))
