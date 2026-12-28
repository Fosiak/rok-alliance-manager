# Plan serwera Discord

Status: zaakceptowany przez właściciela 27 grudnia 2026. Układ opisuje
`src/rok_manager/server_setup/layout.py`, a wdraża polecenie z README. Punkt 1 to stan sprzed
wdrożenia.

## 1. Stan obecny

- 4 kategorie i 10 kanałów, 4 role (`BZW Bot`, `BZW Admin`, `Członek`, `@everyone`), 3 osoby
  razem z botami.
- Funkcja Community wyłączona, więc nie ma kanałów Forum.
- Poziom weryfikacji Discorda: brak. Wymóg 2FA dla moderacji: wyłączony.
- `BZW Admin` ma za dużo uprawnień, m.in. banowanie, wyrzucanie i Zarządzanie serwerem.
- `@everyone` może używać wzmianek @everyone i @here.

## 2. Struktura: 28 kanałów zamiast 85

Pełna propozycja to 85 kanałów w 12 kategoriach. Mieści się w limicie Discorda (500), ale przy
nowym serwerze większość byłaby pusta. Forum z tagami i komendy bota dają to samo w 28 kanałach
i 10 kategoriach. Kanał można wydzielić później, gdy temat naprawdę urośnie.

```
📌 START HERE
├── 👋・welcome                    z informacjami o sojuszu
├── 📜・rules
├── ✅・verification
├── 📢・announcements
└── 🎭・select-roles

💬 COMMUNITY
├── 💬・general
├── ❓・questions-and-help         także sugestie
├── 📸・screenshots                także osiągnięcia
└── 🤖・bot-commands               kalkulatory i statystyki jako komendy

🏰 ALLIANCE
├── 📢・alliance-orders            także terytorium
├── 📅・alliance-events            także forty, zapisy przez bota
├── 💬・alliance-chat              nowy, prywatna rozmowa sojuszu
└── 🤝・support-requests           surowce i posiłki

📚 ROK ACADEMY
├── 📖・game-guides [FORUM]
└── ⚔️・commander-guides [FORUM]

🌍 KINGDOM VS KINGDOM             ukryta do przygotowań do KvK 1
├── 🎯・kvk-requirements
└── 🗺️・war-strategy

🎁 GAME EVENTS
├── 📅・event-calendar
└── 🎁・gift-codes

🤝 DIPLOMACY                      tworzona przy pierwszym dyplomacie
└── 💬・diplomatic-chat

🔊 VOICE CHANNELS
├── 🔊・General
├── 🔊・Alliance Operations         forty i KvK
└── 🔊・R4-R5 Meeting

🔒 ALLIANCE LEADERSHIP
├── 💬・leadership-chat
├── 📝・verification-requests
└── 📑・moderation-logs

🛠️ DEVELOPMENT
├── 🧪・bot-testing
└── 📑・bot-logs                   błędy i operacje administracyjne
```

### Co zastępuje pominięte kanały

| Pominięte | Zastępuje |
|---|---|
| 10 kanałów akademii | forum `game-guides` z tagami, słownik jako przypięty wpis |
| 10 kanałów o dowódcach | forum `commander-guides`: jeden wpis na dowódcę ma talenty, parowania i ekwipunek |
| kvk-1, kvk-2, kvk-3, Season of Conquest, podstawy | tagi w forach |
| Kanały poszczególnych wydarzeń i event-guides | tag Events w `game-guides` |
| 5 kalkulatorów | komendy na `bot-commands` |
| member-roster i trzy kanały statystyk | komendy bota, dane w SQLite |
| recruitment, member-management | `verification-requests` i komendy |
| r5-management, r4-r5-chat, planowanie, dyplomacja zarządu | `leadership-chat` i wątki |
| dev-chat, konfiguracja, logi błędów i MCP, kopie, changelog | `bot-logs`, dziennik zdarzeń Discorda, pliki lokalne i GitHub |

### Tagi forów

Discord pozwala na 20 tagów na forum i 5 na wpis.

- `game-guides` (17): Early Game, City, Technology, Gems and VIP, Resources, Combat, Troops,
  Events, KvK Basics, KvK 1, KvK 2, KvK 3, Season of Conquest, F2P, Low Spender, PL, EN.
- `commander-guides` (19): Infantry, Cavalry, Archer, Gathering, Peacekeeping, Epic, Legendary,
  Open Field, Rally, Garrison, Early Game, KvK 1, KvK 2, KvK 3, Season of Conquest, F2P,
  Low Spender, PL, EN.

### Przejście z obecnej struktury

Tylko zmiany nazw i przeniesienia, bez usuwania. ID się nie zmieniają, więc weryfikacja
i historia zostają.

