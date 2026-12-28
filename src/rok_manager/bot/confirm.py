"""Prywatny podgląd z przyciskami. Nic nie zmienia się przed potwierdzeniem."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import discord

log = logging.getLogger(__name__)
FAILED = "Nie udało się. Discord odrzucił zmianę, a szczegóły są w logach bota."


class ConfirmView(discord.ui.View):
    def __init__(
        self,
        confirm: Callable[[discord.Interaction], Awaitable[str]],
        edit: Callable[[], discord.ui.Modal] | None = None,
    ) -> None:
        super().__init__(timeout=840)  # odpowiedź prywatna wygasa po 15 minutach
        self._confirm = confirm
        self._edit = edit
        self._used = False
        if edit is None:
            self.remove_item(self.change)

    @discord.ui.button(label="Zatwierdź", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        if self._used:
            await interaction.response.defer()
            return
        self._used = True
        await interaction.response.defer()
        try:
            text = await self._confirm(interaction)
        except discord.HTTPException as error:
            log.warning("Zmiana odrzucona przez Discorda: %s", error)
            text = FAILED
        await self._finish(interaction, text)

    @discord.ui.button(label="Popraw", style=discord.ButtonStyle.primary)
    async def change(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        await interaction.response.send_modal(self._edit())

    @discord.ui.button(label="Anuluj", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self._used = True
        await interaction.response.defer()
        await self._finish(interaction, "Anulowano. Nic nie zmieniono.")

    async def _finish(self, interaction: discord.Interaction, text: str) -> None:
        self.stop()
        await interaction.edit_original_response(
            content=text, embeds=[], attachments=[], view=None
        )
