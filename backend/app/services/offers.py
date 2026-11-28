"""Angebotsquelle: Suchparameter, Interface, Normalisierung, Mock und MCP-Variante."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ..cache import TTLCache
from ..mcp.client import McpClient, McpError, McpToolError
from ..schemas import Car

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
FIXTURE_PATH = FIXTURES / "get_offers_muc.json"
POOL_FIXTURE_PATH = FIXTURES / "get_offers_pool_muc.json"

CAR = 1  # vehicle_type laut MCP: 1 = CAR
PICKUP, RETURN = 1, 2  # location_purpose laut MCP
PAGE_SIZE = 8  # so viele Angebote liefert GetOffers pro Seite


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


@dataclass(frozen=True)
class OfferFilters:
    """Filter für den Katalog (Cars-Seite). Leer bedeutet: kein Filter."""

    transmission: str | None = None  # "automatic" | "manual"
    electric_only: bool = False
    min_passengers: int | None = None
    min_bags: int | None = None


NO_FILTERS = OfferFilters()


@dataclass(frozen=True)
class OfferPage:
    """Eine Seite GetOffers (8 Angebote) samt den Angaben zum Weiterblättern."""

    cars: list[Car]
    offer_matrix_id: str | None  # nur der Pool braucht sie zwingend
    page: int
    total_pages: int
    total_offers: int


@dataclass(frozen=True)
class OfferPool:
    """Auswahl an Angeboten für die Slot-Machine, quer durch alle Preisklassen."""

    cars: list[Car]
    offer_matrix_id: str  # wird später für CreateBooking gebraucht


class OfferService(Protocol):
    def get_offers(self, search: SearchParams) -> list[Car]: ...

    def get_page(self, search: SearchParams, filters: OfferFilters = NO_FILTERS, page: int = 1,
                 offer_matrix_id: str | None = None) -> OfferPage: ...

    def get_pool(self, search: SearchParams) -> OfferPool: ...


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


def pool_pages(total_pages: int) -> list[int]:
    """Welche Seiten für den Pool geholt werden: Anfang, Viertel, Mitte, Dreiviertel und Ende.

    Die Seiten sind aufsteigend nach Preis sortiert (am echten Server geprüft): Seite 1 ist die
    günstigste, die letzte die teuerste. So bildet der Pool den ganzen Preisbereich ab, ohne alle
    Seiten zu laden (bei 12 Seiten: 1, 3, 6, 9, 12). Bei wenigen Seiten sind es einfach alle.
    """
    if total_pages < 1:
        return []
    return sorted({
        1,
        (total_pages + 3) // 4,        # ein Viertel (aufgerundet)
        (total_pages + 1) // 2,        # Mitte
        (3 * total_pages + 3) // 4,    # drei Viertel (aufgerundet)
        total_pages,
    })


def _filter_arguments(filters: OfferFilters) -> dict[str, Any]:
    """Filter als GetOffers-Parameter. None wird vom Client weggelassen."""
    return {
        "transmission_type": filters.transmission,
        "show_electric_only": True if filters.electric_only else None,
        "min_passengers_count": filters.min_passengers,
        "min_bags_count": filters.min_bags,
    }


def _matches(car: Car, filters: OfferFilters) -> bool:
    """Dieselben Filter wie beim Server, für den Mock."""
    return ((filters.transmission is None or car.transmission == filters.transmission)
            and (not filters.electric_only or car.is_electric)
            and (filters.min_passengers is None or car.passengers >= filters.min_passengers)
            and (filters.min_bags is None or car.bags >= filters.min_bags))


class MockOfferService:
    """Liefert gespeicherte echte Antworten (München Flughafen)."""

    def __init__(self, fixture_path: Path = FIXTURE_PATH, pool_fixture_path: Path = POOL_FIXTURE_PATH):
        self._fixture_path = fixture_path
        self._pool_fixture_path = pool_fixture_path

    def get_offers(self, search: SearchParams) -> list[Car]:
        data = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        return [normalize_offer(raw) for raw in data["offers"]]

    def get_page(self, search: SearchParams, filters: OfferFilters = NO_FILTERS, page: int = 1,
                 offer_matrix_id: str | None = None) -> OfferPage:
        """Blättert und filtert die 36 gespeicherten Autos so, wie es der Server täte."""
        data = json.loads(self._pool_fixture_path.read_text(encoding="utf-8"))
        cars = [normalize_offer(raw) for raw in data["offers"]]
        cars = sorted((c for c in cars if _matches(c, filters)), key=lambda c: (c.price_total, c.offer_id))
        start = (page - 1) * PAGE_SIZE
        return OfferPage(cars=cars[start:start + PAGE_SIZE], offer_matrix_id=data["offer_matrix_id"],
                         page=page, total_pages=math.ceil(len(cars) / PAGE_SIZE), total_offers=len(cars))

    def get_pool(self, search: SearchParams) -> OfferPool:
        data = json.loads(self._pool_fixture_path.read_text(encoding="utf-8"))
        return OfferPool(cars=[normalize_offer(raw) for raw in data["offers"]],
                         offer_matrix_id=data["offer_matrix_id"])


class McpOfferService:
    """Löst die Standorte per SelectLocation auf und holt Angebote per GetOffers.

    Die location_selection_ids und der Pool werden kurz gecacht. Einzelne Angebotsseiten für
    /api/offers werden nicht gecacht, weil Angebote beim Server schnell verfallen.
    """

    def __init__(self, client: McpClient, language: str = "de",
                 selection_cache: TTLCache | None = None, pool_cache: TTLCache | None = None):
        self._client = client
        self._language = language
        self._selections = selection_cache
        self._pools = pool_cache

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

    def _base_arguments(self, search: SearchParams) -> dict[str, Any]:
        """Parameter von GetOffers, die für jede Seite derselben Suche gleich bleiben müssen."""
        return_id = search.return_location_id or search.pickup_location_id
        pickup_sel = self._selection_id(search.pickup_location_id, PICKUP)
        # Gleicher Ort: laut Tool-Beschreibung dieselbe Selection-ID für beides verwenden.
        if return_id == search.pickup_location_id:
            return_sel = pickup_sel
        else:
            return_sel = self._selection_id(return_id, RETURN)
        return {
            "pickup_location_selection_id": pickup_sel,
            "return_location_selection_id": return_sel,
            "pickup_date": search.pickup_date.isoformat(),
            "return_date": search.return_date.isoformat(),
            "pickup_time": search.pickup_time,
            "return_time": search.return_time,
            "driver_age": search.driver_age,
            "vehicle_type": CAR,
            "language": self._language,
        }

    def _fetch_page(self, base: dict[str, Any], page: int | None = None,
                    offer_matrix_id: str | None = None) -> OfferPage:
        arguments = dict(base)
        if page is not None:
            # Weitere Seiten brauchen die offer_matrix_id der ersten Antwort (None wird weggelassen).
            arguments.update(page=page, offer_matrix_id=offer_matrix_id)
        result = self._client.call_tool("GetOffers", arguments)
        try:
            cars = [normalize_offer(raw) for raw in result.get("offers", [])]
        except KeyError as exc:
            raise McpError(f"Unexpected offer shape, missing field {exc}") from exc
        return OfferPage(cars=cars, offer_matrix_id=result.get("offer_matrix_id"),
                         page=result.get("page", page or 1),
                         total_pages=result.get("total_pages", 1),
                         total_offers=result.get("total_offers", len(cars)))

    def get_offers(self, search: SearchParams) -> list[Car]:
        return self._fetch_page(self._base_arguments(search)).cars

    def get_page(self, search: SearchParams, filters: OfferFilters = NO_FILTERS, page: int = 1,
                 offer_matrix_id: str | None = None) -> OfferPage:
        """Eine Seite des Katalogs. Für page > 1 muss die offer_matrix_id der ersten Seite und
        dieselbe Suche samt Filtern mitgeschickt werden (so verlangt es GetOffers)."""
        base = {**self._base_arguments(search), **_filter_arguments(filters)}
        if page > 1:
            return self._fetch_page(base, page, offer_matrix_id)
        return self._fetch_page(base)

    def get_pool(self, search: SearchParams) -> OfferPool:
        if self._pools is not None:
            cached = self._pools.get(search)
            if cached is not None:
                return cached
        base = self._base_arguments(search)
        first = self._fetch_page(base)
        if not first.offer_matrix_id:
            # Ohne sie lässt sich später kein Angebot buchen (CreateBooking braucht sie).
            raise McpError("GetOffers returned no offer_matrix_id")
        cars = list(first.cars)
        for page in pool_pages(first.total_pages):
            if page != 1:
                cars.extend(self._fetch_page(base, page, first.offer_matrix_id).cars)
        pool = OfferPool(cars=cars, offer_matrix_id=first.offer_matrix_id)
        if self._pools is not None:
            self._pools.set(search, pool)
        return pool