| Teraz | Po zmianie |
|---|---|
| 🏛️ Ratusz | 📌 START HERE |
| witaj, regulamin, ogłoszenia, wybór-ról | welcome, rules, announcements, select-roles |
| weryfikacja | verification, w START HERE |
| 🍺 Tawerna | 💬 COMMUNITY |
| ogólny, pytania-i-pomoc, osiągnięcia | general, questions-and-help, screenshots |
| Kanały głosowe, Ogólne | VOICE CHANNELS, General |
| 👑 Zamek, zgłoszenia | ALLIANCE LEADERSHIP, verification-requests |
| rola Członek | Verified |

## 3. Hierarchia ról

Od najwyższej do najniższej. „Od razu” oznacza role tworzone przy wdrożeniu.

| Rola | Kolor | Uprawnienia na całym serwerze | Kiedy | Kto nadaje |
|---|---|---|---|---|
| DEV | #FF0055 | Administrator, osobno na liście | od razu | tylko właściciel, ręcznie |
| R5・Leader | #F1C40F | brak | od razu | DEV, ręcznie |
| R4・Officer | #E74C3C | brak | od razu | DEV, ręcznie |
| Moderator | #E67E22 | wyciszanie, zarządzanie wiadomościami i wątkami | gdy będzie osoba | DEV, ręcznie |
| Alliance Manager | #1ABC9C | brak | gdy będzie osoba | DEV, ręcznie |
| Guide Creator | #9B59B6 | brak | gdy będzie osoba | DEV, ręcznie |
| BZW Bot | #5865F2 | patrz punkt 5 | istnieje | Discord |
| BZW Admin | #7289DA | patrz punkt 5 | istnieje | Discord |
| R3・Veteran | #3498DB | brak | od razu | R4 i R5 komendą |
| R2・Member | #2ECC71 | brak | od razu | R4 i R5 komendą |
| R1・Recruit | #95A5A6 | brak | od razu | R4 i R5 komendą |
| Verified | #27AE60 | brak | dziś „Członek” | bot po zatwierdzeniu |
| Diplomat | #D35400 | brak | z kategorią DIPLOMACY | bot po zatwierdzeniu |
| Alliance Ally | #16A085 | brak | gdy będzie potrzebna | bot po zatwierdzeniu |
| Guest | #7F8C8D | brak | od razu | bot po zatwierdzeniu |
| Role wybierane samodzielnie | domyślny | brak | z panelem select-roles | użytkownik |
| @everyone | domyślny | bez wzmianek @everyone i zaproszeń | istnieje | Discord |

Różnice względem wymagań:

- **Bez roli Unverified.** Osoba bez ról jest niezweryfikowana, a jej dostęp określa @everyone.
  Rola wymagałaby dodatkowego intentu i działającego bota przy każdym wejściu.
- **Verified nie oznacza członka sojuszu.** Daje dostęp do społeczności i poradników. Dostęp do
  ALLIANCE dają dopiero rangi R1-R5.
- **R5 nie nada R4 komendą.** Bot musiałby stać nad R4, a to jest sprzeczne z zasadą, że boty nie
  zarządzają R4 i R5. Rangi R4 i R5 nadaje DEV.
- **Bez osobnych ról Bots i Xenon.** `BZW Admin` jest już osobną aplikacją MCP.
- **Role wybierane:** na start powiadomienia, języki i typ jednostek. Styl wydatków jest
  opcjonalny. Wszystkie muszą być poniżej `BZW Bot`.

## 4. Macierz uprawnień

`-` nie widzi, `C` czyta, `K` czyta i komentuje wpisy, `P` pisze. Uprawnienia się sumują, więc
osoba z R2 i Guide Creator ma oba zestawy. DEV jako Administrator widzi wszystko.

| Kategoria lub kanał | Bez roli | Guest | Ally | Diplomat | Verified | R1-R3 | Guide Creator | Alliance Manager | Moderator | R4 | R5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| welcome, rules, verification | C | C | C | C | C | C | C | C | C | C | C |
| announcements | - | C | C | C | C | C | C | C | C | P | P |
| select-roles | - | - | - | - | C | C | C | C | C | C | C |
| COMMUNITY | - | P | P | - | P | P | P | P | P | P | P |
| alliance-orders | - | - | - | - | - | C | - | P | - | P | P |
| alliance-events | - | - | - | - | - | C | - | P | - | P | P |
| alliance-chat, support-requests | - | - | - | - | - | P | - | P | - | P | P |
| ROK ACADEMY | - | - | - | - | K | K | P | K | K | P | P |
| kvk-requirements | - | - | - | - | - | C | - | P | - | P | P |
| war-strategy | - | - | - | - | - | P | - | P | - | P | P |
| GAME EVENTS | - | - | - | - | C | C | C | P | C | P | P |
| DIPLOMACY | - | - | - | P | - | - | - | - | - | P | P |
| Głosowy General | - | P | P | - | P | P | P | P | P | P | P |
| Alliance Operations | - | - | - | - | - | P | - | P | - | P | P |
| R4-R5 Meeting | - | - | - | - | - | - | - | - | - | P | P |
| leadership-chat | - | - | - | - | - | - | - | - | - | P | P |
| verification-requests | - | - | - | - | - | - | - | C, decyduje | - | C, decyduje | C, decyduje |
| moderation-logs | - | - | - | - | - | - | - | - | C | C | C |
| DEVELOPMENT | - | - | - | - | - | - | - | - | - | - | - |

