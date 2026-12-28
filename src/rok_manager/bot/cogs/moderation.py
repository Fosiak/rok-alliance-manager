"""Komendy /mod. R4 i R5 moderują członków, a wyrzuca i banuje tylko R5 lub DEV."""

from __future__ import annotations

import logging
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from rok_manager.bot.confirm import FAILED, ConfirmView
from rok_manager.bot.language import pick
from rok_manager.bot.role_safety import OFFICER_KEYS, is_officer
from rok_manager.database.moderation import ModerationRepository
from rok_manager.database.settings import SettingsRepository
from rok_manager.database.verification import VerificationRepository
from rok_manager.services.theme import Style, themed_embed

log = logging.getLogger(__name__)

ACTIONS = {
    "warn": ("⚠️", "Ostrzeżenie", "Warning"),
    "timeout": ("🔇", "Wyciszenie", "Timeout"),
    "untimeout": ("🔊", "Koniec wyciszenia", "Timeout removed"),
    "kick": ("👢", "Wyrzucenie z serwera", "Kick"),
    "ban": ("⛔", "Ban", "Ban"),
    "unban": ("🕊️", "Odbanowanie", "Unban"),
}
PERMISSIONS = {
    "moderate_members": "Wyślij członka na przerwę",
    "kick_members": "Wyrzuć członków",
    "ban_members": "Banuj członków",
    "manage_messages": "Zarządzaj wiadomościami",
    "manage_nicknames": "Zarządzaj pseudonimami",
    "manage_channels": "Zarządzaj kanałami",
}
DURATIONS = {
    "10 minut": 10,
    "1 godzina": 60,
    "6 godzin": 6 * 60,
    "1 dzień": 24 * 60,
    "7 dni": 7 * 24 * 60,
    "28 dni": 28 * 24 * 60,
}
# Te kanały są śladem działań zarządu, więc czyści je tylko DEV.
EVIDENCE = ("moderation_logs", "bot_logs", "requests")
WRITE_FLAGS = (
    "send_messages",
    "send_messages_in_threads",
    "create_public_threads",
    "create_private_threads",
)
WARNING_LIMIT = 3
Reason = app_commands.Range[str, 3, 300]


