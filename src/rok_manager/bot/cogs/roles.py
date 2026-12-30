"""Rangi R1-R3 i samodzielny wybór ról. R4, R5 i DEV nadaje tylko właściciel, ręcznie."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.access import sync_access
from rok_manager.bot.journal import journal
from rok_manager.bot.language import pick
from rok_manager.bot.role_safety import RANK_KEYS, is_officer, role_problem
from rok_manager.database.settings import SettingsRepository
from rok_manager.server_setup.layout import CATEGORIES, ROLES
from rok_manager.services.self_roles import SELF_ROLE_GROUPS, SELF_ROLES, SelfRoleGroup
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)

FINISH_ID = "bzw:onboarding:start"
PANEL_TEXT = (
    "**Nowa osoba?** Kliknij **Dokończ wejście**. Po wyborze języka i jednostek otworzy się "
    "cały serwer.\n"
    "🇬🇧 **New here?** Click **Finish joining**. The whole server opens once you choose your "
    "language and troops.\n\n"
    "**Masz już dostęp?**\n"
    "Wybierz w menu poniżej, czym walczysz, o czym mamy Ci przypominać i w jakim języku "
    "rozmawiasz. Możesz zaznaczyć kilka pozycji.\n"
    "Nowy wybór **zastępuje** poprzedni w danym menu. Aby usunąć role, wyczyść wybór.\n\n"
    "🇬🇧 Use the menus below to choose your troops, notifications and language. You can pick "
    "several options.\n"
    "A new choice **replaces** the previous one in that menu. Clear it to remove the roles."
)
PANEL_TITLE = "🎭 Zbrojownia ról / Role Armoury"
NOT_READY = "Role nie są jeszcze skonfigurowane. / Roles are not configured yet."
RANK_CHOICES = [
    app_commands.Choice(name="R1・Recruit", value="r1"),
    app_commands.Choice(name="R2・Member", value="r2"),
    app_commands.Choice(name="R3・Veteran", value="r3"),
    app_commands.Choice(name="Bez rangi", value="none"),
    app_commands.Choice(name="Odbierz cały dostęp", value="out"),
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
        self.cog = cog

    @discord.ui.button(
        label="Dokończ wejście / Finish joining",
        emoji="🚪",
        style=discord.ButtonStyle.success,
        custom_id=FINISH_ID,
        row=4,
    )
    async def finish(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        await self.cog.bot.get_cog("Onboarding").begin(interaction)


class Roles(commands.Cog):
    def __init__(self, bot: commands.Bot, settings: SettingsRepository) -> None:
        self.bot = bot
        self.settings = settings
        self.announced = False

    async def cog_load(self) -> None:
        self.bot.add_view(SelfRoleView(self))

    async def _me(self, guild: discord.Guild) -> discord.Member:
        return guild.me or await guild.fetch_member(self.bot.user.id)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Po każdym starcie zapamiętuje role i kanały, więc nie trzeba robić tego ręcznie."""
        guild = self.bot.get_guild(self.bot.settings.guild_id)
        if guild is None:
            return
        _, missing = await self.sync_ids(guild)
        await self.refresh_panel(guild)
        if not self.announced:
            self.announced = True
            await journal(
                self.bot, "🟢 Bot uruchomiony", {"Brakuje": ", ".join(missing) or "niczego"}
            )

    async def refresh_panel(self, guild: discord.Guild) -> None:
        """Dodaje do panelu przycisk wejścia. Bez niego nowe osoby nie dostałyby dostępu."""
        channels = await self.settings.load("channel:")
        channel = guild.get_channel(channels.get("select_roles", 0))
        ids = await self.settings.load("role:")
        if channel is None or any(role.key not in ids for role in SELF_ROLES):
            return
        embed = themed_embed(PANEL_TITLE, PANEL_TEXT)
        try:
            async for message in channel.history(limit=50):
                buttons = {
                    getattr(item, "custom_id", None)
                    for row in message.components
                    for item in getattr(row, "children", ())
                }
                if message.author.id != self.bot.user.id or "bzw:selfrole:units" not in buttons:
                    continue
                if FINISH_ID not in buttons:
                    await message.edit(embed=embed, view=SelfRoleView(self))
                return
            await channel.send(embed=embed, view=SelfRoleView(self))
        except discord.HTTPException as error:
            log.warning("Nie udało się odświeżyć panelu ról: %s", error)

    async def sync_ids(self, guild: discord.Guild) -> tuple[int, list[str]]:
        """Zapisuje ID elementów o jednoznacznej nazwie. Zwraca liczbę ról i braki."""
        wanted = {f"role:{spec.key}": spec.name for spec in ROLES}
        wanted |= {f"role:{role.key}": role.name for role in SELF_ROLES}
        optional = {f"role:{spec.key}" for spec in ROLES if not spec.create}
        channels = {f"channel:{ch.key}": ch.name for c in CATEGORIES for ch in c.channels}
        roles = [role for role in guild.roles if not role.managed]
        found: dict[str, int] = {}
        for names, items in ((wanted, roles), (channels, guild.channels)):
            for key, name in names.items():
                matches = [item for item in items if item.name == name]
                if len(matches) == 1:
                    found[key] = matches[0].id
        await self.settings.save(found)
        # Zmiana nazwy nie jest brakiem, dopóki zapisane ID nadal istnieje.
        known = await self.settings.load("role:")
        known_channels = await self.settings.load("channel:")
        missing = [
            name
            for key, name in wanted.items()
            if key not in optional and guild.get_role(known.get(key[5:], 0)) is None
        ]
        missing += [
            name
            for key, name in channels.items()
            if guild.get_channel(known_channels.get(key[8:], 0)) is None
        ]
        return sum(key in found for key in wanted), missing

    @app_commands.command(
        name="synchronizuj-role", description="Zapisuje w bocie role i kanały z układu serwera"
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def sync_roles(self, interaction: discord.Interaction) -> None:
        count, missing = await self.sync_ids(interaction.guild)
        text = f"Zapisane role: {count}."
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
                embed=themed_embed(PANEL_TITLE, PANEL_TEXT),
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
        if group.key == "languages" and not chosen:
            chosen = {item.key for item in group.roles}  # bez wyboru widać obie wersje
        await interaction.response.defer(ephemeral=True)
        ids = await self.settings.load("role:")
        me = await self._me(interaction.guild)
        owned = {role.id for role in interaction.user.roles}
        if ids.get("newcomer") in owned:
            # Role języka otwierają kanały, więc nowa osoba wybiera je w oknie wejścia.
            await interaction.followup.send(
                "Kliknij **Dokończ wejście** pod menu. / Click **Finish joining** below the menus.",
                ephemeral=True,
            )
            return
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
                pick(
                    interaction.user,
                    ids,
                    "Nie udało się zmienić ról.",
                    "Could not update your roles.",
                ),
                ephemeral=True,
            )
            return
        if group.key == "languages":
            await sync_access(interaction.guild, me, interaction.user.id, ids)
        names = [f"{item.emoji} {item.name}" for item in group.roles if item.key in chosen]
        # Odpowiedź uwzględnia język wybrany przed chwilą.
        chosen_ids = {ids[key] for key in chosen} if group.key == "languages" else owned
        member = SimpleNamespace(roles=[discord.Object(i) for i in chosen_ids])
        text = ", ".join(names)
        reply = pick(
            member,
            ids,
            f"✅ Twój wybór: {text or 'brak'}",
            f"✅ Your choice: {text or 'none'}",
        )
        await interaction.followup.send(reply, ephemeral=True)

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
        gaining = [new] if new else []
        losing = list(roles.values())
        newcomer = interaction.guild.get_role(ids.get("newcomer", 0))
        if newcomer and newcomer in member.roles:
            losing.append(newcomer)
            if rank != "out":
                # Zarząd wpuszcza osobę, która nie dokończyła wyboru ról.
                verified = interaction.guild.get_role(ids.get("verified", 0))
                if verified is None or role_problem(verified, me):
                    return "Rola Verified nie jest gotowa. Użyj /synchronizuj-role."
                gaining.append(verified)
        if rank == "out":
            extra = [interaction.guild.get_role(ids.get(key, 0)) for key in ("verified", "guest")]
            if any(role is None or role_problem(role, me) for role in extra):
                return "Role Verified i Guest nie są gotowe. Użyj /synchronizuj-role."
            losing += extra
        old = [role for role in losing if role in member.roles and role != new]
        reason = f"Ranga zmieniona przez {interaction.user.id}"
        try:
            if added := [role for role in gaining if role not in member.roles]:
                await member.add_roles(*added, reason=reason)
            if old:
                await member.remove_roles(*old, reason=reason)
        except discord.HTTPException as error:
            log.warning("Nie udało się zmienić rangi: %s", error)
            return "Discord nie pozwolił zmienić rangi. Sprawdź logi bota."
        await sync_access(interaction.guild, me, member.id, ids)
        label = new.name if new else "bez dostępu" if rank == "out" else "bez rangi"
        log.info("Ranga %s: %s przez %s", member.id, label, interaction.user.id)
        await self._report(interaction, member, label)
        return f"{member.mention}: {label}."

    async def _report(
        self, interaction: discord.Interaction, member: discord.Member, label: str
    ) -> None:
        saved = await self.settings.load("channel:")
        channel = interaction.guild.get_channel(saved.get("moderation_logs", 0))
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
