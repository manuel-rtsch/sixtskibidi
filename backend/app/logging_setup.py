"""Einheitliches Logging für das Backend.

Alle eigenen Logger heißen `sixtskibidi.<bereich>` (game, mcp, booking). Uvicorn richtet nur seine
eigenen Logger ein, ohne diese Funktion würden unsere INFO-Zeilen deshalb nie erscheinen.

Regel: In Logs steht nie etwas Persönliches (E-Mail, Telefon, Geburtsdatum) und nie ein Schlüssel.
"""
from __future__ import annotations

import logging
import os

ROOT_NAME = "sixtskibidi"


def setup_logging() -> None:
    """Richtet den Logger `sixtskibidi` ein (einmal, mehrfaches Aufrufen schadet nicht).

    Stufe über die Umgebungsvariable LOG_LEVEL (Standard INFO), zum Beispiel LOG_LEVEL=DEBUG.
    """
    logger = logging.getLogger(ROOT_NAME)
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logger.setLevel(level if level in logging.getLevelNamesMapping() else "INFO")
    if any(getattr(handler, "_sixtskibidi", False) for handler in logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S"))
    handler._sixtskibidi = True  # type: ignore[attr-defined]  # Markierung gegen doppeltes Einrichten
    logger.addHandler(handler)
