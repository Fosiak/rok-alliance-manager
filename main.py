"""Plik startowy na hostingu. Lokalnie: python -m rok_manager.bot."""

import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from rok_manager.bot.__main__ import main  # noqa: E402

if __name__ == "__main__":
    # Hosting może zatrzymywać bota sygnałem SIGTERM. Traktujemy go jak Ctrl+C.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    sys.exit(main())
