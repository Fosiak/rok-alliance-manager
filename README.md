# RoK Alliance Manager

Bot Discord dla sojuszu Faryzeusze [BZW] w grze Rise of Kingdoms.
Stan: etap 1 z 11. Projekt ma środowisko i konfigurację, bot powstanie w etapie 3.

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

Do etapu 2 ostatnie polecenie zgłasza brak tokena i ID serwera. To prawidłowy wynik.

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
