"""Einstellungen aus Umgebungsvariablen (keine Keys in Dateien)."""
from __future__ import annotations

import os
import secrets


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


def game_secret() -> str:
    """Schlüssel, mit dem der Server Spielgewinne signiert. Ohne GAME_SECRET würfelt jeder Serverstart einen neuen:
    Gewinne gelten dann nur bis zum nächsten Neustart (für die Demo genug, für einen Betrieb mit mehreren Servern nicht)."""
    global _SECRET
    configured = os.environ.get("GAME_SECRET")
    if configured:
        return configured
    if _SECRET is None:
        _SECRET = secrets.token_hex(32)
    return _SECRET


_SECRET: str | None = None


# --- LLM (OpenAI-kompatibles Gateway). Der Key kommt nur aus der Umgebung, nie aus einer Datei. ---

DEFAULT_LLM_BASE_URL = "https://llm.orange.sixt.com/v1"


def llm_provider() -> str:
    """`mock` (Standard: keine KI, Regel-Auswertung) oder `gateway` (echtes Modell über das Sixt-Gateway)."""
    return os.environ.get("LLM_PROVIDER", "mock").strip().lower()


def llm_api_key() -> str | None:
    for name in ("SIXT_LLM_API_KEY", "SIXT_IMAGE_API_KEY", "SIXT_IMAGE_KEY", "LLM_API_KEY"):
        if os.environ.get(name):
            return os.environ[name]
    return None


def llm_model() -> str | None:
    return os.environ.get("LLM_MODEL") or None


def llm_base_url() -> str:
    return os.environ.get("LLM_BASE_URL", DEFAULT_LLM_BASE_URL).rstrip("/")


def llm_timeout() -> float:
    """Wartezeit auf das Modell in Sekunden. Ein lokales Modell auf der CPU braucht länger als ein Gateway."""
    try:
        return max(1.0, float(os.environ.get("LLM_TIMEOUT", "30")))
    except ValueError:
        return 30.0


def llm_temperature() -> float | None:
    """Optional. Nicht gesetzt = nicht mitschicken (manche Modelle lehnen den Parameter ab). 0 = möglichst gleich."""
    try:
        return float(os.environ["LLM_TEMPERATURE"])
    except (KeyError, ValueError):
        return None


def llm_fallback_model() -> str | None:
    """Zweites Modell für den Fall, dass das erste ausfällt (zum Beispiel das lokale Ollama-Modell)."""
    return os.environ.get("LLM_FALLBACK_MODEL") or None


def llm_fallback_base_url() -> str:
    return os.environ.get("LLM_FALLBACK_BASE_URL", "http://localhost:11434/v1").rstrip("/")


def llm_json_mode() -> bool:
    """`response_format: json_object` mitschicken. Nicht jedes Modell versteht es, deshalb aus per Standard."""
    return os.environ.get("LLM_JSON_MODE") == "1"


DEFAULT_MCP_URL = "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp"


def mcp_url() -> str:
    return os.environ.get("SIXT_MCP_URL", DEFAULT_MCP_URL)


def cors_origins() -> list[str]:
    """Erlaubte Frontend-Origins; Standard ist der Vite-Dev-Server."""
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
