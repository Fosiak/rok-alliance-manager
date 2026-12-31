"""Komenda /pomoc pokazuje tylko to, czego dana osoba może użyć."""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.language import pick
from rok_manager.bot.role_safety import is_officer
from rok_manager.database.settings import SettingsRepository
from rok_manager.services.theme import Style, themed_embed

MEMBER_PL = (
    "`/ping`: czy bot działa\n"
    "**Zgłoś / Report**: kliknij wiadomość prawym przyciskiem → Aplikacje. Zgłoszenie widzi "
    "tylko zarząd\n"
    "**Role i język**: menu na kanale select-roles"
)
MEMBER_EN = (
    "`/ping`: check if the bot is online\n"
    "**Zgłoś / Report**: right-click a message → Apps. Only the staff sees your report\n"
    "**Roles and language**: menus in the select-roles channel"
)
OFFICER = {
    "📝 Treści": (
        "`/dodaj`: poradnik, ogloszenie, rozkaz, kalendarz, kod, wydarzenie\n"
        "`/dodaj uzupelnienie`: nowa część istniejącego poradnika\n"
        "`/poradniki`: usuwanie poradników, własne rodzaje i tagi\n"
        "`/napisz`: wiadomość jako bot na dowolnym kanale\n"
        "`/napisz-do`: wiadomość prywatna, w razie potrzeby przetłumaczona\n"
        "Prawy przycisk na wpisie bota → Aplikacje: **Popraw wpis**, **Usuń wpis**"
    ),
    "🎖️ Ludzie": (
        "`/ranga`: R1-R3, bez rangi, odebranie dostępu\n"
        "`/mod info`, `/mod znajdz`: dane gracza\n"
        "`/mod nick`: nick na serwerze"
    ),
    "⚖️ Moderacja": (
        "`/mod ostrzez`, `cofnij-ostrzezenie`, `historia`\n"
        "`/mod wycisz`, `odcisz`\n"
        "`/mod wyczysc`: wiadomości osób, z opcją `wszystko` także wpisy bota\n"
        "`/mod zablokuj`, `odblokuj`: pisanie na kanale\n"
        "Tylko R5 i DEV: `/mod wyrzuc`, `zbanuj`, `odbanuj`"
    ),
    "🏗️ Serwer": "`/serwer kategoria`, `kanal`, `edytuj`",
}
OWNER = (
    "`/status`, `/synchronizuj-role`, `/role-panel`, `/weryfikacja-panel`, `/powitania`"
)


class Help(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = SettingsRepository(bot.db)

    @app_commands.command(name="pomoc", description="Lista komend / List of commands")
    async def show(self, interaction: discord.Interaction) -> None:
        ids = await self.settings.load("role:")
        user = interaction.user
        text = pick(user, ids, MEMBER_PL, f"\n\n{MEMBER_EN}").replace(" / \n\n", "\n\n").strip()
        embed = themed_embed(
            f"🤖 {pick(user, ids, 'Komendy bota', 'Bot commands')}", text, Style.INFO
        )
        if is_officer(user, ids, self.bot.protection):
            for name, value in OFFICER.items():
                embed.add_field(name=name, value=value, inline=False)
        if self.bot.protection.covers_member(user):
            embed.add_field(name="👑 Właściciel", value=OWNER, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Help(bot))
