"""Wprowadzenie po weryfikacji: język, jednostki i powiadomienia, a na końcu dostęp do serwera."""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from rok_manager.bot.access import sync_access
from rok_manager.bot.journal import journal
from rok_manager.bot.role_safety import OFFICER_KEYS, RANK_KEYS, role_problem
from rok_manager.database.settings import SettingsRepository
from rok_manager.database.verification import VerificationRepository
from rok_manager.services.self_roles import SELF_ROLE_GROUPS, SELF_ROLES
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)
GROUPS = {group.key: group for group in SELF_ROLE_GROUPS}
STEPS = ("languages", "units", "alerts")
REQUIRED = ("languages", "units")
TEXTS = {
    "languages": (
        "W jakim języku chcesz czytać kanały? Możesz wybrać oba.",
        "Which language do you want to read? You can choose both.",
    ),
    "units": (
        "Czym walczysz? Wybierz co najmniej jeden rodzaj jednostek.",
        "What do you fight with? Choose at least one troop type.",
    ),
    "alerts": (
        "O czym bot ma Ci przypominać? Ten krok możesz pominąć.",
        "What should the bot remind you about? You can skip this step.",
    ),
}


class StepSelect(discord.ui.Select):
    def __init__(self, view: OnboardingView, key: str) -> None:
        group, chosen = GROUPS[key], view.choices[key]
        super().__init__(
            placeholder=group.placeholder,
            min_values=1 if key in REQUIRED else 0,
            max_values=len(group.roles),
            options=[
                discord.SelectOption(
                    label=role.name, value=role.key, emoji=role.emoji, default=role.key in chosen
                )
                for role in group.roles
            ],
        )
        self.owner, self.key = view, key

    async def callback(self, interaction: discord.Interaction) -> None:
        self.owner.choices[self.key] = set(self.values)
        await self.owner.show(interaction)