- `BZW Bot` i `BZW Admin` mają dostęp do wszystkich kategorii, bo inaczej nie mogłyby
  publikować treści i tworzyć kanałów.
- Uprawnienia są ustawiane na kategorii. Wyjątki dotyczą kanałów, które w tabeli mają osobny
  wiersz.
- Wzmianki @everyone: R4 i R5 tylko na `announcements` i `alliance-orders`.

## 5. Uprawnienia botów

| Bot | Uprawnienia |
|---|---|
| BZW Bot | wyświetlanie kanałów, wysyłanie wiadomości, linki, historia, zarządzanie rolami, zarządzanie kanałami (dla `/serwer`), a dla `/mod`: wyciszanie, wyrzucanie, banowanie, wiadomości, wątki i pseudonimy |
| BZW Admin | wyświetlanie kanałów, wysyłanie wiadomości, linki, historia, zarządzanie kanałami, zarządzanie rolami |

Żaden bot nie ma uprawnienia Administrator. Moderacja w bocie (np. wyciszanie) dostanie
dodatkowe uprawnienia dopiero, gdy powstanie.

## 6. Ochrona DEV

Co zapewnia Discord:

- Bot nie może nadać, zmienić ani usunąć roli stojącej na równi z jego najwyższą rolą lub wyżej.
- Właściciela serwera nie da się wyrzucić, zbanować ani ograniczyć rolą.

Co dołoży projekt:

- `DEV_USER_ID` i `DEV_ROLE_ID` w `.env`. Komendy i narzędzia MCP odmówią każdej operacji na nich.
- Bot nadaje role wyłącznie z listy dozwolonych. DEV, R5, R4 i Moderator nigdy na niej nie będą.
- Bot przy starcie sprawdza kolejność ról i ostrzega, gdy jest zła.
- Operacje administracyjne trafiają do `bot-logs`.

Czego nie da się zagwarantować:

- Osoba z uprawnieniem Administrator lub Zarządzanie serwerem może zmienić wiele ustawień,
  dlatego R5 ich nie dostaje.
- Kto zdobędzie token bota, ma jego uprawnienia i omija zabezpieczenia w kodzie.
- Kto przejmie konto właściciela, ma pełną kontrolę. Najważniejsza ochrona to 2FA na tym koncie.

## 7. Wdrożenie

Każdy krok kończy się sprawdzeniem.

1. **Ręcznie, właściciel:** 2FA na koncie, ograniczenie uprawnień botów i @everyone, włączenie
   Community, utworzenie DEV i nadanie jej sobie. Role DEV i Moderator trzeba utworzyć ręcznie,
   bo narzędzia celowo nie nadają takich uprawnień. Role powyżej botów trzeba też przeciągnąć
   ręcznie, bo bot nie może przesuwać ról ponad siebie.
2. **Kod:** plik z opisem struktury i polecenie, które pokazuje różnice, a zmienia serwer dopiero
   po dodaniu `--apply`. Rozpoznaje kanały po zapisanych ID, więc nie tworzy duplikatów, niczego
   nie usuwa i działa bez Claude. Przed zmianą robi kopię.
3. **Serwer:** podgląd, akceptacja, wdrożenie i test widoku każdej roli.
4. **Bot:** ochrona DEV, komenda rang, wybór typu dostępu przy zatwierdzaniu (R1, Guest, Ally,
   Diplomat), decyzje dla R4 i R5 bez uprawnienia Zarządzanie rolami, panel select-roles, logi.
5. **Treść:** welcome, rules i pierwsze poradniki ze źródłami i datą aktualizacji.

## 8. Decyzje właściciela

Przyjęto warianty zalecane.

1. Liczba kanałów: 28 (zalecane) czy pełne 85.
2. Nazwy: angielskie z tego planu (zalecane przy graczach z różnych krajów) czy obecny styl
   z Ratuszem i Tawerną.
3. Języki: jeden zestaw kanałów z treścią PL i EN (zalecane) czy osobne kanały dla każdego
   języka. Wcześniejsze ustalenie mówiło o kanałach zależnych od języka oraz o hiszpańskim
   i francuskim.
