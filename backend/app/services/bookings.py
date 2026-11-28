"""Buchungsablauf: Interface, Fehler und Mock.

Der Mock hält den Zustand im Speicher und bucht nie etwas Echtes. Pakete, Extras, IDs und
Bedingungen stammen aus echten Antworten des Sixt-MCP (tests/fixtures/booking/), nur die Preise
werden hier vereinfacht gerechnet (ohne Steuern und Gebühren). Die MCP-Variante liefert dieselben
Modelle (app/schemas_booking.py), das Frontend merkt den Unterschied nicht.
"""
from __future__ import annotations

import datetime as dt
import json
import secrets
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from ..schemas import Car
from ..schemas_booking import (DRIVER_FIELDS, AddOn, AddOnsResponse, BookingDraft, BookingSummary,
                               BookingVehicle, DriverDetails, DriverInfo, MileagePlansResponse,
                               PriceLine, PriceSection, PriceTag, ProtectionResponse, Reservation,
                               SearchContext, Stop, SummaryItem, Term, Totals)
from .booking_map import (normalize_addons, normalize_mileage_plans, normalize_packages,
                          normalize_summary)
from .offers import FIXTURE_PATH, POOL_FIXTURE_PATH, normalize_offer

TESTS_FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
BOOKING_FIXTURES = TESTS_FIXTURES / "booking"
LOCATIONS_FIXTURE = TESTS_FIXTURES / "suggest_locations.json"

NO_PROTECTION_ID = "999999"  # "No extra protection" ist bei Sixt ein eigenes Paket
DEFAULT_CURRENCY = "EUR"
DEFAULT_DAYS = 3
DRAFT_MINUTES = 60


# --- Fehler (werden in main.py zu HTTP-Antworten) -----------------------------------------------

class BookingError(Exception):
    """Basis aller Fehler des Buchungsablaufs."""


class BookingNotFound(BookingError):
    """Unbekannte booking_id (oder der Entwurf ist abgelaufen)."""


class InvalidChoice(BookingError):
    """Unbekanntes Paket, Extra oder Angebot, oder eine ungültige Kombination von Bedingungen."""


class AlreadyConfirmed(BookingError):
    """Die Buchung ist schon bestätigt und lässt sich nicht mehr ändern."""


class BookingDisabled(BookingError):
    """Das echte Bestätigen ist ausgeschaltet (ALLOW_REAL_BOOKING nicht gesetzt)."""


class BookingNotReady(BookingError):
    def __init__(self, missing: list[str]):
        super().__init__(f"Booking is not ready, missing: {', '.join(missing)}")
        self.missing = missing


class PriceChanged(BookingError):
    def __init__(self, total_price: float, currency: str):
        super().__init__(f"The price changed to {total_price:.2f} {currency}; show the summary again")
        self.total_price, self.currency = total_price, currency


def check_consents(terms: list[Term], consent_ids: list[str]) -> None:
    """Prüft die angenommenen Bedingungen wie der Server: bekannt, Pflicht erfüllt, SMS-Wahl eindeutig."""
    by_id = {term.consent_id: term for term in terms}
    unknown = sorted(set(consent_ids) - set(by_id))
    if unknown:
        raise InvalidChoice(f"Unknown consent ids: {', '.join(unknown)}")
    # Die zwei SMS/WhatsApp-Bedingungen sind eine Ja/Nein-Wahl: höchstens eine davon.
    choices = {cid for cid in consent_ids if by_id[cid].type in ("text_message_v2", "no_text_message")}
    if len(choices) > 1:
        raise InvalidChoice("Choose either text messages or no text messages, not both")
    required = {cid for cid, term in by_id.items() if term.required}
    if not required <= set(consent_ids):
        raise InvalidChoice(f"Required terms not accepted: {', '.join(sorted(required - set(consent_ids)))}")


