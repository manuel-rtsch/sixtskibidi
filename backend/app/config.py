"""Einstellungen aus Umgebungsvariablen (keine Keys in Dateien)."""
from __future__ import annotations

import os


def use_mock_mcp() -> bool:
    """Standard: Mock-Daten. Echten MCP nur mit USE_MOCK_MCP=0 verwenden."""
    return os.environ.get("USE_MOCK_MCP", "1") != "0"


DEFAULT_MCP_URL = "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp"


def mcp_url() -> str:
    return os.environ.get("SIXT_MCP_URL", DEFAULT_MCP_URL)


def cors_origins() -> list[str]:
    """Erlaubte Frontend-Origins; Standard ist der Vite-Dev-Server."""
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
