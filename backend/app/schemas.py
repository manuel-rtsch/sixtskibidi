"""API-Vertrag mit dem Frontend (Pydantic-Modelle)."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"  # HH:MM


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
    page: int = 1
    total_pages: int = 1
    total_offers: int = 0
    # Zum Weiterblättern mit page=2, 3, ... mitschicken. None, wenn es keine Treffer gibt.
    offer_matrix_id: str | None = None


class Location(BaseModel):
    """Ein Standortvorschlag aus SuggestLocations."""

    location_id: str  # z. B. "BRANCH:11"; wird später für SelectLocation gebraucht
    title: str
    type: str  # z. B. "airport"
    is_branch: bool


class LocationsResponse(BaseModel):
    locations: list[Location]


class SpinRequest(BaseModel):
    """Suchangaben wie bei /api/offers, plus optionaler Seed."""

    pickup_location_id: str = Field(min_length=1, description="location_id aus /api/locations")
    return_location_id: str | None = Field(None, description="leer = Rückgabe am Abholort")
    pickup_date: date
    return_date: date
    pickup_time: str | None = Field(None, pattern=TIME_PATTERN, description="HH:MM")
    return_time: str | None = Field(None, pattern=TIME_PATTERN, description="HH:MM")
    driver_age: int | None = Field(None, ge=18, le=99)
    seed: int | None = Field(None, ge=0, le=2**32 - 1,
                             description="nur mit ALLOW_SPIN_SEED=1 erlaubt (Tests, Demo)")
    # Dieselben Filter wie bei /api/offers: gezogen wird nur aus Autos, die dazu passen.
    transmission: str | None = Field(None, pattern="^(automatic|manual)$")
    electric_only: bool = False
    min_passengers: int | None = Field(None, ge=1, le=12)
    min_bags: int | None = Field(None, ge=0, le=12)


class ReelResult(BaseModel):
    """Ergebnis einer Walze."""

    rarity: str  # "common" | "rare" | "epic"
    car: Car
    body: str  # "sedan" | "suv" | "hatchback" | "convertible" | "van"
    sprite: str  # Pfad auf dem Frontend-Server, z. B. /assets/cars/rarity/car-suv-epic.png


class BonusInfo(BaseModel):
    """Der simulierte Spielbonus eines Gewinns (siehe app/game/discount.py)."""

    percent: int
    amount: float
    currency: str
    proof: str  # vom Server signiert; beim Buchen mitschicken (game_proof)
    expires_in_minutes: int


class SlotResponse(BaseModel):
    """Eine Runde mit allen Walzen. Der Server entscheidet, ob man gewonnen hat."""

    reels: list[ReelResult]
    won: bool  # alle Walzen haben dieselbe Seltenheit
    prize: ReelResult | None  # bei Sieg eines der drei Autos, sonst null
    seed: int
    offer_matrix_id: str  # wird später für CreateBooking gebraucht
    odds: dict[str, int]  # Wahrscheinlichkeit pro Seltenheit und Walze in Prozent
    win_chance: float  # nominale Gewinnchance der Runde in Prozent (z. B. 24.4)
    win_share: dict[str, float]  # Anteil der Gewinne pro Seltenheit in Prozent
    bonus: BonusInfo | None = None  # nur bei einem Gewinn


class SpinResponse(BaseModel):
    rarity: str  # "common" | "rare" | "epic"
    car: Car
    body: str  # "sedan" | "suv" | "hatchback" | "convertible" | "van"
    sprite: str  # Pfad auf dem Frontend-Server, z. B. /assets/cars/rarity/car-suv-epic.png
    seed: int  # damit sich ein Spin nachvollziehen lässt
    offer_matrix_id: str  # wird später für CreateBooking gebraucht
    odds: dict[str, int]  # Wahrscheinlichkeit pro Seltenheit in Prozent, für die Anzeige
