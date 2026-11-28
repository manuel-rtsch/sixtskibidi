"""Einstellungen aus Umgebungsvariablen (keine Keys in Dateien)."""
from __future__ import annotations

import os


def use_mock_mcp() -> bool:
    """Standard: Mock-Daten. Echten MCP nur mit USE_MOCK_MCP=0 verwenden."""
    return os.environ.get("USE_MOCK_MCP", "1") != "0"


def allow_spin_seed() -> bool:
    """Darf der Client den Seed eines Spins vorgeben? Nur zum Testen/Demonstrieren:
    sonst könnte sich jeder das Ergebnis (z. B. Epic) aussuchen."""
    return os.environ.get("ALLOW_SPIN_SEED") == "1"


def allow_real_booking() -> bool:
    """Darf das Backend bei Sixt wirklich bestätigen (ConfirmBooking)? Standard: nein.
    Nur mit ALLOW_REAL_BOOKING=1 und USE_MOCK_MCP=0 wird eine echte Reservierung erzeugt."""
    return os.environ.get("ALLOW_REAL_BOOKING") == "1"


DEFAULT_MCP_URL = "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp"


def mcp_url() -> str:
    return os.environ.get("SIXT_MCP_URL", DEFAULT_MCP_URL)


def cors_origins() -> list[str]:
    """Erlaubte Frontend-Origins; Standard ist der Vite-Dev-Server."""
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
