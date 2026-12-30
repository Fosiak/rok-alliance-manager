"""Weryfikacja: przycisk, formularz, decyzja administracji i nadanie jednej roli."""

from __future__ import annotations

import logging
import re

import discord
from discord import app_commands
from discord.ext import commands, tasks

from rok_manager.bot.access import LANGUAGES, sync_access
from rok_manager.bot.role_safety import RANK_KEYS, is_officer, role_problem
from rok_manager.database.settings import SettingsRepository
from rok_manager.database.verification import (
    Request,
    VerificationError,
    VerificationRepository,
    VerificationSettings,
)
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)

PANEL_TEXT = (
    "Aby zobaczyć kanały sojuszu, kliknij przycisk i podaj swoje **ID gubernatora** oraz "
    "**nick z gry**. Administracja sprawdzi zgłoszenie i nada Ci rolę.\n"
    "ID znajdziesz w grze po kliknięciu swojego awatara.\n\n"
    "To see the alliance channels, click the button and enter your **governor ID** and "
    "**in-game name**. The staff will review your request.\n"
    "You can find your ID in the game by tapping your avatar."
)
FAILURE = "Coś poszło nie tak, spróbuj później. / Something went wrong, please try again later."


ACTIONS = {
    "r1": "Zatwierdź jako R1",
    "r2": "R2",
    "r3": "R3",
    "approve": "Tylko Verified",
    "guest": "Gość",
    "reject": "Odrzuć",
}
STYLES = {
    "approve": discord.ButtonStyle.secondary,
    "guest": discord.ButtonStyle.secondary,
    "reject": discord.ButtonStyle.danger,
}


async def reply(interaction: discord.Interaction, text: str) -> None:
    """Odpowiada prywatnie, także po wcześniejszym defer."""
    if interaction.response.is_done():
        await interaction.followup.send(text, ephemeral=True)
    else:
        await interaction.response.send_message(text, ephemeral=True)


def request_embed(request: Request) -> discord.Embed:
    embed = themed_embed("Zgłoszenie weryfikacyjne", style=Style.INFO)
    embed.add_field(name="Osoba", value=f"<@{request.user_id}>")
    embed.add_field(name="Nick w grze", value=discord.utils.escape_markdown(request.nick))
    embed.add_field(name="ID gubernatora", value=request.governor_id)
    return embed