class OnboardingView(discord.ui.View):
    """Prywatne okno z trzema krokami. Po restarcie bota otwiera się je od nowa."""

    def __init__(self, cog: Onboarding, languages: set[str]) -> None:
        super().__init__(timeout=840)
        self.cog = cog
        self.step = 0
        self.choices: dict[str, set[str]] = {key: set() for key in STEPS}
        self.choices["languages"] = languages
        self.finished = False
        self.build()

    def say(self, polish: str, english: str) -> str:
        chosen = self.choices["languages"]
        if chosen == {"polish"}:
            return polish
        return english if chosen == {"english"} else f"{polish}\n🇬🇧 {english}"

    def label(self, polish: str, english: str) -> str:
        return self.say(polish, english).replace("\n🇬🇧 ", " / ")

    def embed(self) -> discord.Embed:
        title = self.label(
            f"Krok {self.step + 1} z {len(STEPS)}", f"Step {self.step + 1} of {len(STEPS)}"
        )
        return themed_embed(f"🏰 {title}", self.say(*TEXTS[STEPS[self.step]]), Style.INFO)

    def build(self) -> None:
        self.clear_items()
        key = STEPS[self.step]
        self.add_item(StepSelect(self, key))
        if self.step:
            self._button(self.label("Wstecz", "Back"), discord.ButtonStyle.secondary, self.back)
        blocked = key in REQUIRED and not self.choices[key]
        if self.step < len(STEPS) - 1:
            label = self.label("Dalej", "Next")
            self._button(label, discord.ButtonStyle.primary, self.forward, blocked)
        else:
            label = self.label("Zakończ", "Finish")
            self._button(label, discord.ButtonStyle.success, self.finish)

    def _button(self, label: str, style, action, disabled: bool = False) -> None:
        button = discord.ui.Button(label=label, style=style, disabled=disabled)
        button.callback = action
        self.add_item(button)

    async def show(self, interaction: discord.Interaction) -> None:
        self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def back(self, interaction: discord.Interaction) -> None:
        self.step = max(0, self.step - 1)
        await self.show(interaction)

    async def forward(self, interaction: discord.Interaction) -> None:
        self.step = min(len(STEPS) - 1, self.step + 1)
        await self.show(interaction)

    async def finish(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        if self.finished:
            return
        self.finished = True
        done, texts = await self.cog.complete(interaction, self.choices)
        if not done:
            # Można spróbować ponownie bez wybierania wszystkiego od nowa.
            self.finished = False
            await interaction.followup.send(self.say(*texts), ephemeral=True)
            return
        self.stop()
        await interaction.edit_original_response(
            embed=themed_embed(f"⚔️ {self.label('Bramy otwarte', 'The gates are open')}",
                               self.say(*texts)),
            view=None,
        )  # fmt: skip


class Onboarding(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.requests = VerificationRepository(bot.db)
        self.settings = SettingsRepository(bot.db)

    async def begin(self, interaction: discord.Interaction) -> None:
        ids = await self.settings.load("role:")
        owned = {role.id for role in interaction.user.roles}
        if ids.get("newcomer") not in owned:
            if any(ids.get(key) in owned for key in ("verified", *RANK_KEYS, *OFFICER_KEYS)):
                text = (
                    "Masz już dostęp. Role zmienisz w menu na kanale select-roles. / "
                    "You already have access. Change your roles in the select-roles channel."
                )
            else:
                text = (
                    "Najpierw się zweryfikuj i poczekaj na decyzję zarządu. / "
                    "Please verify first and wait for the staff's decision."
                )
            await interaction.response.send_message(text, ephemeral=True)
            return
        request = await self.requests.approved(interaction.user.id)
        saved = request.languages.split(",") if request else []
        known = {role.key for role in GROUPS["languages"].roles}
        view = OnboardingView(self, known.intersection(saved))
        await interaction.response.send_message(embed=view.embed(), view=view, ephemeral=True)

    async def complete(
        self, interaction: discord.Interaction, choices: dict[str, set[str]]
    ) -> tuple[bool, tuple[str, str]]:
        """Nadaje dostęp. Rangę bierze z decyzji zarządu, a nie z formularza."""
        guild = interaction.guild
        ids = await self.settings.load("role:")
        failure = ("Coś poszło nie tak, spróbuj za chwilę.", "Something went wrong, try again.")
        if any(not choices[key] for key in REQUIRED):
            return False, ("Wybierz język i jednostki.", "Choose your language and troops.")
        request = await self.requests.approved(interaction.user.id)
        me = guild.me or await guild.fetch_member(self.bot.user.id)
        try:
            # Role mogły się zmienić, gdy okno było otwarte.
            member = await guild.fetch_member(interaction.user.id)
            owned = {role.id for role in member.roles}
            if request is None or ids.get("newcomer") not in owned:
                return False, ("Najpierw potrzebna jest weryfikacja.", "Please verify first.")

            allowed = {role.key for role in SELF_ROLES}
            keys = ["verified", *sorted(allowed & set().union(*choices.values()))]
            if request.rank in RANK_KEYS:
                keys.insert(1, request.rank)
            roles = [guild.get_role(ids.get(key, 0)) for key in keys]
            if any(role is None or role_problem(role, me) for role in roles):
                log.error("Brakuje ról do wprowadzenia. Użyj /synchronizuj-role.")
                return False, failure
            await member.add_roles(*roles, reason="Zakończone wprowadzenie")
            old = [role for role in member.roles if role.id in (ids["newcomer"], ids.get("guest"))]
            await member.remove_roles(*old, reason="Zakończone wprowadzenie")
        except discord.HTTPException as error:
            log.warning("Nie udało się zakończyć wprowadzenia: %s", error)
            return False, failure

        await sync_access(guild, me, member.id, ids)
        await journal(self.bot, "🚪 Zakończone wprowadzenie", {"Kto": member.mention})
        await self.bot.get_cog("Verification").welcome(guild, member, request.nick)
        return True, (
            "Masz już dostęp do serwera. Przywitaj się na general!",
            "You now have access to the server. Say hello in general!",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Onboarding(bot))
