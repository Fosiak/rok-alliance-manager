"""Komendy /serwer: kategorie i kanały z szablonów dostępu. Bot niczego nie usuwa."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.confirm import ConfirmView
from rok_manager.bot.journal import journal
from rok_manager.bot.role_safety import is_officer
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import (
    ALLIANCE_READ,
    ALLIANCE_WRITE,
    BOT_ROLES,
    COMMUNITY,
    EVENTS,
    EVERYONE,
    LEADERS,
)
from rok_manager.server_setup.planner import build_overwrites
from rok_manager.services.theme import themed_embed

SEPARATOR = "・"
ACCESS = {
    "community": ("Społeczność: piszą wszyscy zweryfikowani i goście", COMMUNITY),
    "news": ("Informacje: zweryfikowani czytają, piszą R4 i R5", EVENTS),
    "alliance": ("Sojusz: piszą R1-R5", ALLIANCE_WRITE),
    "orders": ("Rozkazy: R1-R3 czytają, piszą R4 i R5", ALLIANCE_READ),
    "leaders": ("Zarząd: tylko R4 i R5", LEADERS),
}
LIKE_CATEGORY = "category"
ACCESS_CHOICES = [app_commands.Choice(name=text, value=key) for key, (text, _) in ACCESS.items()]
KINDS = {"text": "tekstowy", "voice": "głosowy", "forum": "forum"}
Name = app_commands.Range[str, 1, 60]
Emoji = app_commands.Range[str, 1, 8]


def full_name(name: str, emoji: str | None, category: bool = False) -> str:
    """Nazwy w stylu serwera: „💬・nazwa” dla kanałów i „💬 NAZWA” dla kategorii."""
    name = " ".join(name.replace(SEPARATOR, " ").split())
    if category:
        return f"{emoji.strip()} {name.upper()}" if emoji else name.upper()
    return f"{emoji.strip()}{SEPARATOR}{name}" if emoji else name


def normal(name: str) -> str:
    return name.casefold().replace(" ", "-")


class ServerAdmin(commands.Cog):
    server = app_commands.Group(name="serwer", description="Kanały i kategorie (R4, R5 i DEV)")

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = SettingsRepository(bot.db)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ids = await self.settings.load("role:")
        return is_officer(interaction.user, ids, self.bot.protection)

    async def _overwrites(self, guild: discord.Guild, access: str) -> dict | None:
        """Zwraca None, gdy brakuje roli, bo dostęp byłby wtedy niepełny."""
        ids = await self.settings.load("role:")
        roles = {key: role for key, value in ids.items() if (role := guild.get_role(value))}
        roles[EVERYONE] = guild.default_role
        for key, name in BOT_ROLES.items():
            found = [role for role in guild.roles if role.managed and role.name == name]
            if len(found) != 1:
                return None
            roles[key] = found[0]
        if not {"r1", "r2", "r3", "r4", "r5", "verified"} <= roles.keys():
            return None
        return build_overwrites(ACCESS[access][1], roles)

    async def _preview(self, interaction: discord.Interaction, title: str, lines, create) -> None:
        async def confirm(click: discord.Interaction) -> str:
            if not await self.interaction_check(click):
                return "Nie masz już uprawnień do tej zmiany."
            channel = await create(f"Komenda /serwer, użytkownik {click.user.id}")
            await journal(
                self.bot, title, {"Nazwa": channel.name, "Kto": click.user.mention}
            )
            return f"Gotowe: {channel.mention}"

        await interaction.response.send_message(
            embed=themed_embed(title, "\n".join(lines)), view=ConfirmView(confirm), ephemeral=True
        )

    async def _refuse(self, interaction: discord.Interaction, text: str) -> None:
        await interaction.response.send_message(text, ephemeral=True)

    @server.command(name="kategoria", description="Tworzy kategorię z szablonu dostępu")
    @app_commands.describe(nazwa="Nazwa kategorii", dostep="Kto ma dostęp", emoji="Jedno emoji")
    @app_commands.choices(dostep=ACCESS_CHOICES)
    async def category(
        self,
        interaction: discord.Interaction,
        nazwa: Name,
        dostep: app_commands.Choice[str],
        emoji: Emoji | None = None,
    ) -> None:
        guild = interaction.guild
        name = full_name(nazwa, emoji, category=True)
        if any(normal(item.name) == normal(name) for item in guild.categories):
            await self._refuse(interaction, "Taka kategoria już istnieje.")
            return
        overwrites = await self._overwrites(guild, dostep.value)
        if overwrites is None:
            await self._refuse(interaction, "Brakuje ról. Właściciel musi użyć /synchronizuj-role.")
            return
        await self._preview(
            interaction,
            "🏗️ Nowa kategoria",
            [f"**Nazwa:** {name}", f"**Dostęp:** {ACCESS[dostep.value][0]}"],
            lambda reason: guild.create_category(name, overwrites=overwrites, reason=reason),
        )

    @server.command(name="kanal", description="Tworzy kanał z szablonu")
    @app_commands.describe(
        nazwa="Nazwa kanału",
        kategoria="Gdzie go utworzyć",
        typ="Rodzaj kanału",
        dostep="Domyślnie taki jak w kategorii",
        emoji="Jedno emoji",
        opis="Opis widoczny u góry kanału",
    )
    @app_commands.choices(
        typ=[app_commands.Choice(name=text, value=key) for key, text in KINDS.items()],
        dostep=[app_commands.Choice(name="Taki jak w kategorii", value=LIKE_CATEGORY)]
        + ACCESS_CHOICES,
    )
    async def channel(
        self,
        interaction: discord.Interaction,
        nazwa: Name,
        kategoria: discord.CategoryChannel,
        typ: app_commands.Choice[str],
        dostep: app_commands.Choice[str] | None = None,
        emoji: Emoji | None = None,
        opis: app_commands.Range[str, 1, 500] | None = None,
    ) -> None:
        guild = interaction.guild
        name = full_name(nazwa, emoji)
        if not kategoria.permissions_for(interaction.user).view_channel:
            await self._refuse(interaction, "Nie masz dostępu do tej kategorii.")
            return
        if any(normal(item.name) == normal(name) for item in kategoria.channels):
            await self._refuse(interaction, "Taki kanał już jest w tej kategorii.")
            return
        options: dict[str, object] = {"category": kategoria}
        access = "taki jak w kategorii"
        if dostep and dostep.value != LIKE_CATEGORY:
            access = ACCESS[dostep.value][0]
            options["overwrites"] = await self._overwrites(guild, dostep.value)
            if options["overwrites"] is None:
                await self._refuse(
                    interaction, "Brakuje ról. Właściciel musi użyć /synchronizuj-role."
                )
                return
        if opis and typ.value != "voice":
            options["topic"] = opis
        create = {
            "text": guild.create_text_channel,
            "voice": guild.create_voice_channel,
            "forum": guild.create_forum,
        }[typ.value]
        await self._preview(
            interaction,
            "🏗️ Nowy kanał",
            [
                f"**Nazwa:** {name}",
                f"**Rodzaj:** {KINDS[typ.value]}",
                f"**Kategoria:** {kategoria.name}",
                f"**Dostęp:** {access}",
                f"**Opis:** {opis or 'brak'}",
            ],
            lambda reason: create(name, reason=reason, **options),
        )

    @server.command(name="edytuj", description="Zmienia nazwę, opis lub tryb wolny kanału")
    @app_commands.describe(
        kanal="Kanał tekstowy",
        nazwa="Nowa nazwa, emoji zostaje",
        opis="Nowy opis",
        tryb_wolny="Sekundy między wiadomościami, 0 wyłącza",
    )
    async def edit(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel,
        nazwa: Name | None = None,
        opis: app_commands.Range[str, 1, 500] | None = None,
        tryb_wolny: app_commands.Range[int, 0, 21600] | None = None,
    ) -> None:
        if not kanal.permissions_for(interaction.user).view_channel:
            await self._refuse(interaction, "Nie masz dostępu do tego kanału.")
            return
        changes: dict[str, object] = {}
        lines = [f"**Kanał:** {kanal.mention}"]
        if nazwa:
            old = kanal.name.split(SEPARATOR)
            changes["name"] = full_name(nazwa, old[0] if len(old) > 1 else None)
            lines.append(f"**Nazwa:** {changes['name']}")
        if opis:
            changes["topic"] = opis
            lines.append(f"**Opis:** {opis}")
        if tryb_wolny is not None:
            changes["slowmode_delay"] = tryb_wolny
            lines.append(f"**Tryb wolny:** {tryb_wolny} s")
        if not changes:
            await self._refuse(interaction, "Podaj nazwę, opis lub tryb wolny.")
            return

        async def apply(reason: str) -> discord.TextChannel:
            await kanal.edit(reason=reason, **changes)
            return kanal

        await self._preview(interaction, "🛠️ Zmiana kanału", lines, apply)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ServerAdmin(bot))
