"""Standortsuche: Interface, Normalisierung, Mock und MCP-Variante."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from ..cache import TTLCache
from ..mcp.client import McpClient
from ..schemas import Location

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "suggest_locations.json"

CAR = 1  # vehicle_type laut MCP: 1 = CAR, 2 = TRUCK


class LocationService(Protocol):
    def suggest(self, query: str, purpose: int | None = None) -> list[Location]: ...


def normalize_location(raw: dict[str, Any]) -> Location:
    """Ein Eintrag aus `suggestions[]` -> Location."""
    loc = raw["location"]
    return Location(
        location_id=loc["location_id"],
        title=loc["title"],
        type=loc.get("type", "unknown"),
        is_branch=bool(loc.get("is_sixt_branch", False)),
    )


# Der echte Server versteht englische Namen, ein einfacher Titelvergleich im Mock nicht.
MOCK_ALIASES = {"munich": "münchen", "frankfurt": "frankfurt", "stuttgart": "stuttgart"}


class MockLocationService:
    """Filtert die gespeicherten Vorschläge nach dem Suchtext.

    Gibt es keinen Treffer, kommen alle zurück, damit das Frontend nie eine leere Liste sieht.
    """

    def __init__(self, fixture_path: Path = FIXTURE_PATH):
        self._fixture_path = fixture_path

    def suggest(self, query: str, purpose: int | None = None) -> list[Location]:
        data = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        locations = [normalize_location(s) for s in data["suggestions"]]
        needle = query.strip().casefold()
        terms = {needle, MOCK_ALIASES.get(needle, needle)}  # beide Schreibweisen gelten
        matches = [loc for loc in locations
                   if any(term in loc.title.casefold() for term in terms)]
        return matches or locations


    def suggest_strict(self, query: str) -> list[Location]:
        """Wie suggest, aber ohne den Rückfall auf alle Standorte: nichts gefunden heißt leere Liste."""
        data = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        needle = query.strip().casefold()
        terms = {needle, MOCK_ALIASES.get(needle, needle)}
        return [loc for loc in (normalize_location(s) for s in data["suggestions"])
                if any(term in loc.title.casefold() for term in terms)]


class McpLocationService:
    def __init__(self, client: McpClient, language: str = "de",
                 cache: TTLCache | None = None):
        self._client = client
        self._language = language
        self._cache = cache

    def suggest(self, query: str, purpose: int | None = None) -> list[Location]:
        key = (query.strip().casefold(), purpose)
        if self._cache is not None:
            cached = self._cache.get(key)
            if cached is not None:
                return cached
        result = self._client.call_tool("SuggestLocations", {
            "query": query,
            "location_purpose": purpose,  # None wird vom Client weggelassen
            "vehicle_type": CAR,
            "language": self._language,
        })
        locations = [normalize_location(s) for s in result.get("suggestions", [])]
        if self._cache is not None:
            self._cache.set(key, locations)
        return locations
