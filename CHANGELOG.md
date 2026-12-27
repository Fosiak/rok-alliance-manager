# Historia zmian

## 0.2.0 (w toku)

- Bot z komendami `/ping` i `/status`, modułami Cogs i logami.
- Wspólna obsługa błędów i ograniczenie do jednego serwera.
- Pomiar pamięci procesu w logach i w `/status`.
- Aplikacje Discord: `BZW Bot` i `BZW Admin`.
- MCP, odczyt: struktura, role, audyt uprawnień i kopia do pliku.
- MCP, zapis kategorii i kanałów z podglądem przed zmianą.
- MCP, zapis ról, uprawnień kanałów, wiadomości i embedów. Bez usuwania i bez nadawania
  ryzykownych uprawnień.
- Wspólny styl embedów Rise of Kingdoms w `services/theme.py`.
- Weryfikacja: panel, formularz, decyzja administracji i rola `Członek`. Zgłoszenia w SQLite.
- Polecenie `python -m rok_manager.server_setup`: układ serwera z podglądem i kopią.
- Dwujęzyczne embedy z banerami na kanałach oraz spersonalizowane powitania od bota.
- Pięć pierwszych poradników PL/EN ze źródłami i tagami (`guides.py`).
- Panel wyboru ról, komenda `/ranga` i ranga przy zatwierdzaniu zgłoszeń przez R4 i R5.
- Ochrona DEV i administratorów w bocie oraz narzędziach MCP.
- Naprawione polecenie `python -m rok_manager`, które uruchamiało serwer MCP.

## 0.1.0

- Szkielet projektu i środowisko Python 3.12.
- Konfiguracja ze zmiennych środowiskowych z walidacją i ukrytym tokenem.
- Polecenie `python -m rok_manager` sprawdzające środowisko.
- Dokumentacja i plan etapów.
