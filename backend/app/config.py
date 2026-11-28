"""Einstellungen aus Umgebungsvariablen (keine Keys in Dateien)."""
from __future__ import annotations

import os


def use_mock_mcp() -> bool:
    """Standard: Mock-Daten. Echten MCP nur mit USE_MOCK_MCP=0 verwenden."""
    return os.environ.get("USE_MOCK_MCP", "1") != "0"


def cors_origins() -> list[str]:
    """Erlaubte Frontend-Origins; Standard ist der Vite-Dev-Server."""
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
