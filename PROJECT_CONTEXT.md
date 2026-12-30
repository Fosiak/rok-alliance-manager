# Kontekst projektu

## Sojusz

- Nazwa: Faryzeusze, skrót: BZW, królestwo: 4254.
- Etap gry: Early Game, przed KvK 1.

## Ustalenia

- Budżet: 0 zł miesięcznie. Kod w prywatnym repozytorium GitHub.
- Rozwój lokalny, produkcja później na darmowym planie Bot-Hosting.net.
- Kod nie zależy od dostawcy hostingu.
- Bot nie zależy od MCP, Claude ani usług AI. MCP to opcjonalne narzędzie lokalne.
- Dwie aplikacje Discord z osobnymi tokenami: `BZW Bot` (bot) i `BZW Admin` (MCP).
- Baza: SQLite przez aiosqlite.
- Administracja (kanały, role, uprawnienia, poradniki, ogłoszenia, embedy, szablony,
  konfiguracja) jest możliwa bez MCP i bez edycji kodu.
- Serwer testowy zostanie później przerobiony na właściwy.

## Serwer Discord

- Języki na start: polski, angielski, hiszpański, francuski. Rola językowa decyduje,
  które kanały widzi członek.
- Role: rangi R1-R5 oraz role poziomu wydatków, na przykład Low Spender.
- Zmiany zatwierdza właściciel i R5.
- Na serwer wchodzą też goście, rekruci i sojusznicy.
- Weryfikacja członków opiera się na ID gubernatora.

## MCP, zapis

- Każda zmiana ma najpierw podgląd, a wykonuje się dopiero z `apply=true`.
- Nie ma narzędzi do usuwania. Uprawnień z `RISKY_PERMISSIONS` nie da się nadać przez MCP.
- Role systemowe, role botów i role na równi z `BZW Admin` lub wyżej są chronione.
- Wiadomości nie powiadamiają nikogo. Edytować można tylko wiadomości `BZW Admin`.
- Gdy kanał jest zamykany przed `@everyone`, `BZW Admin` zachowuje do niego dostęp.

## Struktura serwera

- Zaakceptowany plan: `docs/SERVER_PLAN.md`. Nazwy angielskie, jeden zestaw kanałów z treścią
  PL i EN. Zastępuje to wcześniejsze założenie o osobnych kanałach dla języków.
- Rola DEV należy tylko do właściciela. DEV, R5 i R4 nadaje on ręcznie, boty stoją niżej.
- `Verified` (dawniej `Członek`) daje społeczność i poradniki, a rangi R1-R5 kanały sojuszu.

- R4 i R5 widzą wszystkie kanały oprócz DEVELOPMENT, który jest tylko dla DEV i botów
  (ostateczna decyzja właściciela z 27 grudnia 2026).
- Zwykli członkowie nie mogą na razie tworzyć zaproszeń (`EVERYONE_WITHOUT` w układzie).

- Siedem kanałów informacyjnych ma wersje PL i EN (decyzja właściciela z 27 grudnia 2026).
  Discord sumuje role i nie umie wymagać rangi oraz języka naraz, dlatego bot zarządza rolami
  technicznymi `Alliance PL` i `Alliance EN` (`bot/access.py`). Co godzinę poprawia je po
  ręcznych zmianach ról.

## Weryfikacja

- Rola `Członek` jest ogólna, bez rangi. Rangi dostaną później dostęp do dalszych kanałów.
- Bot nadaje tylko rolę wybraną w `/weryfikacja-panel` i odmawia ról z ryzykownymi
  uprawnieniami. Zgłoszenia zatwierdza człowiek, bot nie sprawdza ID w grze.
- Po zatwierdzeniu osoba ma rolę `Nowy / Newcomer`, a dostęp dostaje po wyborze języka
  i jednostek (decyzja właściciela z 28 grudnia 2026). Wprowadzenie Discorda odpadło, bo
  wymaga kanałów otwartych do pisania dla wszystkich.
- Jedno ID gubernatora może należeć do jednej osoby.

## Styl

- Motyw Rise of Kingdoms. Embedy w `services/theme.py`: złoty (główny), granatowy
  (informacje), karmazynowy (wojna), stopka „Faryzeusze [BZW] • Królestwo 4254”.
- Kategorie na serwerze: 🏛️ Ratusz (tylko do czytania), 🍺 Tawerna, Kanały głosowe
  i 👑 Zamek (administracja). Niezweryfikowani widzą welcome, rules, verification i general.

## Otwarte kwestie

- Które kanały mają mieć osobne wersje językowe (przed etapem 7).
- Jak potwierdzać, że podane ID należy do danej osoby (przed etapem 9).

## Architektura

- `core`: konfiguracja i elementy wspólne.
- `bot`: połączenie z Discordem i Cogs. Jedyny intent to `guilds`, komendy są
  rejestrowane tylko na jednym serwerze.
- `services`: logika wspólna dla bota i MCP (etapy 4 i 5).
- `mcp_server`: lokalne narzędzia MCP (etap 4). Bot nigdy ich nie importuje.
- `database`: SQLite, migracje i repozytoria. Na razie tylko weryfikacja.

## Ograniczenia hostingu

Stan na 31 grudnia 2026. Instrukcja wdrożenia: `docs/HOSTING.md`.

- 256 MB pamięci, 25% rdzenia, 512 MB dysku.
- Ręczne odnawianie co najmniej raz na 4 dni. Automatyzacja jest zabroniona, więc bot tylko
  przypomina (`cogs/maintenance.py`). Tam jest też codzienna kopia bazy na `bot-logs`.
- Aktualizacja z GitHuba tylko w trybie Merge, bo „Replace all files” usuwa bazę.
