# RoK Alliance Manager

Bot Discord dla sojuszu Faryzeusze [BZW] w grze Rise of Kingdoms.
Stan: etap 3 z 11. Podstawowy bot czeka na sprawdzenie na serwerze.

## Wymagania

- Windows, Python 3.12 i Git

## Pierwsze uruchomienie (PowerShell)

```powershell
cd C:\Users\matic\projects\rok-alliance-manager
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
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
