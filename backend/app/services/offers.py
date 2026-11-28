"""Angebotsquelle: Interface, Normalisierung und Mock.

Der echte MCP-Service (McpOfferService) kommt später und implementiert
dieselbe Methode `get_offers`. Alles darüber (API, Schema, Frontend) bleibt gleich.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ..schemas import Car

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "get_offers_muc.json"


class OfferService(Protocol):
    def get_offers(self, pickup: str, return_location: str,
                   pickup_date: date, return_date: date) -> list[Car]: ...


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

    def get_offers(self, pickup: str, return_location: str,
                   pickup_date: date, return_date: date) -> list[Car]:
        data = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        return [normalize_offer(raw) for raw in data["offers"]]
