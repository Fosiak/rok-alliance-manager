"""Ograniczenie komend do jednego serwera i wspólna obsługa błędów."""

from __future__ import annotations

import logging

import discord
from discord import app_commands

log = logging.getLogger(__name__)


class AllianceCommandTree(app_commands.CommandTree):
    """Drzewo slash commands bota sojuszu."""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.guild_id == self.client.settings.guild_id

    async def on_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        name = interaction.command.qualified_name if interaction.command else "?"
        if isinstance(error, app_commands.CheckFailure):
            log.warning("Odmowa /%s dla użytkownika %s", name, interaction.user.id)
            message = "Nie masz uprawnień do tej komendy."
        else:
            log.error("Błąd komendy /%s", name, exc_info=error)
            message = "Coś poszło nie tak. Szczegóły są w logach bota."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            log.warning("Nie udało się wysłać komunikatu o błędzie /%s", name)
