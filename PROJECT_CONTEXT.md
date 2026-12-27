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

## Otwarte kwestie

- Które kanały mają mieć osobne wersje językowe (przed etapem 7).
- Jak potwierdzać, że podane ID należy do danej osoby (przed etapem 9).

## Architektura

- `core`: konfiguracja i elementy wspólne.
- `bot`: połączenie z Discordem i Cogs. Jedyny intent to `guilds`, komendy są
  rejestrowane tylko na jednym serwerze.
- `services`: logika wspólna dla bota i MCP (etap 4).
- `mcp_server`: lokalne narzędzia MCP (etap 4). Bot nigdy ich nie importuje.
- `database`: SQLite, migracje i repozytoria (etap 6).

## Ograniczenia hostingu

Stan na 27 grudnia 2026, do ponownego sprawdzenia przed wdrożeniem:

- 256 MB pamięci, 25% rdzenia, 512 MB dysku.
- Ręczne odnawianie co najmniej raz na 4 dni. Automatyzacja jest zabroniona.
- Aktualizacja z GitHuba tylko w trybie Merge, bo „Replace all files” usuwa bazę.
