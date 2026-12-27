"""Pierwsze poradniki Akademii. Liczby pochodzą ze stron podanych w sources."""

from __future__ import annotations

from rok_manager.server_setup.content import Post
from rok_manager.services.theme import Style

CHECKED = "2026-12-27"
ROK_GUIDES = "https://riseofkingdomsguides.com"
BEGINNER = ("RoK Guides: Beginner", f"{ROK_GUIDES}/rise-of-kingdoms-beginners-guide/")
HEAVEN = ("Heaven Guardian: Beginner", "https://heaven-guardian.com/rise-of-kingdoms-beginners-guide/")

GUIDES = (
    Post(
        "game_guides",
        "academy",
        "🏰 Pierwsze tygodnie: rozwój miasta",
        "**Dla kogo:** nowi gracze, F2P i Low Spender, przed KvK 1.\n\n"
        "**I. Ratusz jest najważniejszy.** Ulepszaj go oraz budynki, których wymaga jego "
        "następny poziom. Resztę zostaw na później.\n"
        "**II. Drugi budowniczy na stałe.** Daje go VIP 6, więc to pierwszy cel dla klejnotów.\n"
        "**III. Akademia pracuje cały czas.** Najpierw technologie ekonomiczne, potem wojskowe "
        "potrzebne do kolejnego poziomu jednostek.\n"
        "**IV. Najpierw pomoc sojuszu, potem przyspieszenia.** Poproś o pomoc przy każdej "
        "budowie i badaniu. Uniwersalne przyspieszenia zachowaj na badania i wydarzenia.\n"
        "**V. Punkty akcji nie mogą stać pełne.** Przy pełnym pasku się nie odnawiają. Wydawaj "
        "je na barbarzyńców i forty, a mikstury trzymaj na wydarzenia.\n\n"
        "**⚠️ Częste błędy**\n"
        "▫️ atakowanie innych na początku, przez co tracisz tarczę pokoju\n"
        "▫️ rozwijanie wielu dowódców naraz\n"
        "▫️ zużywanie przyspieszeń bez planu\n\n"
        "❓ Masz pytanie? {questions}",
        "🏰 First weeks: growing your city",
        "**For:** new players, F2P and low spenders, before KvK 1.\n\n"
        "**I. City Hall first.** Upgrade it and only the buildings its next level requires.\n"
        "**II. Permanent second builder.** It comes with VIP 6, your first goal for gems.\n"
        "**III. Keep the Academy busy.** Economy first, then the military research needed for "
        "your next troop tier.\n"
        "**IV. Alliance help before speedups.** Save universal speedups for research and "
        "events.\n"
        "**V. Never cap your action points.** They stop regenerating when full. Spend them on "
        "barbarians and forts, keep the potions for events.\n\n"
        "**⚠️ Common mistakes:** attacking others early and losing your peace shield, levelling "
        "many commanders at once, using speedups without a plan.",
        Style.INFO,
        key="guide_city",
        tags=("Early Game", "City", "F2P", "PL", "EN"),
        sources=(BEGINNER, HEAVEN),
    ),
    Post(
        "game_guides",
        "academy",
        "💎 Klejnoty i VIP: na co wydawać",
        "**Dla kogo:** F2P i Low Spender na każdym etapie.\n\n"
        "**Zasada:** 1 klejnot to 1 punkt VIP. Punkty wpadają też za codzienne logowanie, "
        "prezenty sojuszu i sklep sojuszu.\n\n"
        "**Cele po kolei**\n"
        "▫️ **VIP 6** (11 500 pkt): drugi budowniczy na stałe\n"
        "▫️ **VIP 8** (35 000 pkt): lepsza codzienna skrzynia\n"
        "▫️ **VIP 10** (150 000 pkt): 1 legendarna rzeźba dziennie\n"
        "▫️ **VIP 12** (350 000 pkt): 2 legendarne rzeźby dziennie\n"
        "▫️ **VIP 14** (750 000 pkt): 3 legendarne rzeźby dziennie\n\n"
        "**Jak oszczędzać**\n"
        "**I.** Do VIP 6 dąż od razu, bo drugi budowniczy przyspiesza wszystko.\n"
        "**II.** Potem zbieraj klejnoty i wydawaj je podczas **More Than Gems**. Dostajesz "
        "wtedy i punkty VIP, i nagrody wydarzenia. Progi sprawdź w grze.\n"
        "**III.** Nie wydawaj klejnotów na surowce ani drobne przyspieszenia. To nasza rada, "
        "bo surowce zbierzesz za darmo.",
        "💎 Gems and VIP: what to spend on",
        "**For:** F2P and low spenders at any stage.\n\n"
        "**Rule:** 1 gem equals 1 VIP point. You also get points from daily login, alliance "
        "gifts and the alliance shop.\n\n"
        "**Goals:** VIP 6 (11,500) permanent second builder, VIP 8 (35,000) better daily chest, "
        "VIP 10 (150,000) 1 legendary sculpture a day, VIP 12 (350,000) 2 a day, "
        "VIP 14 (750,000) 3 a day.\n\n"
        "**I.** Go for VIP 6 right away.\n"
        "**II.** Then save gems for **More Than Gems** to get VIP points and event rewards "
        "together. Check the tiers in game.\n"
        "**III.** Our advice: don't spend gems on resources or small speedups.",
        key="guide_vip",
        tags=("Gems and VIP", "Early Game", "F2P", "PL", "EN"),
        sources=(("RoK Guides: VIP", f"{ROK_GUIDES}/vip-guide/"), BEGINNER, HEAVEN),
    ),
    Post(
        "game_guides",
        "academy",
        "🌾 Zbieranie surowców bez straty czasu",
        "**Dla kogo:** wszyscy przed KvK 1.\n\n"
        "**I. Zbieraj na terytorium sojuszu.** Daje to **+25%** do szybkości.\n"
        "**II. Główny dowódca z drzewkiem zbierania.** Na przykład Constance, Joan of Arc, "
        "Gaius Marius, Centurion, Šárka lub Cleopatra VII. Talenty działają tylko u głównego "
        "dowódcy.\n"
        "**III. Drzewko do poziomu 37.** Odblokowuje talent Superior Tools, który daje około "
        "25% szybkości.\n"
        "**IV. Wysyłaj machiny oblężnicze T1.** Unoszą dużo więcej surowców niż inne jednostki.\n"
        "**V. Marsze przed snem.** Wyślij wszystkie, zanim wyjdziesz z gry.\n\n"
        "**Dodatkowe premie:** runy na mapie, przedmioty przyspieszające, VIP, technologie "
        "i tytuły.\n"
        "Swoją łączną premię sprawdzisz w Ratuszu, pod ikoną wykresu.\n\n"
        "🤝 Brakuje surowców? {support}",
        "🌾 Gathering without wasting time",
        "**For:** everyone before KvK 1.\n\n"
        "**I. Gather on alliance territory** for **+25%** speed.\n"
        "**II. Use a primary commander with the gathering tree**, such as Constance, Joan of "
        "Arc, Gaius Marius, Centurion, Šárka or Cleopatra VII. Only the primary commander's "
        "talents work.\n"
        "**III. Reach level 37** for Superior Tools, about 25% speed.\n"
        "**IV. Send T1 siege units.** They carry far more than other troops.\n"
        "**V. Send every march before you log off.**\n\n"
        "**More bonuses:** map runes, boost items, VIP, technology and titles. Your total is in "
        "City Hall, under the graph icon.",
        key="guide_gathering",
        tags=("Resources", "Early Game", "F2P", "PL", "EN"),
        sources=(
            ("RoK Guides: Gathering", f"{ROK_GUIDES}/farming-gathering-guide/"),
            HEAVEN,
        ),
    ),
    Post(
        "game_guides",
        "leadership",
        "🔥 KvK 1: co to jest i jak się przygotować",
        "**Dla kogo:** wszyscy, którzy idą z nami na pierwsze KvK.\n\n"
        "**Co to jest?** Osiem królestw walczy na wspólnej mapie, Zaginionym Królestwie. Walka "
        "trwa około 50 dni, a wcześniej jest etap przygotowawczy, który zaczyna się, gdy "
        "królestwo ma mniej więcej 75-95 dni.\n\n"
        "**Wejście:** źródła podają Ratusz 16 lub 17. Celuj w **17**, wtedy wejdziesz na pewno.\n\n"
        "**Punkty honoru** dają barbarzyńcy, forty, zbieranie surowców, ruiny, ołtarze "
        "i zajmowanie Świętych Miejsc.\n\n"
        "**⚕️ Pilnuj szpitala.** Gdy brakuje miejsca, ranni giną na stałe. Lecz na bieżąco "
        "i ulepsz szpitale przed KvK.\n\n"
        "**Lista przygotowań**\n"
        "▫️ surowce i przyspieszenia na leczenie\n"
        "▫️ mikstury punktów akcji\n"
        "▫️ tarcze i teleporty\n"
        "▫️ jeden mocny marsz zamiast pięciu słabych\n\n"
        "⚔️ Cele sojuszu ogłaszamy na {orders}.",
        "🔥 KvK 1: what it is and how to prepare",
        "**For:** everyone joining our first KvK.\n\n"
        "**What is it?** Eight kingdoms fight on one map, the Lost Kingdom. It lasts about 50 "
        "days, after a preparation stage that starts when the kingdom is roughly 75-95 days "
        "old.\n\n"
        "**Entry:** sources say City Hall 16 or 17. Aim for **17** to be safe.\n\n"
        "**Honor** comes from barbarians, forts, gathering, ruins, altars and Holy Sites.\n\n"
        "**⚕️ Watch your hospital.** With no room left, wounded troops die for good.\n\n"
        "**Prepare:** resources and speedups for healing, action point potions, shields and "
        "teleports, one strong march instead of five weak ones.\n\n"
        "⚔️ Alliance goals: {orders}",
        Style.WAR,
        key="guide_kvk1",
        tags=("KvK Basics", "KvK 1", "Early Game", "PL", "EN"),
        sources=(
            ("RoK Guides: Lost Kingdom", f"{ROK_GUIDES}/the-lost-kingdom-kvk-guide/"),
            ("One Chilled Gamer: KvK 1", "https://onechilledgamer.com/rise-of-kingdoms-kvk-1-guide"),
            ("Theria: Lost Kingdom", "https://theriagames.com/rise-of-kingdoms/guides/lost-kingdom"),
        ),
    ),
    Post(
        "commander_guides",
        "commanders",
        "🛡️ Pierwsi dowódcy: w kogo inwestować",
        "**Dla kogo:** F2P i Low Spender, przed KvK 1.\n\n"
        "**Zasada numer jeden:** najpierw skończ **jeden** marsz. Rzeźby rozrzucone po wielu "
        "dowódcach to najczęstszy błąd.\n\n"
        "**Dobry początek**\n"
        "▫️ **Sun Tzu** (epicki): wszystkie porównane przez nas źródła go polecają. Obrażenia "
        "obszarowe i szybka furia, dobry także na KvK 1\n"
        "▫️ **Joan of Arc**: wsparcie mieszanych jednostek, a do tego dobrze zbiera surowce\n"
        "▫️ **Baibars**: kawaleria, barbarzyńcy i walka na mapie. Para z Sun Tzu\n"
        "▫️ **Lohar** i **Boudica**: barbarzyńcy i zdobywanie doświadczenia\n\n"
        "**O czym pamiętać**\n"
        "**I.** W marszu działają talenty tylko głównego dowódcy.\n"
        "**II.** Uniwersalne legendarne rzeźby zachowaj na przemyślany plan.\n"
        "**III.** Ulubieńcy z KvK 1 słabną później, więc nie wydawaj na nich wszystkiego.\n\n"
        "Listy najlepszych dowódców to opinie i zmieniają się z aktualizacjami gry.",
        "🛡️ First commanders: who to invest in",
        "**For:** F2P and low spenders, before KvK 1.\n\n"
        "**Rule number one:** finish **one** march first.\n\n"
        "▫️ **Sun Tzu** (epic): recommended by every source we compared, area damage and fast "
        "rage, good in KvK 1\n"
        "▫️ **Joan of Arc**: supports mixed troops and gathers well\n"
        "▫️ **Baibars**: cavalry, barbarians and open field. Pairs with Sun Tzu\n"
        "▫️ **Lohar** and **Boudica**: barbarians and experience\n\n"
        "**I.** Only the primary commander's talents work in a march.\n"
        "**II.** Save universal legendary sculptures for a long-term plan.\n"
        "**III.** KvK 1 favourites fade later, so don't spend everything on them.\n\n"
        "Tier lists are opinions and change with game updates.",
        Style.WAR,
        key="guide_first_commanders",
        tags=("Epic", "Early Game", "F2P", "PL", "EN"),
        sources=(
            (
                "BlueStacks: Epic Commanders (2020)",
                "https://www.bluestacks.com/blog/game-guides/rise-of-kingdoms/"
                "rok-epic-commanders-guide-en.html",
            ),
            (
                "TOPUPlive: Tier List (sklep / shop)",
                "https://www.topuplive.com/news/rise-of-kingdoms-commanders-tier-list.html",
            ),
            (
                "LDShop: KvK Tier List (sklep / shop)",
                "https://www.ldshop.gg/blog/rise-of-kingdoms/kvk-tier-list.html",
            ),
        ),
    ),
)
