"""Rangi R1-R3 i samodzielny wybór ról. R4, R5 i DEV nadaje tylko właściciel, ręcznie."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.role_safety import RANK_KEYS, is_officer, role_problem
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import ROLES
from rok_manager.services.self_roles import SELF_ROLE_GROUPS, SELF_ROLES, SelfRoleGroup
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)

PANEL_TEXT = (
    "Wybierz w menu poniżej, czym walczysz, o czym mamy Ci przypominać i w jakim języku "
    "rozmawiasz. Możesz zaznaczyć kilka pozycji.\n"
    "Nowy wybór **zastępuje** poprzedni w danym menu. Aby usunąć role, wyczyść wybór.\n\n"
    "🇬🇧 Use the menus below to choose your troops, notifications and language. You can pick "
    "several options.\n"
    "A new choice **replaces** the previous one in that menu. Clear it to remove the roles."
)
NOT_READY = "Role nie są jeszcze skonfigurowane. / Roles are not configured yet."
LOG_CHANNEL = "📑・moderation-logs"
RANK_CHOICES = [
    app_commands.Choice(name="R1・Recruit", value="r1"),
    app_commands.Choice(name="R2・Member", value="r2"),
    app_commands.Choice(name="R3・Veteran", value="r3"),
    app_commands.Choice(name="Bez rangi", value="none"),
]


class SelfRoleSelect(discord.ui.Select):
    def __init__(self, cog: Roles, group: SelfRoleGroup) -> None:
        super().__init__(
            custom_id=f"bzw:selfrole:{group.key}",
            placeholder=group.placeholder,
            min_values=0,
            max_values=len(group.roles),
            options=[
                discord.SelectOption(label=role.name, value=role.key, emoji=role.emoji)
                for role in group.roles
            ],
        )
        self.cog = cog
        self.group = group

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.cog.choose(interaction, self.group, set(self.values))


class SelfRoleView(discord.ui.View):
    """Stały panel. Działa także po restarcie bota."""

    def __init__(self, cog: Roles) -> None:
        super().__init__(timeout=None)
        for group in SELF_ROLE_GROUPS:
            self.add_item(SelfRoleSelect(cog, group))


class Roles(commands.Cog):
    def __init__(self, bot: commands.Bot, settings: SettingsRepository) -> None:
        self.bot = bot
        self.settings = settings

    async def cog_load(self) -> None:
        self.bot.add_view(SelfRoleView(self))

    async def _me(self, guild: discord.Guild) -> discord.Member:
        return guild.me or await guild.fetch_member(self.bot.user.id)

    @app_commands.command(
        name="synchronizuj-role", description="Zapisuje w bocie role z układu serwera"
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def sync_roles(self, interaction: discord.Interaction) -> None:
        names = {spec.key: spec.name for spec in ROLES} | {r.key: r.name for r in SELF_ROLES}
        found: dict[str, int] = {}
        for key, name in names.items():
            matches = [role for role in interaction.guild.roles if role.name == name]
            if len(matches) == 1 and not matches[0].managed:
                found[f"role:{key}"] = matches[0].id
        for channel in interaction.guild.text_channels:
            if channel.name == LOG_CHANNEL:
                found["log_channel_id"] = channel.id
        await self.settings.save(found)
        required = {spec.key: spec.name for spec in ROLES if spec.create}
        required |= {role.key: role.name for role in SELF_ROLES}
        missing = [name for key, name in required.items() if f"role:{key}" not in found]
        text = f"Zapisane role: {sum(key.startswith('role:') for key in found)}."
        if missing:
            text += f"\nBrakuje: {', '.join(missing)}."
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="role-panel", description="Wstawia panel wyboru ról na tym kanale")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def role_panel(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        ids = await self.settings.load("role:")
        if any(role.key not in ids for role in SELF_ROLES):
            await interaction.followup.send("Najpierw użyj /synchronizuj-role.", ephemeral=True)
            return
        try:
            await interaction.channel.send(
                embed=themed_embed("🎭 Zbrojownia ról / Role Armoury", PANEL_TEXT),
                view=SelfRoleView(self),
            )
        except discord.Forbidden:
            text = "BZW Bot nie może pisać na tym kanale."
        else:
            text = "Panel gotowy."
        await interaction.followup.send(text, ephemeral=True)

    async def choose(
        self, interaction: discord.Interaction, group: SelfRoleGroup, chosen: set[str]
    ) -> None:
        """Dodaje i zdejmuje wyłącznie role z tej grupy."""
        await interaction.response.defer(ephemeral=True)
        ids = await self.settings.load("role:")
        me = await self._me(interaction.guild)
        owned = {role.id for role in interaction.user.roles}
        add, remove = [], []
        for item in group.roles:
            role = interaction.guild.get_role(ids.get(item.key, 0))
            if role is None or role_problem(role, me):
                log.error("Rola %s jest niedostępna. Użyj /synchronizuj-role.", item.name)
                await interaction.followup.send(NOT_READY, ephemeral=True)
                return
            if item.key in chosen and role.id not in owned:
                add.append(role)
            elif item.key not in chosen and role.id in owned:
                remove.append(role)
        try:
            if add:
                await interaction.user.add_roles(*add, reason="Samodzielny wybór ról")
            if remove:
                await interaction.user.remove_roles(*remove, reason="Samodzielny wybór ról")
        except discord.HTTPException as error:
            log.warning("Nie udało się zmienić ról: %s", error)
            await interaction.followup.send(
                "Nie udało się zmienić ról. / Could not update your roles.", ephemeral=True
            )
            return
        names = [f"{item.emoji} {item.name}" for item in group.roles if item.key in chosen]
        await interaction.followup.send(
            f"✅ {group.placeholder}: {', '.join(names) or 'brak / none'}", ephemeral=True
        )

    @app_commands.command(name="ranga", description="Nadaje rangę R1-R3 (dla R4 i R5)")
    @app_commands.describe(osoba="Komu zmienić rangę", ranga="Nowa ranga z gry")
    @app_commands.choices(ranga=RANK_CHOICES)
    async def rank(
        self,
        interaction: discord.Interaction,
        osoba: discord.Member,
        ranga: app_commands.Choice[str],
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        text = await self.change_rank(interaction, osoba, ranga.value)
        await interaction.followup.send(text, ephemeral=True)

    async def change_rank(
        self, interaction: discord.Interaction, member: discord.Member, rank: str
    ) -> str:
        ids = await self.settings.load("role:")
        protection = self.bot.protection
        if not is_officer(interaction.user, ids, protection):
            return "Rangi mogą nadawać tylko R4 i R5."
        if member.bot:
            return "Boty nie mają rang."
        if member.id != interaction.user.id and is_officer(member, ids, protection):
            return "Rang R4, R5 i DEV bot nie zmienia. Robi to właściciel serwera."
        roles = {key: interaction.guild.get_role(ids.get(key, 0)) for key in RANK_KEYS}
        me = await self._me(interaction.guild)
        if any(role is None or role_problem(role, me) for role in roles.values()):
            return "Rangi nie są gotowe. Właściciel musi użyć /synchronizuj-role."

        new = roles.get(rank)
        old = [role for role in roles.values() if role in member.roles and role != new]
        reason = f"Ranga zmieniona przez {interaction.user.id}"
        try:
            if new and new not in member.roles:
                await member.add_roles(new, reason=reason)
            if old:
                await member.remove_roles(*old, reason=reason)
        except discord.HTTPException as error:
            log.warning("Nie udało się zmienić rangi: %s", error)
            return "Discord nie pozwolił zmienić rangi. Sprawdź logi bota."
        label = new.name if new else "bez rangi"
        log.info("Ranga %s: %s przez %s", member.id, label, interaction.user.id)
        await self._report(interaction, member, label)
        return f"{member.mention}: {label}."

    async def _report(
        self, interaction: discord.Interaction, member: discord.Member, label: str
    ) -> None:
        saved = await self.settings.load("log_channel_id")
        channel = interaction.guild.get_channel(saved.get("", 0))
        if channel is None:
            return
        embed = themed_embed("🎖️ Zmiana rangi", style=Style.INFO)
        embed.add_field(name="Osoba", value=member.mention)
        embed.add_field(name="Ranga", value=label)
        embed.add_field(name="Zmienił(a)", value=interaction.user.mention)
        try:
            await channel.send(embed=embed)
        except discord.HTTPException as error:
            log.warning("Nie udało się zapisać zmiany rangi na kanale: %s", error)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Roles(bot, SettingsRepository(bot.db)))
