"""Angebotsquelle: Suchparameter, Interface, Normalisierung, Mock und MCP-Variante."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ..cache import TTLCache
from ..mcp.client import McpClient, McpError, McpToolError
from ..schemas import Car

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "get_offers_muc.json"

CAR = 1  # vehicle_type laut MCP: 1 = CAR
PICKUP, RETURN = 1, 2  # location_purpose laut MCP


class InvalidLocation(Exception):
    """Die übergebene location_id ist ungültig. Das ist ein Eingabefehler, kein Serverfehler."""


class LocationNotSelectable(InvalidLocation):
    """Der Standort ist keine Filiale (z. B. eine Stadt): der Nutzer muss eine Filiale wählen."""


@dataclass(frozen=True)
class SearchParams:
    pickup_location_id: str
    return_location_id: str | None  # None = Rückgabe am Abholort
    pickup_date: date
    return_date: date
    pickup_time: str | None = None  # "HH:MM"
    return_time: str | None = None
    driver_age: int | None = None


class OfferService(Protocol):
    def get_offers(self, search: SearchParams) -> list[Car]: ...


def _image_url(raw: dict[str, Any]) -> str | None:
    """Erstes Seitenansichts-Bild in mittlerer Größe, sonst None."""
    for group in raw.get("vehicle_images_v2") or []:
        images = group.get("images") or []
        if group.get("key") == "sideview" and images:
            return images[0].get("medium_url") or images[0].get("large_url")
    return None


def normalize_offer(raw: dict[str, Any]) -> Car:
    """Rohes MCP-Angebot -> Car. Fehlende Pflichtfelder lösen KeyError aus (kein stilles 0)."""
    amount = raw["price_total"]["display_amount"]
    return Car(
        offer_id=raw["offer_id"],
        title=raw["title"],
        group_type=raw["group_type"],
        transmission=raw.get("transmission_type", "unknown"),
        passengers=raw.get("passengers_count", 0),
        bags=raw.get("bags_count", 0),
        price_total=float(amount["value"]),
        currency=amount["currency_code"],
        is_electric=bool(raw.get("is_electric", False)),
        is_hybrid=bool(raw.get("is_hybrid", False)),
        image_url=_image_url(raw),
    )


class MockOfferService:
    """Liefert immer die gespeicherte echte Antwort (München Flughafen)."""

    def __init__(self, fixture_path: Path = FIXTURE_PATH):
        self._fixture_path = fixture_path

    def get_offers(self, search: SearchParams) -> list[Car]:
        data = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        return [normalize_offer(raw) for raw in data["offers"]]


class McpOfferService:
    """Löst die Standorte per SelectLocation auf und holt Angebote per GetOffers.

    Die location_selection_ids werden gecacht, die Angebote nicht (sie verfallen schnell).
    """

    def __init__(self, client: McpClient, language: str = "de",
                 selection_cache: TTLCache | None = None):
        self._client = client
        self._language = language
        self._selections = selection_cache

    def _selection_id(self, location_id: str, purpose: int) -> str:
        key = (location_id, purpose)
        if self._selections is not None:
            cached = self._selections.get(key)
            if cached is not None:
                return cached
        try:
            result = self._client.call_tool("SelectLocation", {
                "location_id": location_id,
                "location_purpose": purpose,
                "vehicle_type": CAR,
                "language": self._language,
            })
        except McpToolError as exc:
            # Echte Antwort des Servers bei erfundener ID: "...ERROR_INVALID_LOCATION"
            if "INVALID_LOCATION" in exc.text:
                raise InvalidLocation(f"Unknown location {location_id!r}") from exc
            raise
        selection_id = result.get("location_selection_id")
        if not selection_id:
            # Bei Städten/Adressen liefert der Server nur nahe Filialen zur Auswahl.
            raise LocationNotSelectable(
                f"{location_id!r} is not a branch; please choose a Sixt branch")
        if self._selections is not None:
            self._selections.set(key, selection_id)
        return selection_id

    def get_offers(self, search: SearchParams) -> list[Car]:
        return_id = search.return_location_id or search.pickup_location_id
        pickup_sel = self._selection_id(search.pickup_location_id, PICKUP)
        # Gleicher Ort: laut Tool-Beschreibung dieselbe Selection-ID für beides verwenden.
        if return_id == search.pickup_location_id:
            return_sel = pickup_sel
        else:
            return_sel = self._selection_id(return_id, RETURN)

        result = self._client.call_tool("GetOffers", {
            "pickup_location_selection_id": pickup_sel,
            "return_location_selection_id": return_sel,
            "pickup_date": search.pickup_date.isoformat(),
            "return_date": search.return_date.isoformat(),
            "pickup_time": search.pickup_time,
            "return_time": search.return_time,
            "driver_age": search.driver_age,
            "vehicle_type": CAR,
            "language": self._language,
        })
        try:
            return [normalize_offer(raw) for raw in result.get("offers", [])]
        except KeyError as exc:
            raise McpError(f"Unexpected offer shape, missing field {exc}") from exc
