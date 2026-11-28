"""API-Vertrag mit dem Frontend (Pydantic-Modelle)."""
from __future__ import annotations

from pydantic import BaseModel


class Car(BaseModel):
    """Ein Mietangebot, bereinigt aus der rohen MCP-Antwort."""

    offer_id: str
    title: str
    group_type: str
    transmission: str  # "manual" | "automatic"
    passengers: int
    bags: int
    price_total: float
    currency: str
    is_electric: bool
    is_hybrid: bool
    image_url: str | None = None  # Sixt-Originalbild (Seitenansicht)


class OffersResponse(BaseModel):
    offers: list[Car]


class Location(BaseModel):
    """Ein Standortvorschlag aus SuggestLocations."""

    location_id: str  # z. B. "BRANCH:11"; wird später für SelectLocation gebraucht
    title: str
    type: str  # z. B. "airport"
    is_branch: bool


class LocationsResponse(BaseModel):
    locations: list[Location]
