"""Konfiguracja logowania na standardowe wyjście."""

from __future__ import annotations

import logging
import sys

from typing import TextIO

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def use_utf8_output() -> None:
    """Konsola Windows może używać strony kodowej bez polskich znaków."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def setup_logging(level: str, stream: TextIO | None = None) -> None:
    """Ustawia logi. Biblioteka discord.py nie schodzi poniżej INFO, aby nie logować ładunków."""
    logging.basicConfig(level=level, format=LOG_FORMAT, stream=stream or sys.stdout,
                        force=True)
    logging.getLogger("discord").setLevel(
        max(logging.getLevelName(level), logging.INFO))
