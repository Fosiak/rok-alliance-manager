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

Uruchomienie bez włączonego komputera: [docs/HOSTING.md](docs/HOSTING.md).

## Struktura serwera

```powershell
.\.venv\Scripts\python.exe -m rok_manager.server_setup
.\.venv\Scripts\python.exe -m rok_manager.server_setup --apply
```

Pierwsze polecenie tylko pokazuje różnice między serwerem a `server_setup/layout.py`. Drugie
robi kopię i wprowadza zmiany. Można je powtarzać: nie tworzy duplikatów, niczego nie usuwa
i nie cofa ręcznych zmian nazw. Przywraca natomiast uprawnienia ról opisanych w układzie.
Zapamiętane ID są w `data/server_layout.json`.

## Komendy dowództwa (R4, R5, DEV)

| Komenda | Co robi |
|---|---|
| `/dodaj poradnik` | wpis na forum z tagami i źródłem; nowy rodzaj lub tag powstanie po wpisaniu nazwy |
| `/dodaj ogloszenie`, `rozkaz`, `kalendarz`, `kod` | embed z banerem na właściwym kanale |
| `/poradniki usun` | usuwa poradnik w obu wersjach językowych, po potwierdzeniu |
| `/poradniki rodzaj`, `usun-rodzaj` | własny rodzaj poradnika z szablonem PL i EN |
| `/poradniki tag`, `zmien-tag`, `usun-tag`, `lista` | tagi na forach PL i EN (najwyżej 20 na forum) |
| `/dodaj uzupelnienie` | nowa część pod istniejącym poradnikiem, w obu wersjach językowych |
| `/napisz` | wiadomość jako bot: zwykły tekst albo z tytułem i banerem (`ozdobna`) |
| `/napisz-do` | prywatna wiadomość od bota z banerem, tłumaczona na język odbiorcy; kto pisał, widać na `bot-logs` |
| `/dodaj wydarzenie` | zapisy z przyciskami i przypomnienie 30 minut przed startem (czas UTC) |
| `/serwer kategoria`, `/serwer kanal` | nowa kategoria lub kanał z szablonu dostępu |
| `/serwer edytuj` | nazwa, opis i tryb wolny kanału |

### Wejście nowej osoby

1. Formularz na `verification`: ID gubernatora, nick, język.
2. R4 lub R5 zatwierdza zgłoszenie i wybiera rangę. Osoba dostaje rolę `Nowy / Newcomer`.
3. Na `select-roles` klika **Dokończ wejście** i wybiera język, jednostki oraz powiadomienia.
4. Bot nadaje `Verified`, rangę i wybrane role. Gość dostaje dostęp od razu po zatwierdzeniu.

Gdy ktoś utknie w kroku 3, `/ranga` wpuszcza go bez wyboru ról. Kanał `general` jest otwarty
także dla niezweryfikowanych.

### Moderacja

| Komenda | Kto | Co robi |
|---|---|---|
| `/mod ostrzez`, `cofnij-ostrzezenie`, `historia` | R4, R5 | ostrzeżenia z powodem i numerem sprawy |
| `/mod wycisz`, `odcisz` | R4, R5 | wyciszenie od 10 minut do 28 dni |
| `/mod wyrzuc`, `zbanuj`, `odbanuj` | R5 | usunięcie z serwera, po potwierdzeniu |
| `/mod wyczysc` | R4, R5 | usuwa wiadomości osób, a z `zakres: wszystko` także przypięte i wpisy botów; po potwierdzeniu; kanały z logami czyści tylko DEV |
| `/mod zablokuj`, `odblokuj` | R4, R5 | na kanale piszą tylko R4 i R5 |
| `/mod nick`, `info`, `znajdz` | R4, R5 | nick, dane gracza, szukanie po ID lub nicku |
| `/pomoc` | wszyscy | lista komend dla danej osoby |

Menu wiadomości (prawy przycisk → Aplikacje): **Popraw wpis** i **Usuń wpis** dla zarządu oraz
**Zgłoś / Report** dla każdego.

R4, R5, DEV, właściciel i boty są chronieni. Każda kara trafia do bazy i na `moderation-logs`.
BZW Bot potrzebuje do tego uprawnień: Wyślij członka na przerwę, Wyrzuć członków, Banuj członków,
Zarządzaj wiadomościami, Zarządzaj wątkami, Zarządzaj pseudonimami.

Po wyczyszczeniu kanału stałe wpisy przywraca `server_setup --content --apply`, a panele
`/role-panel` i `/weryfikacja-panel`.

### Wersje PL i EN

Ogłoszenia, rozkazy, wydarzenia, kalendarz, kody i oba fora mają osobne kanały `-pl` i `-en`.
Każda komenda `/dodaj` ma trzy opcje:

- `jezyk`: w jakim języku piszesz (domyślnie polski);
- `oba`: czy dodać wpis także na kanał w drugim języku (domyślnie tak);
- `tlumacz`: czy przetłumaczyć go automatycznie (domyślnie tak), czy wpiszesz go ręcznie.

Tłumaczy DeepL API Free, do 500 000 znaków miesięcznie. Klucz wpisz w `.env` jako
`DEEPL_API_KEY`. Tekst jest wtedy wysyłany do DeepL, więc tajne rozkazy tłumacz ręcznie.
Bez klucza wszystko działa, tylko drugą wersję wpisujesz sam.

Każda komenda pokazuje prywatny podgląd i działa dopiero po kliknięciu Zatwierdź. Bot niczego
nie usuwa. BZW Bot potrzebuje uprawnień Zarządzanie rolami i Zarządzanie kanałami.

## Role i rangi

1. Bot zapamiętuje role i kanały przy każdym starcie. `/synchronizuj-role` robi to od razu.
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
