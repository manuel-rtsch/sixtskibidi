"""Einstellungen aus Umgebungsvariablen (keine Keys in Dateien)."""
from __future__ import annotations

import os
from pathlib import Path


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


def llm_json_mode() -> bool:
    """`response_format: json_object` mitschicken. Nicht jedes Modell versteht es, deshalb aus per Standard."""
    return os.environ.get("LLM_JSON_MODE") == "1"


DEFAULT_MCP_URL = "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp"


def mcp_url() -> str:
    return os.environ.get("SIXT_MCP_URL", DEFAULT_MCP_URL)


def web_dist() -> Path | None:
    """Verzeichnis des gebauten Frontends (apps/web/dist), oder None wenn nicht vorhanden.
    Mit WEB_DIST lässt sich ein anderer Pfad angeben; WEB_DIST=off schaltet das
    Ausliefern des Frontends ab (dann nur API)."""
    raw = os.environ.get("WEB_DIST")
    if raw is not None and raw.strip().lower() in {"", "off", "0", "none"}:
        return None
    default = Path(__file__).resolve().parents[2] / "apps" / "web" / "dist"
    path = Path(raw).expanduser().resolve() if raw else default
    return path if (path / "index.html").is_file() else None


def cors_origins() -> list[str]:
    """Erlaubte Frontend-Origins; Standard ist der Vite-Dev-Server."""
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