def welcome_embed(member: discord.Member, nick: str) -> discord.Embed:
    """Publiczne powitanie z nickiem i awatarem."""
    embed = themed_embed(
        f"⚔️ Bramy otwarte dla: {nick}!",
        f"{member.mention} dołącza pod sztandar **[BZW]**. Wznieśmy kielichy za nowego "
        "gubernatora!\n\n"
        f"🇬🇧 {member.mention} has joined the **[BZW]** banner. Raise your cups to our new "
        "governor!",
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


def next_step_embed(guild_name: str, nick: str, place: str) -> discord.Embed:
    """Prywatna instrukcja po zatwierdzeniu, przed wyborem ról."""
    return themed_embed(
        f"🛡️ Strażnicy Cię przepuścili, {nick}!",
        f"Został ostatni krok na **{guild_name}**: wejdź na {place}, kliknij **Dokończ wejście** "
        "i wybierz język oraz jednostki. Potem otworzy się cały serwer.\n\n"
        f"🇬🇧 One last step on **{guild_name}**: go to {place}, click **Finish joining** and "
        "choose your language and troops. Then the whole server will open.",
    )


def decision_embed(guild_name: str, nick: str, governor_id: str, approve: bool) -> discord.Embed:
    """Prywatne powiadomienie o decyzji."""
    if approve:
        embed = themed_embed(
            f"🏰 Witaj w twierdzy, {nick}!",
            f"Strażnicy potwierdzili Twoją tożsamość i bramy **{guild_name}** stoją otworem. "
            "Niech Twoje armie nie znają porażki!\n\n"
            f"🇬🇧 The guards have confirmed your identity. The gates of **{guild_name}** are "
            "open. May your armies know no defeat!",
        )
    else:
        embed = themed_embed(
            f"🛡️ Strażnicy wstrzymali Cię u bram, {nick}",
            f"Zgłoszenie na serwerze **{guild_name}** odrzucono. Sprawdź ID gubernatora i nick, "
            "a potem wyślij je ponownie.\n\n"
            f"🇬🇧 Your request on **{guild_name}** was rejected. Check your governor ID and "
            "name, then try again.",
            Style.WAR,
        )
    embed.add_field(name="Gubernator / Governor", value=nick)
    embed.add_field(name="ID", value=governor_id)
    return embed


class VerificationModal(discord.ui.Modal, title="Weryfikacja / Verification"):
    governor_id = discord.ui.Label(
        text="ID gubernatora / Governor ID",
        component=discord.ui.TextInput(min_length=5, max_length=12, placeholder="12345678"),
    )
    nick = discord.ui.Label(
        text="Nick w grze / In-game name",
        component=discord.ui.TextInput(max_length=32),
    )
    languages = discord.ui.Label(
        text="Język kanałów / Channel language",
        component=discord.ui.Select(
            min_values=1,
            max_values=2,
            options=[
                discord.SelectOption(label="Polski", value="polish", emoji="🇵🇱"),
                discord.SelectOption(label="English", value="english", emoji="🇬🇧"),
            ],
        ),
    )

    def __init__(self, cog: Verification) -> None:
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.submit(
            interaction,
            self.governor_id.component.value,
            self.nick.component.value,
            self.languages.component.values,
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.error("Błąd formularza weryfikacji", exc_info=error)
        await reply(interaction, FAILURE)


class PanelView(discord.ui.View):
    """Stały przycisk pod panelem. Działa także po restarcie bota."""

    def __init__(self, cog: Verification) -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Zweryfikuj się / Verify",
        style=discord.ButtonStyle.success,
        custom_id="bzw:verify:start",
    )
    async def start(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        await self.cog.start(interaction)


class DecisionButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"bzw:verify:(?P<action>approve|r1|r2|r3|guest|reject):(?P<id>[0-9]+)",
):
    """Przycisk decyzji. Numer zgłoszenia jest w custom_id, więc przetrwa restart."""

    def __init__(self, action: str, request_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label=ACTIONS[action],
                style=STYLES.get(action, discord.ButtonStyle.success),
                custom_id=f"bzw:verify:{action}:{request_id}",
            )
        )
        self.action = action
        self.request_id = request_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /
    ) -> DecisionButton:
        return cls(match["action"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("Verification")
        await cog.decide(interaction, self.request_id, self.action)


def decision_view(request_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    for action in ACTIONS:
        view.add_item(DecisionButton(action, request_id))
    return view


class Verification(commands.Cog):
    def __init__(
        self,
        bot: commands.Bot,
        repository: VerificationRepository,
        settings: SettingsRepository,
    ) -> None:
        self.bot = bot
        self.repository = repository
        self.settings = settings

    async def cog_load(self) -> None:
        self.bot.add_view(PanelView(self))
        self.bot.add_dynamic_items(DecisionButton)

    async def cog_unload(self) -> None:
        self.refresh_access.cancel()
        self.bot.remove_dynamic_items(DecisionButton)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if not self.refresh_access.is_running():
            self.refresh_access.start()

    @tasks.loop(hours=1)
    async def refresh_access(self) -> None:
        """Uwzględnia role zmienione ręcznie na Discordzie."""
        guild = self.bot.get_guild(self.bot.settings.guild_id)
        if guild is None:
            return
        try:
            role_ids = await self.settings.load("role:")
            for user_id in await self.repository.approved_users():
                await sync_access(guild, guild.me, user_id, role_ids)
        except Exception:
            log.exception("Błąd odświeżania dostępu")

    @app_commands.command(
        name="weryfikacja-panel", description="Wstawia panel weryfikacji na tym kanale"
    )
    @app_commands.describe(
        rola="Rola nadawana po zatwierdzeniu", zgloszenia="Prywatny kanał administracji"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def panel(
        self,
        interaction: discord.Interaction,
        rola: discord.Role,
        zgloszenia: discord.TextChannel,
    ) -> None:
        me = interaction.guild.me or await interaction.guild.fetch_member(self.bot.user.id)
        problem = role_problem(rola, me)
        if zgloszenia.permissions_for(interaction.guild.default_role).view_channel:
            problem = problem or "Kanał zgłoszeń musi być ukryty przed @everyone."
        access = zgloszenia.permissions_for(me)
        if not (access.view_channel and access.send_messages and access.embed_links):
            problem = problem or f"BZW Bot nie może pisać na {zgloszenia.mention}."
        if problem:
            await reply(interaction, problem)
            return

        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.channel.send(
                embed=themed_embed("🏰 Weryfikacja / Verification", PANEL_TEXT),
                view=PanelView(self),
            )
        except discord.Forbidden:
            await reply(interaction, "BZW Bot nie może pisać na tym kanale.")
            return
        await self.repository.save_settings(VerificationSettings(rola.id, zgloszenia.id))
        await reply(
            interaction, f"Panel gotowy. Rola: {rola.name}, zgłoszenia: {zgloszenia.mention}."
        )

    @app_commands.command(
        name="powitania", description="Ustawia kanał, na którym bot wita zweryfikowane osoby"
    )
    @app_commands.describe(kanal="Kanał powitań, na przykład general")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def welcome_channel(
        self, interaction: discord.Interaction, kanal: discord.TextChannel
    ) -> None:
        me = interaction.guild.me or await interaction.guild.fetch_member(self.bot.user.id)
        access = kanal.permissions_for(me)
        if not (access.view_channel and access.send_messages and access.embed_links):
            await reply(interaction, f"BZW Bot nie może pisać na {kanal.mention}.")
            return
        await self.repository.save_welcome_channel(kanal.id)
        # Podgląd widzi tylko osoba, która użyła komendy.
        await interaction.response.send_message(
            f"Powitania będą na {kanal.mention}. Tak wygląda powitanie:",
            embed=welcome_embed(interaction.user, interaction.user.display_name),
            ephemeral=True,
        )

    async def start(self, interaction: discord.Interaction) -> None:
        settings = await self.repository.load_settings()
        newcomer = (await self.settings.load("role:")).get("newcomer")
        if settings is None:
            await reply(interaction, FAILURE)
        elif any(role.id == newcomer for role in interaction.user.roles):
            await self.bot.get_cog("Onboarding").begin(interaction)
        elif any(role.id == settings.role_id for role in interaction.user.roles):
            await reply(interaction, "Masz już dostęp. / You are already verified.")
        else:
            await interaction.response.send_modal(VerificationModal(self))

    async def submit(
        self,
        interaction: discord.Interaction,
        governor_id: str,
        nick: str,
        languages: list[str] | tuple[str, ...] = (),
    ) -> None:
        governor_id, nick = governor_id.strip(), nick.strip()
        if not re.fullmatch(r"[0-9]{5,12}", governor_id) or not nick:
            await reply(
                interaction,
                "ID gubernatora to same cyfry (5-12), a nick nie może być pusty. / "
                "The governor ID must be 5-12 digits and the name cannot be empty.",
            )
            return
        await interaction.response.defer(ephemeral=True)
        settings = await self.repository.load_settings()
        channel = interaction.guild.get_channel(settings.staff_channel_id) if settings else None
        if channel is None:
            log.error("Brak kanału zgłoszeń. Użyj ponownie /weryfikacja-panel.")
            await reply(interaction, FAILURE)
            return
        try:
            request = await self.repository.create(
                interaction.user.id, governor_id, nick, ",".join(languages)
            )
        except VerificationError as error:
            await reply(interaction, str(error))
            return
        try:
            await channel.send(embed=request_embed(request), view=decision_view(request.id))
        except discord.HTTPException:
            log.exception("Nie udało się wysłać zgłoszenia %s", request.id)
            await self.repository.cancel(request.id)
            await reply(interaction, FAILURE)
            return
        log.info("Zgłoszenie %s od użytkownika %s", request.id, request.user_id)
        await reply(
            interaction,
            "Zgłoszenie wysłane, poczekaj na decyzję. / Request sent, please wait for a decision.",
        )

    async def decide(
        self, interaction: discord.Interaction, request_id: int, action: str
    ) -> None:
        approve = action != "reject"
        role_ids = await self.settings.load("role:")
        if not is_officer(interaction.user, role_ids, self.bot.protection):
            await reply(interaction, "Decydować mogą tylko R4 i R5.")
            return
        await interaction.response.defer()
        try:
            request = await self.repository.get(request_id)
            if request is None or request.status != "pending":
                raise VerificationError("To zgłoszenie jest już rozpatrzone lub nieaktualne.")
            # Najpierw rola, potem zapis: po błędzie Discorda zgłoszenie nadal czeka.
            member = await self._grant(interaction.guild, request, action) if approve else None
            rank = action if action in RANK_KEYS else ""
            await self.repository.decide(request_id, approve, interaction.user.id, rank)
        except VerificationError as error:
            await reply(interaction, str(error))
            return

        verdict = "Zatwierdzone" if approve else "Odrzucone"
        if action in RANK_KEYS:
            verdict += f" jako {action.upper()}"
        elif action == "guest":
            verdict += " jako gość"
        log.info("Zgłoszenie %s: %s przez %s", request_id, verdict, interaction.user.id)
        embed = request_embed(request)
        embed.add_field(name=verdict, value=interaction.user.mention, inline=False)
        await interaction.edit_original_response(embed=embed, view=None)
        if member and action != "guest" and self._newcomer(interaction.guild, role_ids):
            await self._invite_to_choose(interaction.guild, member, request.nick)
            return
        await self._notify(interaction.guild, member, request, approve)
        # Gość nie dołącza do sojuszu, więc bez publicznego powitania.
        if member and action != "guest":
            await self.welcome(interaction.guild, member, request.nick)

    def _newcomer(self, guild: discord.Guild, role_ids: dict[str, int]) -> discord.Role | None:
        """Rola przejściowa. Bez niej (stary układ) dostęp przychodzi od razu."""
        number = role_ids.get("newcomer")
        return guild.get_role(number) if number else None

    async def _invite_to_choose(
        self, guild: discord.Guild, member: discord.Member, nick: str
    ) -> None:
        channels = await self.settings.load("channel:")
        channel = guild.get_channel(channels.get("select_roles", 0))
        place = channel.mention if channel else "select-roles"
        embed = next_step_embed(guild.name, discord.utils.escape_markdown(nick), place)
        try:
            await member.send(embed=embed)
            return
        except discord.HTTPException:
            log.info("Nie można wysłać wiadomości prywatnej do %s", member.id)
        if channel is None:
            return
        try:
            # Zablokowane wiadomości prywatne: wołamy na kanale, a wpis zniknie po godzinie.
            await channel.send(
                content=member.mention,
                embed=embed,
                delete_after=3600,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[member]
                ),
            )
        except discord.HTTPException as error:
            log.warning("Nie udało się zaprosić do wyboru ról: %s", error)

    async def _grant(
        self, guild: discord.Guild, request: Request, action: str
    ) -> discord.Member:
        settings = await self.repository.load_settings()
        role = guild.get_role(settings.role_id) if settings else None
        if role is None:
            raise VerificationError("Nie ma roli weryfikacji. Użyj ponownie /weryfikacja-panel.")
        me = guild.me or await guild.fetch_member(self.bot.user.id)
        roles = [role]
        role_ids = await self.settings.load("role:")
        if action in RANK_KEYS or action == "guest":
            extra = guild.get_role(role_ids.get(action, 0))
            if extra is None:
                raise VerificationError("Ta rola nie jest gotowa. Użyj /synchronizuj-role.")
            roles = [extra] if action == "guest" else [role, extra]
        if action != "guest":
            keys = [key for key in request.languages.split(",") if key in LANGUAGES]
            chosen = [guild.get_role(role_ids.get(key, 0)) for key in keys]
            roles += [item for item in chosen if item]
        for item in roles:
            if problem := role_problem(item, me):
                raise VerificationError(problem)
        newcomer = self._newcomer(guild, role_ids)
        if newcomer and action != "guest":
            # Verified, ranga i język przyjdą dopiero po wyborze ról (cogs/onboarding.py).
            if problem := role_problem(newcomer, me):
                raise VerificationError(problem)
            roles = [newcomer]
        await self.repository.ensure_governor_free(request.governor_id, request.user_id)
        try:
            member = await guild.fetch_member(request.user_id)
            await member.add_roles(*roles, reason=f"Weryfikacja, zgłoszenie {request.id}")
        except discord.NotFound:
            raise VerificationError("Tej osoby nie ma już na serwerze.") from None
        except discord.HTTPException as error:
            log.warning("Nie udało się nadać roli: %s", error)
            raise VerificationError("Discord nie pozwolił nadać roli. Sprawdź logi bota.") from None
        await sync_access(guild, me, member.id, role_ids)
        return member

    async def _notify(
        self,
        guild: discord.Guild,
        member: discord.Member | None,
        request: Request,
        approve: bool,
    ) -> None:
        nick = discord.utils.escape_markdown(request.nick)
        try:
            member = member or await guild.fetch_member(request.user_id)
            await member.send(embed=decision_embed(guild.name, nick, request.governor_id, approve))
        except discord.HTTPException:
            log.info("Nie można wysłać wiadomości prywatnej do %s", request.user_id)

    async def welcome(self, guild: discord.Guild, member: discord.Member, nick: str) -> None:
        channel_id = await self.repository.load_welcome_channel()
        channel = guild.get_channel(channel_id) if channel_id else None
        if channel is None:
            return
        try:
            await channel.send(
                content=member.mention,
                embed=welcome_embed(member, discord.utils.escape_markdown(nick)),
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, roles=False, users=[member]
                ),
            )
        except discord.HTTPException as error:
            log.warning("Nie udało się wysłać powitania: %s", error)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Verification(bot, VerificationRepository(bot.db), SettingsRepository(bot.db)))
