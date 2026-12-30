# Bot na Bot-Hosting.net

Sprawdzone w dokumentacji hostingu 31 grudnia 2026. Darmowy plan: 256 MB pamięci, 25% procesora,
512 MB miejsca, jedno wdrożenie, bez karty.

Bot może działać tylko w jednym miejscu naraz. Przed startem na hostingu zatrzymaj go na
komputerze (Ctrl+C) i nie uruchamiaj ponownie bez zatrzymania tego na hostingu.

## Pierwsze wdrożenie

1. **New deployment** → **Application** → **Continue**.
2. **Source: GitHub**, połącz konto i wybierz tylko `rok-alliance-manager`, gałąź `main`. Włącz
   **Pull automatically at every restart**. Gdy panel zapyta o sposób aktualizacji, wybierz
   **Merge**, nigdy **Replace all files**, bo to usuwa bazę. **Runtime: Python**, **Version: 3.12**.
3. Nazwa `bzw-bot`, zasoby bez zmian, **Launch deployment**. Potem kliknij **Stop**.
4. **Startup**: **Entry file** to `main.py`, **Start command** zostaje **Default**.
5. **Files**: utwórz folder `data` i wgraj do niego `data\alliance.db` z komputera.
6. **Environment** → **Add variable**, każda osobno:

| Key | Secret |
|---|---|
| `DISCORD_BOT_TOKEN` | tak |
| `DEEPL_API_KEY` | tak |
| `DISCORD_GUILD_ID` | nie |
| `DEV_USER_ID` | nie |
| `DEV_ROLE_ID` | nie |
| `RENEWAL_REMINDER_DAYS` = `3` | nie |

   Wartości są w lokalnym `.env`. **Nie dodawaj `DISCORD_MCP_TOKEN`**, bo służy tylko lokalnie.
7. **Start**. W konsoli powinno pojawić się `Zalogowano jako BZW Bot`.

## Odnawianie

**Billing** → **Renew free plan** → **Bot check** → **Renew for 4 days**. Przycisk odblokowuje się
około dobę po poprzednim odnowieniu. Bot przypomina na `bot-logs` co 3 dni. Po terminie bot staje,
a po kolejnych 3 dniach hosting usuwa wdrożenie (kopię trzyma jeszcze 30 dni).

## Nowa wersja

`git push`, a potem **Restart** (nie Start). Baza i zmienne zostają.

## Kopie bazy

Bot codziennie wysyła plik `alliance-….db` na `bot-logs`. Aby go przywrócić: **Stop**, w **Files**
podmień `data/alliance.db` na plik z kopii (pod tą samą nazwą), **Start**.
