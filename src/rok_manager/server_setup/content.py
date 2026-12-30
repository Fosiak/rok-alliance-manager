"""Stałe embedy na kanałach. {klucz} zamienia się w link do kanału z layout.py."""

from __future__ import annotations

from dataclasses import dataclass

from rok_manager.services.theme import Style


@dataclass(frozen=True, slots=True)
class Post:
    """Baner oraz wersja polska i angielska. title jest nazwą wpisu, gdy kanał to forum."""

    channel: str
    banner: str
    title_pl: str
    text_pl: str
    title_en: str
    text_en: str
    style: Style = Style.GOLD
    key: str = ""  # wymagany, gdy na kanale jest więcej niż jeden wpis
    tags: tuple[str, ...] = ()
    sources: tuple[tuple[str, str], ...] = ()

    @property
    def id(self) -> str:
        return self.key or self.channel


POSTS = (
    Post(
        "welcome",
        "welcome",
        "🏰 Witaj w twierdzy Faryzeuszy, gubernatorze!",
        "Nad murami królestwa **4254** powiewa sztandar **[BZW]**. Budujemy, walczymy "
        "i świętujemy razem, a przed nami pierwsze wielkie KvK.\n\n"
        "**⚜️ Twoja droga do bram**\n"
        "**I.** Przeczytaj prawa sojuszu: {rules}\n"
        "**II.** Podaj ID gubernatora strażnikom: {verification}\n"
        "**III.** Gdy strażnicy Cię przepuszczą, wybierz język i jednostki na kanale "
        "select-roles, a otworzy się cały serwer\n\n"
        "Masz pytanie? Już teraz możesz pisać w tawernie: {general}\n\n"
        "**🗺️ Co czeka za murami**\n"
        "💬 **Community**: rozmowy, pytania i screenshoty\n"
        "🏰 **Alliance**: rozkazy, wydarzenia i wsparcie dla członków\n"
        "📚 **RoK Academy**: poradniki i dowódcy\n"
        "🎁 **Game Events**: kalendarz i kody podarunkowe",
        "🏰 Welcome to the stronghold, Governor!",
        "The **[BZW]** banner flies over kingdom **4254**. We build, fight and celebrate "
        "together, and our first great KvK lies ahead.\n\n"
        "**⚜️ Your path to the gates**\n"
        "**I.** Read the laws of the alliance: {rules}\n"
        "**II.** Give your governor ID to the guards: {verification}\n"
        "**III.** Once the guards let you in, choose your language and troops in the "
        "select-roles channel and the whole server will open\n\n"
        "Any questions? You can already write in the tavern: {general}",
    ),
    Post(
        "rules",
        "rules",
        "📜 Prawa sojuszu",
        "**I. Szacunek.** Bez obrażania, nękania i dyskryminacji.\n"
        "**II. Porządek.** Bez spamu i reklam. Pisz na właściwych kanałach.\n"
        "**III. Prawda.** Weryfikuj się własnym ID i używaj nicku z gry.\n"
        "**IV. Tajemnica.** Rozkazy i strategie sojuszu nie wychodzą poza serwer.\n"
        "**V. Bezpieczeństwo.** Nie podawaj nikomu haseł ani kodów. Zarząd nigdy o nie nie "
        "poprosi.\n"
        "**VI. Uczciwość.** Bez handlu kontami, oszustw i podejrzanych linków.\n"
        "**VII. Dowodzenie.** W sprawach sojuszu decydują R4 i R5.\n\n"
        "⚖️ Za złamanie zasad grozi upomnienie, wyciszenie lub usunięcie z serwera.",
        "📜 Laws of the alliance",
        "**I. Respect.** No insults, harassment or discrimination.\n"
        "**II. Order.** No spam or ads. Use the right channels.\n"
        "**III. Truth.** Verify with your own ID and use your in-game name.\n"
        "**IV. Secrecy.** Alliance orders and strategies stay on this server.\n"
        "**V. Safety.** Never share passwords or codes. The staff will never ask for them.\n"
        "**VI. Honesty.** No account trading, scams or suspicious links.\n"
        "**VII. Command.** R4 and R5 decide on alliance matters.\n\n"
        "⚖️ Breaking the rules may lead to a warning, a timeout or removal.",
        Style.INFO,
    ),
    Post(
        "announcements",
        "announcements",
        "📯 Królewskie obwieszczenia",
        "Gdy zabrzmi róg, czytaj tutaj. Znajdziesz tu najważniejsze wiadomości sojuszu: "
        "decyzje zarządu, zmiany na serwerze i przygotowania do KvK.\n\n"
        "Piszą tu tylko **R4** i **R5**. Pytania zadawaj na {questions}.",
        "📯 Royal decrees",
        "When the horn sounds, look here for the most important alliance news.\n\n"
        "Only **R4** and **R5** post here. Ask questions in {questions}.",
    ),
    Post(
        "general",
        "community",
        "🍺 Tawerna pod Złotym Sztandarem",
        "Odłóż miecz, usiądź przy ogniu i opowiedz o swoich bitwach. To miejsce na luźne "
        "rozmowy o grze i nie tylko.\n\n"
        "❓ Potrzebujesz rady? {questions}\n"
        "📸 Masz się czym pochwalić? {screenshots}\n"
        "🤖 Komendy bota: {bot_commands}",
        "🍺 The Golden Banner Tavern",
        "Lay down your sword, sit by the fire and share your battle stories.\n\n"
        "❓ Need advice? {questions}\n"
        "📸 Something to show off? {screenshots}\n"
        "🤖 Bot commands: {bot_commands}",
    ),
    Post(
        "orders",
        "alliance",
        "⚔️ Rozkazy dowództwa",
        "Tu zapadają decyzje, które prowadzą nas do zwycięstwa. Rozkazy wydają **R4** i **R5**: "
        "cele, terytorium, zbiórki i zadania dla członków.\n\n"
        "Sprawdzaj ten kanał przed każdą wspólną akcją. Omówienie: {alliance_chat}",
        "⚔️ Orders from command",
        "Orders come from **R4** and **R5**: targets, territory, rallies and member tasks.\n\n"
        "Check this channel before every joint action. Discussion: {alliance_chat}",
        Style.WAR,
    ),
    Post(
        "events",
        "events",
        "🏹 Wyprawy sojuszu",
        "Forty barbarzyńców, wspólne zbiórki i wydarzenia sojuszu. Terminy podajemy w czasie "
        "gry **UTC**.\n\n"
        "Nie możesz przyjść? Daj znać na {alliance_chat}.",
        "🏹 Alliance expeditions",
        "Barbarian forts, rallies and alliance events. Times are given in game time, **UTC**.\n\n"
        "Can't make it? Let us know in {alliance_chat}.",
    ),
    Post(
        "support",
        "alliance",
        "🤝 Wezwij sojuszników",
        "Brakuje surowców albo zbliża się wróg? Napisz tutaj. Skopiuj wzór:\n"
        "```\nPotrzebuję: surowce / posiłki\nCo i ile:\nKoordynaty X, Y:\nDo kiedy (UTC):\n```\n"
        "Gdy pomoc dotrze, dodaj reakcję ✅ do swojej prośby.",
        "🤝 Call your allies",
        "Short on resources or under attack? Copy this form:\n"
        "```\nI need: resources / reinforcements\nWhat and how much:\nCoordinates X, Y:\n"
        "Until (UTC):\n```\n"
        "When help arrives, react to your request with ✅.",
        Style.WAR,
    ),
    Post(
        "calendar",
        "events",
        "📅 Kalendarz królestwa",
        "Tu pojawią się terminy wydarzeń w grze i wskazówki, jak się do nich przygotować. "
        "Wszystkie godziny są w czasie gry **UTC**.",
        "📅 Kingdom calendar",
        "Dates of in-game events and tips on how to prepare. All times are in game time, "
        "**UTC**.",
        Style.INFO,
    ),
    Post(
        "gift_codes",
        "events",
        "🎁 Skarbiec z kodami",
        "Zarząd publikuje tu sprawdzone kody podarunkowe. Kody mają termin ważności, więc "
        "nie zwlekaj.\n\n"
        "Znasz nowy kod? Podaj go na {general}.\n"
        "🔒 Do odebrania nagrody nikt nie potrzebuje Twojego hasła.",
        "🎁 The code treasury",
        "Checked gift codes are posted here. Codes expire, so don't wait.\n\n"
        "Know a new code? Share it in {general}.\n"
        "🔒 Nobody needs your password to redeem a code.",
    ),
    Post(
        "leadership_chat",
        "leadership",
        "👑 Rada wojenna",
        "Sala narad **R4** i **R5**. Tu planujemy sojusz, dyplomację i wojny.\n\n"
        "📝 Zgłoszenia nowych osób: {requests}\n"
        "📑 Logi moderacji: {moderation_logs}\n"
        "📢 Ogłoszenia dla wszystkich: {announcements}\n"
        "⚔️ Rozkazy dla członków: {orders}\n\n"
        "**🛠️ Komendy dowództwa**\n"
        "`/dodaj`: poradnik, ogłoszenie, rozkaz, kalendarz, kod, wydarzenie. Wpis trafia na kanał "
        "PL i EN, z tłumaczeniem na życzenie\n"
        "`/dodaj uzupelnienie`: nowa część istniejącego poradnika\n"
        "`/poradniki`: usuwanie poradników, własne rodzaje i tagi\n"
        "`/napisz`: wiadomość jako bot\n"
        "`/napisz-do`: prywatna wiadomość od bota\n"
        "`/serwer`: nowa kategoria, nowy kanał, edycja kanału\n"
        "`/ranga`: rangi R1-R3 i odebranie dostępu\n"
        "`/mod`: ostrzeżenia, wyciszenia, bany, czyszczenie i blokada kanału, dane gracza\n"
        "`/pomoc`: pełna lista komend\n"
        "Przed publikacją zawsze zobaczysz podgląd.",
        "👑 War council",
        "The council chamber of **R4** and **R5**. Alliance plans, diplomacy and war.\n\n"
        "📝 New member requests: {requests}\n"
        "⚔️ Orders for members: {orders}\n\n"
        "**🛠️ Leader commands**\n"
        "`/dodaj` (add): guide, announcement, order, calendar, gift code, event. Posts go to the "
        "PL and EN channels, translated on request\n"
        "`/dodaj uzupelnienie` (supplement): a new part of an existing guide\n"
        "`/poradniki` (guides): delete guides, manage your own types and tags\n"
        "`/napisz` (write): a message sent as the bot\n"
        "`/napisz-do` (write to): a private message from the bot\n"
        "`/serwer` (server): new category, new channel, edit a channel\n"
        "`/ranga` (rank): ranks R1-R3 and removing access\n"
        "`/mod`: warnings, timeouts, bans, channel clean-up and lock, player info\n"
        "`/pomoc` (help): all commands\n"
        "You always see a preview before publishing.",
        Style.WAR,
    ),
    Post(
        "bot_logs",
        "leadership",
        "📑 Dziennik bota",
        "Tu bot zapisuje swoją pracę:\n"
        "▫️ uruchomienie i brakujące role lub kanały\n"
        "▫️ użyte komendy zarządu: kto i co\n"
        "▫️ opublikowane wpisy z linkiem\n"
        "▫️ nowe i zmienione kanały\n"
        "▫️ błędy komend, bez poufnych szczegółów\n\n"
        "Zmiany rang są na {moderation_logs}.",
        "📑 Bot journal",
        "The bot records its starts, leader commands, published posts, channel changes and "
        "errors here.",
        Style.INFO,
    ),
    Post(
        "bot_testing",
        "leadership",
        "🧪 Poligon bota",
        "Miejsce na próby, których nie widzi nikt poza DEV i botami.\n\n"
        "**Lista kontrolna po każdej zmianie bota**\n"
        "▫️ `/ping` i `/status`\n"
        "▫️ `/dodaj kod`: obejrzyj podgląd i kliknij Anuluj\n"
        "▫️ `/dodaj wydarzenie`: sprawdź formularz i podgląd\n"
        "▫️ `/serwer kanal`: obejrzyj podgląd i kliknij Anuluj\n"
        "▫️ sprawdź wpisy na {bot_logs}",
        "🧪 Bot training ground",
        "A place for tests, visible only to DEV and the bots. After every bot change, run "
        "through the checklist above.",
        Style.INFO,
    ),
    Post(
        "game_guides",
        "academy",
        "📖 Jak korzystać z Akademii",
        "Każdy poradnik to osobny wpis. Użyj **tagów**, żeby znaleźć temat, etap gry albo "
        "język.\n\n"
        "**Dobry poradnik zawiera**\n"
        "▫️ dla kogo jest i na jakim etapie gry\n"
        "▫️ konkretne kroki\n"
        "▫️ źródło informacji\n"
        "▫️ datę ostatniej aktualizacji\n\n"
        "Komentować może każdy zweryfikowany, a wpisy tworzą twórcy poradników i zarząd.",
        "📖 How to use the Academy",
        "Every guide is a separate post. Use **tags** to find a topic, game stage or language.\n\n"
        "A good guide says who it is for, lists clear steps, names its source and shows the "
        "date of the last update.",
        Style.INFO,
    ),
    Post(
        "commander_guides",
        "commanders",
        "⚔️ Wzór poradnika o dowódcy",
        "Jeden dowódca to jeden wpis. Skopiuj wzór:\n"
        "```\nDowódca:\nZastosowanie:\nEtap gry:\nZalecane umiejętności:\nPriorytet rzeźb:\n"
        "Drzewko talentów:\nParowania:\nEkwipunek:\nMocne strony:\nSłabe strony:\n"
        "Dla F2P:\nDla Low Spender:\nŹródło:\nAktualizacja:\n```\n"
        "Dodaj tagi jednostki, rzadkości i etapu gry.",
        "⚔️ Commander guide template",
        "One commander, one post. Cover the role, game stage, skills, sculpture priority, "
        "talents, pairings, equipment, strengths and weaknesses, advice for F2P and low "
        "spenders, the source and the update date.",
        Style.WAR,
    ),
)