class BookingService(Protocol):
    def create(self, offer_matrix_id: str, offer_id: str, currency: str | None,
               search: SearchContext | None) -> BookingDraft: ...
    def mileage_plans(self, booking_id: str) -> MileagePlansResponse: ...
    def choose_mileage(self, booking_id: str, plan_number: str) -> Totals: ...
    def protection_packages(self, booking_id: str) -> ProtectionResponse: ...
    def choose_protection(self, booking_id: str, package_id: str | None) -> Totals: ...
    def addons(self, booking_id: str) -> AddOnsResponse: ...
    def choose_addons(self, booking_id: str, items: dict[str, int]) -> Totals: ...
    def set_driver(self, booking_id: str, driver: DriverDetails) -> Totals: ...
    def summary(self, booking_id: str) -> BookingSummary: ...
    def confirm(self, booking_id: str, agreed_total_price: float, consent_ids: list[str]) -> Reservation: ...


# --- Katalog aus den echten Antworten -----------------------------------------------------------

def _real(name: str) -> dict[str, Any]:
    return json.loads((BOOKING_FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["result"]


@lru_cache(maxsize=1)
def _catalog() -> dict[str, Any]:
    """Kilometerpakete, Schutzpakete, Extras und Bedingungen, wie Sixt sie liefert."""
    create = _real("create_booking")
    return {
        "plans": normalize_mileage_plans(create["mileage_plans"]),
        "packages": normalize_packages(create["packages"]),
        "addons": normalize_addons(_real("get_addons")["addons"]),  # mit Beschreibung und max_quantity
        "terms": normalize_summary(_real("get_booking_summary")).terms,
    }


def _plan_by_number(number: str):
    return next((p for p in _catalog()["plans"] if p.plan_number == number), None)


def _package_by_id(package_id: str):
    return next((p for p in _catalog()["packages"] if p.id == package_id), None)


def _addon_by_code(code: str):
    return next((a for a in _catalog()["addons"] if a.charge_code == code), None)


def _price(tag: PriceTag | None, days: int, quantity: int = 1) -> float:
    """Preis einer Zeile für `days` Tage und `quantity` Stück (netto, ohne Steuern und Gebühren)."""
    if tag is None or tag.amount is None:
        return 0.0
    per_day = tag.unit in ("day", "day_and_driver")
    return tag.amount * quantity * (days if per_day else 1)


@dataclass
class _Draft:
    car: Car
    currency: str
    search: SearchContext | None
    days: int
    created_at: dt.datetime
    mileage: str  # Sixt wählt das erste Kilometerpaket vor
    protection: str | None = None
    addons: dict[str, int] = field(default_factory=dict)
    driver: DriverDetails | None = None
    reservation: Reservation | None = None
    cancelled: bool = False


def _find_car(offer_id: str) -> Car | None:
    for path in (POOL_FIXTURE_PATH, FIXTURE_PATH):
        for raw in json.loads(path.read_text(encoding="utf-8"))["offers"]:
            if raw["offer_id"] == offer_id:
                return normalize_offer(raw)
    return None


def _vehicle(car: Car) -> BookingVehicle:
    return BookingVehicle(title=car.title, subtitle=f"or similar | {car.group_type.replace('_', ' ').title()}",
                          image_url=car.image_url, group_type=car.group_type,
                          transmission=car.transmission, passengers=car.passengers)


def _location_title(location_id: str | None) -> str | None:
    if not location_id:
        return None
    for entry in json.loads(LOCATIONS_FIXTURE.read_text(encoding="utf-8"))["suggestions"]:
        if entry["location"]["location_id"] == location_id:
            return entry["location"]["title"]
    return location_id


def _stop(location_id: str | None, day, time: str | None) -> Stop:
    return Stop(location=_location_title(location_id), date=day, time=time)


class MockBookingService:
    """Bucht nichts Echtes. Der Zustand liegt im Speicher und geht beim Neustart verloren."""

    def __init__(self) -> None:
        self._drafts: dict[str, _Draft] = {}

    # --- Hilfen ---

    def find_by_reservation(self, reservation_number: str) -> _Draft | None:
        """Der bestätigte Entwurf zu einer Reservierungsnummer (für My Garage)."""
        return next((d for d in self._drafts.values()
                     if d.reservation and d.reservation.reservation_number == reservation_number), None)

    def _draft(self, booking_id: str, *, editable: bool = True) -> _Draft:
        draft = self._drafts.get(booking_id)
        if draft is None:
            raise BookingNotFound(f"Unknown booking {booking_id!r} (drafts expire after about 60 minutes)")
        if editable and draft.reservation is not None:
            raise AlreadyConfirmed("This booking is already confirmed")
        return draft

    @staticmethod
    def _lines(draft: _Draft) -> list[PriceLine]:
        """Die Preiszeilen der Buchung; ihre Summe ist der Gesamtpreis."""
        lines = [PriceLine(description=f"Rental charges ({draft.days} days)", amount=draft.car.price_total)]
        plan = _plan_by_number(draft.mileage)
        if plan and _price(plan.price, draft.days):
            lines.append(PriceLine(description=plan.title, amount=_price(plan.price, draft.days)))
        package = _package_by_id(draft.protection) if draft.protection else None
        if package and _price(package.price, draft.days):
            lines.append(PriceLine(description=package.name, amount=_price(package.price, draft.days)))
        for code, quantity in draft.addons.items():
            addon = _addon_by_code(code)
            lines.append(PriceLine(description=f"{quantity} x {addon.name}" if quantity > 1 else addon.name,
                                   amount=_price(addon.price, draft.days, quantity)))
        return [PriceLine(description=line.description, amount=round(line.amount, 2)) for line in lines]

    def _total(self, draft: _Draft) -> float:
        return round(sum(line.amount for line in self._lines(draft)), 2)

    @staticmethod
    def _missing_driver_fields(draft: _Draft) -> list[str]:
        if draft.driver is None:
            return list(DRIVER_FIELDS)
        return [name for name in DRIVER_FIELDS if not getattr(draft.driver, name)]

    def _totals(self, draft: _Draft) -> Totals:
        return Totals(total_price=self._total(draft), currency=draft.currency,
                      missing_driver_fields=self._missing_driver_fields(draft))

    # --- Ablauf ---

    def create(self, offer_matrix_id: str, offer_id: str, currency: str | None,
               search: SearchContext | None) -> BookingDraft:
        car = _find_car(offer_id)
        if car is None:
            raise InvalidChoice(f"Unknown offer {offer_id!r} (offers expire quickly; search again)")
        days = DEFAULT_DAYS
        if search and search.pickup_date and search.return_date:
            days = max(1, (search.return_date - search.pickup_date).days)
        default_plan = next(p.plan_number for p in _catalog()["plans"] if p.selected)
        draft = _Draft(car=car, currency=(currency or car.currency or DEFAULT_CURRENCY).upper(), search=search,
                       days=days, created_at=dt.datetime.now(dt.timezone.utc), mileage=default_plan)
        booking_id = f"MOCK-{uuid.uuid4().hex[:8].upper()}"
        self._drafts[booking_id] = draft
        return BookingDraft(booking_id=booking_id, vehicle=_vehicle(car), expires_in_minutes=DRAFT_MINUTES,
                            **self._totals(draft).model_dump())

    def mileage_plans(self, booking_id: str) -> MileagePlansResponse:
        draft = self._draft(booking_id)
        plans = [p.model_copy(update={"selected": p.plan_number == draft.mileage}) for p in _catalog()["plans"]]
        return MileagePlansResponse(plans=plans, auto_selected=len(plans) == 1, **self._totals(draft).model_dump())

    def choose_mileage(self, booking_id: str, plan_number: str) -> Totals:
        draft = self._draft(booking_id)
        if _plan_by_number(plan_number) is None:
            raise InvalidChoice(f"Unknown mileage plan {plan_number!r}")
        draft.mileage = plan_number
        return self._totals(draft)

    def protection_packages(self, booking_id: str) -> ProtectionResponse:
        draft = self._draft(booking_id)
        packages = [p.model_copy(update={"selected": p.id == draft.protection}) for p in _catalog()["packages"]]
        return ProtectionResponse(packages=packages, **self._totals(draft).model_dump())

    def choose_protection(self, booking_id: str, package_id: str | None) -> Totals:
        draft = self._draft(booking_id)
        if package_id is not None and _package_by_id(package_id) is None:
            raise InvalidChoice(f"Unknown protection package {package_id!r}")
        draft.protection = package_id
        return self._totals(draft)

    def addons(self, booking_id: str) -> AddOnsResponse:
        draft = self._draft(booking_id)
        addons: list[AddOn] = [a.model_copy(update={"quantity": draft.addons.get(a.charge_code, 0)})
                               for a in _catalog()["addons"]]
        return AddOnsResponse(addons=addons, **self._totals(draft).model_dump())

    def choose_addons(self, booking_id: str, items: dict[str, int]) -> Totals:
        """Wie ConfigureAddOns: nicht genannte Extras bleiben, Menge 0 entfernt eines."""
        draft = self._draft(booking_id)
        for code, quantity in items.items():
            addon = _addon_by_code(code)
            if addon is None:
                raise InvalidChoice(f"Unknown add-on {code!r}")
            if addon.max_quantity is not None and quantity > addon.max_quantity:
                raise InvalidChoice(f"At most {addon.max_quantity} of {code!r} allowed")
        for code, quantity in items.items():
            if quantity == 0:
                draft.addons.pop(code, None)
            else:
                draft.addons[code] = quantity
        return self._totals(draft)

    def set_driver(self, booking_id: str, driver: DriverDetails) -> Totals:
        draft = self._draft(booking_id)
        draft.driver = driver
        return self._totals(draft)

    def summary(self, booking_id: str) -> BookingSummary:
        draft = self._draft(booking_id, editable=False)
        search = draft.search or SearchContext()
        plan = _plan_by_number(draft.mileage)
        package = _package_by_id(draft.protection) if draft.protection else None
        total = self._total(draft)
        driver = draft.driver
        expires = draft.created_at + dt.timedelta(minutes=DRAFT_MINUTES)
        return BookingSummary(
            booking_id=booking_id,
            vehicle=_vehicle(draft.car),
            pickup=_stop(search.pickup_location_id, search.pickup_date, search.pickup_time),
            dropoff=_stop(search.return_location_id or search.pickup_location_id, search.return_date, search.return_time),
            mileage=SummaryItem(id=plan.plan_number, name=plan.title,
                                price_label=plan.price.label if plan.price else None),
            protection=SummaryItem(id=package.id, name=package.name, price_label=package.price.label) if package else None,
            extras=[SummaryItem(id=code, name=_addon_by_code(code).name, quantity=quantity,
                                price_label=_addon_by_code(code).price.label) for code, quantity in draft.addons.items()],
            driver=DriverInfo(**driver.model_dump(include=set(DRIVER_FIELDS), mode="json")) if driver else None,
            total_price=total,
            currency=draft.currency,
            missing_driver_fields=self._missing_driver_fields(draft),
            price_breakdown=[
                PriceSection(type="RENTAL_CHARGES", title="Rental charges", lines=self._lines(draft)),
                PriceSection(type="TOTAL", title="Total", lines=[PriceLine(description="Total (incl. tax)", amount=total)]),
            ],
            terms=[term.model_copy() for term in _catalog()["terms"]],
            payment_plan="pay on pickup",
            expires_at=expires.isoformat().replace("+00:00", "Z"),
        )

    def confirm(self, booking_id: str, agreed_total_price: float, consent_ids: list[str]) -> Reservation:
        draft = self._draft(booking_id)

        missing = [f"driver.{name}" for name in self._missing_driver_fields(draft)]
        if missing:
            raise BookingNotReady(missing)

        total = self._total(draft)
        if abs(agreed_total_price - total) > 0.005:
            raise PriceChanged(total, draft.currency)

        check_consents(_catalog()["terms"], consent_ids)

        draft.reservation = Reservation(reservation_number=f"MOCK-RES-{secrets.randbelow(10**7):07d}",
                                        total_price=total, currency=draft.currency)
        return draft.reservation
