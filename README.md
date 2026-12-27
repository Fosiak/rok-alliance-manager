# RoK Alliance Manager

Bot Discord dla sojuszu Faryzeusze [BZW] w grze Rise of Kingdoms.
Stan: etap 5 z 11. Zapis przez MCP: kategorie i kanały działają, role, uprawnienia
i wiadomości czekają na sprawdzenie na serwerze.

## Wymagania

- Windows, Python 3.12 i Git

## Pierwsze uruchomienie (PowerShell)

```powershell
cd C:\Users\matic\projects\rok-alliance-manager
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,mcp]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m rok_manager
```

Ostatnie polecenie sprawdza konfigurację. Tokeny i ID serwera wpisz w `.env`.

## Uruchomienie bota

```powershell
.\.venv\Scripts\python.exe -m rok_manager.bot
```

Bot działa do naciśnięcia Ctrl+C. Komendy: `/ping` (dla wszystkich) i `/status`
(dla osób z uprawnieniem Zarządzanie serwerem). Pamięć procesu trafia do logów co 30 minut.

## Struktura serwera

```powershell
.\.venv\Scripts\python.exe -m rok_manager.server_setup
.\.venv\Scripts\python.exe -m rok_manager.server_setup --apply
```

Pierwsze polecenie tylko pokazuje różnice między serwerem a `server_setup/layout.py`. Drugie
robi kopię i wprowadza zmiany. Można je powtarzać: nie tworzy duplikatów, niczego nie usuwa
i nie cofa ręcznych zmian nazw. Przywraca natomiast uprawnienia ról opisanych w układzie.
Zapamiętane ID są w `data/server_layout.json`.

## Role i rangi

1. `/synchronizuj-role` (właściciel): bot zapamiętuje role z układu. Użyj po każdej zmianie ról.
2. `/role-panel` na kanale `select-roles`: panel jednostek, powiadomień i języków.
3. `/ranga` (R4 i R5): zmiana rang R1-R3. Rangi R4, R5 i DEV nadaje tylko właściciel, ręcznie.

`DEV_USER_ID` i `DEV_ROLE_ID` w `.env` wskazują chronione konto i rolę. Właściciel serwera
i wszyscy administratorzy są chronieni także bez tych wartości.

## Embedy na kanałach

```powershell
.\.venv\Scripts\python.exe -m rok_manager.server_setup --content
.\.venv\Scripts\python.exe -m rok_manager.server_setup --content --apply
```

Treści są w `server_setup/content.py`. Po zmianie tekstu polecenie edytuje istniejącą
wiadomość zamiast wysyłać nową. Banery w `assets/banners` to własne grafiki projektu, tworzy
je `assets/source/build_banners.py`.

## Weryfikacja członków

1. W ustawieniach serwera włącz roli `BZW Bot` uprawnienie Zarządzanie rolami i przeciągnij
   ją nad rolę `Członek`.
2. Uruchom bota i na kanale `weryfikacja` wpisz `/weryfikacja-panel`, wybierając rolę
   `Członek` i prywatny kanał `zgłoszenia`.
3. Nowa osoba klika przycisk oraz podaje ID gubernatora i nick. R4 i R5 zatwierdzają
   zgłoszenie, od razu z rangą R1-R3 albo tylko jako `Verified`, lub je odrzucają.

Po zatwierdzeniu bot wysyła spersonalizowaną wiadomość prywatną. Komenda `/powitania` ustawia
kanał, na którym dodatkowo wita nową osobę publicznie, z jej nickiem i awatarem.

Przyciski działają tylko, gdy bot jest uruchomiony, także po jego restarcie. Zgłoszenia są
w bazie `data/alliance.db`, której nie ma w Git, więc rób jej kopie.

## Serwer MCP (Claude Desktop)

```powershell
.\.venv\Scripts\python.exe -m rok_manager.mcp_server --check
```

Polecenie sprawdza połączenie `BZW Admin`. Claude Desktop uruchamia serwer sam, na podstawie
wpisu `bzw-discord` w `claude_desktop_config.json`. Po zmianie kodu zamknij aplikację przez
Zakończ i otwórz ją ponownie.

Narzędzia zapisujące domyślnie pokazują podgląd, a zmieniają serwer dopiero z `apply=true`.
Potrzebne uprawnienia roli `BZW Admin`: Wyświetlanie kanałów, Czytanie historii wiadomości,
Zarządzanie kanałami, Zarządzanie rolami, Wysyłanie wiadomości, Umieszczanie linków.

## Testy

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

## Sekrety

Prawdziwe wartości wpisuj tylko w `.env`. Plik jest ignorowany przez Git.

## Dokumentacja

- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md): ustalenia i architektura
- [ROADMAP.md](ROADMAP.md): plan etapów
- [CHANGELOG.md](CHANGELOG.md): historia zmian