class Moderation(commands.Cog):
    mod = app_commands.Group(name="mod", description="Moderacja (R4, R5 i DEV)")

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.cases = ModerationRepository(bot.db)
        self.players = VerificationRepository(bot.db)
        self.settings = SettingsRepository(bot.db)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ids = await self.settings.load("role:")
        return is_officer(interaction.user, ids, self.bot.protection)

    # Sprawdzenia

    async def _me(self, guild: discord.Guild) -> discord.Member:
        return guild.me or await guild.fetch_member(self.bot.user.id)

    async def problem(
        self,
        interaction: discord.Interaction,
        target: discord.Member | discord.User | None,
        permission: str | None = None,
        leader: bool = False,
    ) -> str | None:
        """Zwraca powód odmowy. Zarządu, DEV, właściciela i botów komendy nie ruszają."""
        ids = await self.settings.load("role:")
        protection = self.bot.protection
        actor, guild = interaction.user, interaction.guild
        if not is_officer(actor, ids, protection):
            return "Moderować mogą tylko R4, R5 i DEV."
        if leader and not (
            protection.covers_member(actor) or any(r.id == ids.get("r5") for r in actor.roles)
        ):
            return "Wyrzucać i banować mogą tylko R5 i DEV."
        me = await self._me(guild)
        if permission and not getattr(me.guild_permissions, permission):
            return (
                f"BZW Bot potrzebuje uprawnienia „{PERMISSIONS[permission]}”. "
                "Właściciel włącza je w ustawieniach roli BZW Bot."
            )
        if target is None:
            return None
        if target.bot:
            return "Botów nie moderuję."
        if target.id == actor.id:
            return "Nie możesz użyć tej komendy na sobie."
        if target.id in (guild.owner_id, protection.dev_user_id):
            return "Ta osoba jest chroniona."
        if isinstance(target, discord.Member):
            if is_officer(target, ids, protection):
                return "R4, R5 i DEV są chronieni. Zajmuje się nimi właściciel."
            if target.top_role >= me.top_role:
                return "Rola tej osoby stoi zbyt wysoko dla bota."
        return None

    async def _record(
        self,
        interaction: discord.Interaction,
        target: discord.abc.User,
        action: str,
        reason: str,
        extra: str = "",
    ) -> int:
        """Zapisuje sprawę w bazie i na moderation-logs."""
        number = await self.cases.add(target.id, interaction.user.id, action, reason)
        emoji, name, _ = ACTIONS[action]
        fields = {
            "Osoba": f"{target.mention} (`{target.id}`)",
            "Kto": interaction.user.mention,
            "Powód": discord.utils.escape_markdown(reason),
        }
        if extra:
            fields["Czas"] = extra
        await self.log(f"{emoji} {name} • sprawa {number}", fields)
        return number

    async def log(self, title: str, fields: dict[str, str]) -> None:
        ids = await self.settings.load("channel:")
        channel = self.bot.get_channel(ids.get("moderation_logs", 0))
        if channel is None:
            return
        embed = themed_embed(title, style=Style.WAR)
        embed.timestamp = discord.utils.utcnow()
        for name, value in fields.items():
            embed.add_field(name=name, value=value[:1024], inline=name != "Powód")
        try:
            await channel.send(embed=embed)
        except discord.HTTPException as error:
            log.warning("Nie udało się zapisać sprawy na kanale: %s", error)

    async def _inform(
        self, guild: discord.Guild, target: discord.Member, action: str, reason: str, extra=""
    ) -> str:
        """Prywatna wiadomość w języku osoby. Zwraca dopisek, gdy nie można jej wysłać."""
        if not isinstance(target, discord.Member):
            return ""
        ids = await self.settings.load("role:")
        emoji, polish, english = ACTIONS[action]
        reason = discord.utils.escape_markdown(reason)
        embed = themed_embed(
            f"{emoji} {pick(target, ids, polish, english)}",
            f"**{guild.name}**\n{pick(target, ids, 'Powód', 'Reason')}: {reason}"
            + (f"\n{pick(target, ids, 'Czas', 'Duration')}: {extra}" if extra else ""),
            Style.WAR,
        )
        try:
            await target.send(embed=embed)
        except discord.HTTPException:
            return " Osoba ma zablokowane wiadomości prywatne, więc nie dostała powiadomienia."
        return ""

    async def _answer(self, interaction: discord.Interaction, text: str) -> None:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)

    def _audit(self, interaction: discord.Interaction, reason: str) -> str:
        return f"{reason} (użytkownik {interaction.user.id})"

    # Ostrzeżenia

    @mod.command(name="ostrzez", description="Ostrzega osobę i zapisuje to w historii")
    @app_commands.describe(osoba="Kogo ostrzec", powod="Powód, który zobaczy ta osoba")
    async def warn(
        self, interaction: discord.Interaction, osoba: discord.Member, powod: Reason
    ) -> None:
        if problem := await self.problem(interaction, osoba):
            await self._answer(interaction, problem)
            return
        await interaction.response.defer(ephemeral=True)
        number = await self._record(interaction, osoba, "warn", powod)
        note = await self._inform(interaction.guild, osoba, "warn", powod)
        history = await self.cases.history(osoba.id)
        active = sum(case.action == "warn" and not case.revoked for case in history)
        text = f"Ostrzeżenie {number} dla {osoba.mention}. Aktywne ostrzeżenia: {active}.{note}"
        if active >= WARNING_LIMIT:
            text += "\nTo już co najmniej trzecie. Rozważ wyciszenie przez `/mod wycisz`."
        await self._answer(interaction, text)

    @mod.command(name="cofnij-ostrzezenie", description="Cofa ostrzeżenie o podanym numerze")
    @app_commands.describe(numer="Numer sprawy z /mod historia")
    async def revoke(
        self, interaction: discord.Interaction, numer: app_commands.Range[int, 1]
    ) -> None:
        user_id = await self.cases.revoke_warning(numer)
        if user_id is None:
            await self._answer(interaction, "Nie ma aktywnego ostrzeżenia o tym numerze.")
            return
        await self._answer(interaction, f"Cofnięto ostrzeżenie {numer} dla <@{user_id}>.")
        await self.log(
            f"↩️ Cofnięte ostrzeżenie {numer}",
            {"Osoba": f"<@{user_id}>", "Kto": interaction.user.mention},
        )

    @mod.command(name="historia", description="Ostrzeżenia i kary danej osoby")
    async def history(self, interaction: discord.Interaction, osoba: discord.User) -> None:
        cases = await self.cases.history(osoba.id)
        lines = []
        for case in cases[:15]:
            emoji, name, _ = ACTIONS[case.action]
            reason = discord.utils.escape_markdown(case.reason[:100])
            line = f"`{case.id}` {emoji} {name}, {case.created_at[:10]}, <@{case.moderator_id}>"
            lines.append(f"~~{line}~~ (cofnięte)" if case.revoked else f"{line}\n{reason}")
        embed = themed_embed(
            f"📖 Historia: {osoba.display_name}", "\n".join(lines) or "Czysta karta.", Style.INFO
        )
        if len(cases) > len(lines):
            embed.add_field(name="Starsze sprawy", value=str(len(cases) - len(lines)))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # Kary

    @mod.command(name="wycisz", description="Wycisza osobę na wybrany czas")
    @app_commands.choices(
        czas=[app_commands.Choice(name=name, value=value) for name, value in DURATIONS.items()]
    )
    async def timeout(
        self,
        interaction: discord.Interaction,
        osoba: discord.Member,
        czas: app_commands.Choice[int],
        powod: Reason,
    ) -> None:
        if problem := await self.problem(interaction, osoba, "moderate_members"):
            await self._answer(interaction, problem)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await osoba.timeout(
                timedelta(minutes=czas.value), reason=self._audit(interaction, powod)
            )
        except discord.HTTPException as error:
            log.warning("Wyciszenie odrzucone: %s", error)
            await self._answer(interaction, FAILED)
            return
        await self._record(interaction, osoba, "timeout", powod, czas.name)
        note = await self._inform(interaction.guild, osoba, "timeout", powod, czas.name)
        await self._answer(interaction, f"Wyciszono {osoba.mention} na: {czas.name}.{note}")

    @mod.command(name="odcisz", description="Kończy wyciszenie przed czasem")
    async def untimeout(self, interaction: discord.Interaction, osoba: discord.Member) -> None:
        if problem := await self.problem(interaction, osoba, "moderate_members"):
            await self._answer(interaction, problem)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await osoba.timeout(None, reason=self._audit(interaction, "Koniec wyciszenia"))
        except discord.HTTPException as error:
            log.warning("Odciszenie odrzucone: %s", error)
            await self._answer(interaction, FAILED)
            return
        await self._record(interaction, osoba, "untimeout", "Zakończone przed czasem")
        await self._answer(interaction, f"{osoba.mention} może znowu pisać.")

    async def _confirm_removal(
        self,
        interaction: discord.Interaction,
        target: discord.Member | discord.User,
        action: str,
        permission: str,
        reason: str,
        execute,
    ) -> None:
        """Wspólne potwierdzenie wyrzucenia i bana."""
        if problem := await self.problem(interaction, target, permission, leader=True):
            await self._answer(interaction, problem)
            return

        async def confirm(click: discord.Interaction) -> str:
            if problem := await self.problem(click, target, permission, leader=True):
                return problem
            # Po usunięciu z serwera bot nie mógłby już napisać do tej osoby.
            note = await self._inform(click.guild, target, action, reason)
            await execute(self._audit(click, reason))
            number = await self._record(click, target, action, reason)
            return f"Gotowe, sprawa {number}: {target.mention}.{note}"

        emoji, name, _ = ACTIONS[action]
        embed = themed_embed(
            f"{emoji} {name}",
            f"**Osoba:** {target.mention} (`{target.id}`)\n"
            f"**Powód:** {discord.utils.escape_markdown(reason)}",
            Style.WAR,
        )
        await interaction.response.send_message(
            embed=embed, view=ConfirmView(confirm), ephemeral=True
        )

    @mod.command(name="wyrzuc", description="Wyrzuca osobę z serwera (R5 i DEV)")
    async def kick(
        self, interaction: discord.Interaction, osoba: discord.Member, powod: Reason
    ) -> None:
        async def execute(reason: str) -> None:
            await interaction.guild.kick(osoba, reason=reason)

        await self._confirm_removal(interaction, osoba, "kick", "kick_members", powod, execute)

    @mod.command(name="zbanuj", description="Banuje osobę, także spoza serwera (R5 i DEV)")
    @app_commands.describe(
        osoba="Osoba albo jej ID", usun_wiadomosci="Z ilu ostatnich dni usunąć jej wiadomości"
    )
    async def ban(
        self,
        interaction: discord.Interaction,
        osoba: discord.User,
        powod: Reason,
        usun_wiadomosci: app_commands.Range[int, 0, 7] = 0,
    ) -> None:
        async def execute(reason: str) -> None:
            await interaction.guild.ban(
                osoba, reason=reason, delete_message_seconds=usun_wiadomosci * 86400
            )

        await self._confirm_removal(interaction, osoba, "ban", "ban_members", powod, execute)

    @mod.command(name="odbanuj", description="Zdejmuje bana (R5 i DEV)")
    @app_commands.describe(osoba="Osoba albo jej ID, widoczne w /mod historia i logach")
    async def unban(self, interaction: discord.Interaction, osoba: discord.User) -> None:
        if problem := await self.problem(interaction, osoba, "ban_members", leader=True):
            await self._answer(interaction, problem)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.guild.unban(osoba, reason=self._audit(interaction, "Odbanowanie"))
        except discord.NotFound:
            await self._answer(interaction, "Ta osoba nie ma bana.")
            return
        except discord.HTTPException as error:
            log.warning("Odbanowanie odrzucone: %s", error)
            await self._answer(interaction, FAILED)
            return
        await self._record(interaction, osoba, "unban", "Ban zdjęty")
        await self._answer(interaction, f"Zdjęto bana: {osoba.mention}.")

    # Kanały i wiadomości

    @mod.command(name="wyczysc", description="Usuwa wiadomości osób na tym kanale")
    @app_commands.describe(zakres="Wszystko: także przypięte oraz wpisy i panele botów")
    @app_commands.choices(zakres=[app_commands.Choice(name="wszystko", value="all")])
    async def purge(self, interaction: discord.Interaction, zakres: str | None = None) -> None:
        everything = zakres == "all"
        channel = interaction.channel
        problem = await self.problem(interaction, None, "manage_messages")
        ids = await self.settings.load("channel:")
        evidence = channel.id in {ids.get(key) for key in EVIDENCE}
        if evidence and not self.bot.protection.covers_member(interaction.user):
            problem = problem or "Zapisy działań zarządu może wyczyścić tylko DEV."
        if problem:
            await self._answer(interaction, problem)
            return

        def selected(message: discord.Message) -> bool:
            return everything or not (message.pinned or message.author.bot)

        async def confirm(click: discord.Interaction) -> str:
            if problem := await self.problem(click, None, "manage_messages"):
                return problem
            fields = {
                "Kanał": channel.mention,
                "Kto": click.user.mention,
                "Zakres": "wszystko" if everything else "wiadomości osób",
            }
            try:
                deleted = await channel.purge(
                    limit=None,
                    check=selected,
                    reason=self._audit(click, "Czyszczenie kanału"),
                )
            except discord.HTTPException:
                # Część wiadomości mogła już zniknąć, więc ślad musi zostać.
                await self.log("🧹 Przerwane czyszczenie kanału", fields)
                raise
            await self.log("🧹 Czyszczenie kanału", fields | {"Usunięto": str(len(deleted))})
            return f"Kanał wyczyszczony. Usunięte wiadomości: {len(deleted)}."

        if everything:
            title = "🧹 Usunąć wszystko z tego kanału?"
            scope = (
                f"Z {channel.mention} znikną **wszystkie** wiadomości, także przypięte oraz "
                "wpisy, embedy i panele z przyciskami od bota."
            )
        else:
            title = "🧹 Usunąć wiadomości z tego kanału?"
            scope = (
                f"Z {channel.mention} znikną wszystkie wiadomości napisane przez ludzi. "
                "Przypięte oraz wpisy i panele botów zostaną."
            )
        await interaction.response.send_message(
            embed=themed_embed(
                title,
                f"{scope}\n"
                "Wiadomości starsze niż 14 dni Discord usuwa pojedynczo, więc może to potrwać.\n"
                "**Tego nie da się cofnąć.**",
                Style.WAR,
            ),
            view=ConfirmView(confirm),
            ephemeral=True,
        )

    @mod.command(name="zablokuj", description="Na tym kanale będą mogli pisać tylko R4 i R5")
    async def lock(self, interaction: discord.Interaction, powod: Reason) -> None:
        channel, guild = interaction.channel, interaction.guild
        if problem := await self.problem(interaction, None, "manage_channels"):
            await self._answer(interaction, problem)
            return
        if not isinstance(channel, discord.TextChannel):
            await self._answer(interaction, "Ta komenda działa na kanałach tekstowych.")
            return
        everyone = guild.default_role
        overwrites = dict(channel.overwrites)
        if overwrites.get(everyone, discord.PermissionOverwrite()).send_messages is False:
            await self._answer(interaction, "Zwykli członkowie i tak nie mogą tu pisać.")
            return
        ids = await self.settings.load("role:")
        writers = [guild.get_role(ids.get(key, 0)) for key in OFFICER_KEYS]
        # Bot musi zachować dostęp, żeby odblokować kanał.
        writers += [role for role in (await self._me(guild)).roles if role.managed]
        previous: dict[str, list[int]] = {}
        for role, value in [(everyone, False), *((role, True) for role in writers if role)]:
            current = overwrites.get(role, discord.PermissionOverwrite())
            previous[str(role.id)] = [part.value for part in current.pair()]
            changed = discord.PermissionOverwrite.from_pair(*current.pair())
            changed.update(**dict.fromkeys(WRITE_FLAGS, value))
            overwrites[role] = changed
        await interaction.response.defer(ephemeral=True)
        # Zapis przed zmianą: po awarii kanał nadal da się odblokować.
        await self.cases.save_lock(channel.id, previous)
        try:
            await channel.edit(overwrites=overwrites, reason=self._audit(interaction, powod))
        except discord.HTTPException as error:
            log.warning("Blokada kanału odrzucona: %s", error)
            await self.cases.delete_lock(channel.id)
            await self._answer(interaction, FAILED)
            return
        await self.log(
            "🔒 Zablokowany kanał",
            {"Kanał": channel.mention, "Kto": interaction.user.mention, "Powód": powod},
        )
        await self._answer(
            interaction, "Kanał zablokowany. Odblokujesz go przez `/mod odblokuj`."
        )

    @mod.command(name="odblokuj", description="Przywraca dostęp sprzed /mod zablokuj")
    async def unlock(self, interaction: discord.Interaction) -> None:
        channel, guild = interaction.channel, interaction.guild
        previous = await self.cases.load_lock(channel.id)
        problem = await self.problem(interaction, None, "manage_channels")
        if previous is None:
            problem = problem or "Ten kanał nie jest zablokowany przez `/mod zablokuj`."
        if problem:
            await self._answer(interaction, problem)
            return
        overwrites = dict(channel.overwrites)
        for role_id, (allow, deny) in previous.items():
            if role := guild.get_role(int(role_id)):
                overwrites[role] = discord.PermissionOverwrite.from_pair(
                    discord.Permissions(allow), discord.Permissions(deny)
                )
        await interaction.response.defer(ephemeral=True)
        try:
            await channel.edit(
                overwrites=overwrites, reason=self._audit(interaction, "Odblokowanie kanału")
            )
        except discord.HTTPException as error:
            log.warning("Odblokowanie kanału odrzucone: %s", error)
            await self._answer(interaction, FAILED)
            return
        await self.cases.delete_lock(channel.id)
        await self.log(
            "🔓 Odblokowany kanał", {"Kanał": channel.mention, "Kto": interaction.user.mention}
        )
        await self._answer(interaction, "Kanał odblokowany.")

    # Gracze

    @mod.command(name="nick", description="Ustawia nick na serwerze, pusty przywraca domyślny")
    async def nick(
        self,
        interaction: discord.Interaction,
        osoba: discord.Member,
        nick: app_commands.Range[str, 1, 32] | None = None,
    ) -> None:
        if problem := await self.problem(interaction, osoba, "manage_nicknames"):
            await self._answer(interaction, problem)
            return
        old = discord.utils.escape_markdown(osoba.display_name)
        await interaction.response.defer(ephemeral=True)
        try:
            await osoba.edit(nick=nick, reason=self._audit(interaction, "Zmiana nicku"))
        except discord.HTTPException as error:
            log.warning("Zmiana nicku odrzucona: %s", error)
            await self._answer(interaction, FAILED)
            return
        new = discord.utils.escape_markdown(nick) if nick else "domyślny"
        await self.log(
            "✏️ Zmiana nicku",
            {"Osoba": osoba.mention, "Z": old, "Na": new, "Kto": interaction.user.mention},
        )
        await self._answer(interaction, f"Nowy nick {osoba.mention}: {new}.")

    @mod.command(name="info", description="Dane gracza: ID gubernatora, nick, role i ostrzeżenia")
    async def info(self, interaction: discord.Interaction, osoba: discord.Member) -> None:
        player = await self.players.approved(osoba.id)
        history = await self.cases.history(osoba.id)
        active = sum(case.action == "warn" and not case.revoked for case in history)
        embed = themed_embed(f"🛡️ {osoba.display_name}", osoba.mention, Style.INFO)
        embed.set_thumbnail(url=osoba.display_avatar.url)
        nick = discord.utils.escape_markdown(player.nick) if player else "brak weryfikacji"
        embed.add_field(name="Nick w grze", value=nick)
        embed.add_field(name="ID gubernatora", value=player.governor_id if player else "-")
        embed.add_field(name="ID Discord", value=str(osoba.id))
        if osoba.joined_at:
            embed.add_field(name="Na serwerze od", value=discord.utils.format_dt(osoba.joined_at))
        embed.add_field(name="Aktywne ostrzeżenia", value=str(active))
        roles = [role.mention for role in reversed(osoba.roles) if not role.is_default()]
        embed.add_field(name="Role", value=" ".join(roles)[:1024] or "-", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @mod.command(name="znajdz", description="Szuka gracza po ID gubernatora lub nicku z gry")
    async def find(
        self, interaction: discord.Interaction, szukaj: app_commands.Range[str, 2, 32]
    ) -> None:
        players = await self.players.search(szukaj.strip())
        lines = [
            f"<@{p.user_id}>: {discord.utils.escape_markdown(p.nick)}, ID {p.governor_id}"
            for p in players
        ]
        embed = themed_embed("🔎 Gracze", "\n".join(lines) or "Nikogo nie znaleziono.", Style.INFO)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
