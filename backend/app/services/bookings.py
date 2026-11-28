"""Buchungsablauf: Interface, Fehler und Mock.

Der Mock hält den Zustand im Speicher und verhält sich wie der Sixt-MCP laut Tool-Beschreibungen
(CreateBooking bis ConfirmBooking). Er bucht nie etwas Echtes. Die Preise und Pakete sind erfunden
und sollen nur realistisch aussehen. Eine MCP-Variante kommt, sobald die echten Antwortformen
bekannt sind; sie liefert dann dieselben Modelle (app/schemas_booking.py).
"""
from __future__ import annotations

import json
import secrets
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..schemas import Car
from ..schemas_booking import (DRIVER_FIELDS, AddOn, AddOnsResponse, BookingDraft, BookingSummary,
                               DriverDetails, MileagePlan, MileagePlansResponse, ProtectionPackage,
                               ProtectionResponse, Reservation, SearchContext, Stop, SummaryLine,
                               Term, Totals)
from .offers import FIXTURE_PATH, POOL_FIXTURE_PATH, normalize_offer

LOCATIONS_FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "suggest_locations.json"


# --- Fehler (werden in main.py zu HTTP-Antworten) -----------------------------------------------

class BookingError(Exception):
    """Basis aller Fehler des Buchungsablaufs."""


class BookingNotFound(BookingError):
    """Unbekannte booking_id (oder der Entwurf ist abgelaufen)."""


class InvalidChoice(BookingError):
    """Unbekanntes Paket, Extra oder Angebot, oder eine ungültige Kombination von Bedingungen."""


class AlreadyConfirmed(BookingError):
    """Die Buchung ist schon bestätigt und lässt sich nicht mehr ändern."""


class BookingNotReady(BookingError):
    def __init__(self, missing: list[str]):
        super().__init__(f"Booking is not ready, missing: {', '.join(missing)}")
        self.missing = missing


class PriceChanged(BookingError):
    def __init__(self, total_price: float, currency: str):
        super().__init__(f"The price changed to {total_price:.2f} {currency}; show the summary again")
        self.total_price, self.currency = total_price, currency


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


# --- Mock-Katalog (erfunden) ------------------------------------------------------------------

MILEAGE_PLANS = {
    "LIMITED": MileagePlan(plan_number="LIMITED", title="Limited mileage", price=0.0,
                           included_km=600, extra_km_price=0.35),
    "UNLIMITED": MileagePlan(plan_number="UNLIMITED", title="Unlimited mileage", price=29.0,
                             included_km=None, extra_km_price=None),
}

PROTECTION_PACKAGES = {
    "BASIC": ProtectionPackage(id="BASIC", name="Basic Protection", price=9.0, deductible=1500.0, stars=2),
    "SMART": ProtectionPackage(id="SMART", name="Smart Protection", price=19.0, deductible=500.0, stars=3),
    "ALL_IN": ProtectionPackage(id="ALL_IN", name="All-Inclusive Protection", price=39.0, deductible=0.0, stars=5),
}

ADDONS = {
    "GPS": AddOn(charge_code="GPS", name="Navigation system", price=9.0, is_protection=False, max_quantity=1),
    "CHILD_SEAT": AddOn(charge_code="CHILD_SEAT", name="Child seat", price=7.0, is_protection=False, max_quantity=3),
    "SECOND_DRIVER": AddOn(charge_code="SECOND_DRIVER", name="Additional driver", price=12.0,
                           is_protection=False, max_quantity=2),
    "TYRE_GLASS": AddOn(charge_code="TYRE_GLASS", name="Tyre and windshield cover", price=6.0,
                        is_protection=True, max_quantity=1),
}

# Bedingungen der Zusammenfassung. "required" muss angenommen werden, "none" wird nur gezeigt.
# Die zwei SMS-Bedingungen sind eine Ja/Nein-Wahl: höchstens eine der beiden schicken.
TERMS = (
    Term(consent_id="TERMS_GENERAL", type="general_terms", confirmation="required",
         text="I accept the rental terms and conditions."),
    Term(consent_id="PRIVACY_NOTICE", type="privacy", confirmation="none",
         text="Your data is processed as described in the privacy notice."),
    Term(consent_id="TEXT_MESSAGE_V2", type="text_message_v2", confirmation="optional",
         text="Yes, send me updates about my rental by text message."),
    Term(consent_id="NO_TEXT_MESSAGE", type="no_text_message", confirmation="optional",
         text="No, do not send me text messages."),
)
TEXT_MESSAGE_IDS = {"TEXT_MESSAGE_V2", "NO_TEXT_MESSAGE"}

DEFAULT_CURRENCY = "EUR"


@dataclass
class _Draft:
    car: Car
    currency: str
    search: SearchContext | None
    mileage: str | None = None
    protection: str | None = None
    addons: dict[str, int] = field(default_factory=dict)
    driver: DriverDetails | None = None
    reservation: Reservation | None = None


def _find_car(offer_id: str) -> Car | None:
    for path in (POOL_FIXTURE_PATH, FIXTURE_PATH):
        for raw in json.loads(path.read_text(encoding="utf-8"))["offers"]:
            if raw["offer_id"] == offer_id:
                return normalize_offer(raw)
    return None


def _location_title(location_id: str | None) -> str | None:
    if not location_id:
        return None
    for entry in json.loads(LOCATIONS_FIXTURE.read_text(encoding="utf-8"))["suggestions"]:
        if entry["location"]["location_id"] == location_id:
            return entry["location"]["title"]
    return location_id


class MockBookingService:
    """Bucht nichts Echtes. Der Zustand liegt im Speicher und geht beim Neustart verloren."""

    def __init__(self) -> None:
        self._drafts: dict[str, _Draft] = {}

    # --- Hilfen ---

    def _draft(self, booking_id: str, *, editable: bool = True) -> _Draft:
        draft = self._drafts.get(booking_id)
        if draft is None:
            raise BookingNotFound(f"Unknown booking {booking_id!r} (drafts expire after about 60 minutes)")
        if editable and draft.reservation is not None:
            raise AlreadyConfirmed("This booking is already confirmed")
        return draft

    @staticmethod
    def _total(draft: _Draft) -> float:
        total = draft.car.price_total
        if draft.mileage:
            total += MILEAGE_PLANS[draft.mileage].price
        if draft.protection:
            total += PROTECTION_PACKAGES[draft.protection].price
        total += sum(ADDONS[code].price * quantity for code, quantity in draft.addons.items())
        return round(total, 2)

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
        booking_id = f"MOCK-{uuid.uuid4().hex[:8].upper()}"
        draft = _Draft(car=car, currency=(currency or car.currency or DEFAULT_CURRENCY).upper(), search=search)
        self._drafts[booking_id] = draft
        totals = self._totals(draft)
        return BookingDraft(booking_id=booking_id, vehicle=car, **totals.model_dump())

    def mileage_plans(self, booking_id: str) -> MileagePlansResponse:
        draft = self._draft(booking_id)
        return MileagePlansResponse(plans=list(MILEAGE_PLANS.values()), selected=draft.mileage, auto_selected=False)

    def choose_mileage(self, booking_id: str, plan_number: str) -> Totals:
        draft = self._draft(booking_id)
        if plan_number not in MILEAGE_PLANS:
            raise InvalidChoice(f"Unknown mileage plan {plan_number!r}")
        draft.mileage = plan_number
        return self._totals(draft)

    def protection_packages(self, booking_id: str) -> ProtectionResponse:
        draft = self._draft(booking_id)
        return ProtectionResponse(packages=list(PROTECTION_PACKAGES.values()), selected=draft.protection)

    def choose_protection(self, booking_id: str, package_id: str | None) -> Totals:
        draft = self._draft(booking_id)
        if package_id is not None and package_id not in PROTECTION_PACKAGES:
            raise InvalidChoice(f"Unknown protection package {package_id!r}")
        draft.protection = package_id
        return self._totals(draft)

    def addons(self, booking_id: str) -> AddOnsResponse:
        draft = self._draft(booking_id)
        return AddOnsResponse(addons=list(ADDONS.values()), selected=dict(draft.addons))

    def choose_addons(self, booking_id: str, items: dict[str, int]) -> Totals:
        """Wie ConfigureAddOns: nicht genannte Extras bleiben, Menge 0 entfernt eines."""
        draft = self._draft(booking_id)
        for code, quantity in items.items():
            if code not in ADDONS:
                raise InvalidChoice(f"Unknown add-on {code!r}")
            if quantity > ADDONS[code].max_quantity:
                raise InvalidChoice(f"At most {ADDONS[code].max_quantity} of {code!r} allowed")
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
        extras = [SummaryLine(label=ADDONS[code].name + (f" x{q}" if q > 1 else ""), price=round(ADDONS[code].price * q, 2))
                  for code, q in draft.addons.items()]
        return BookingSummary(
            booking_id=booking_id,
            vehicle=draft.car,
            pickup=Stop(location=_location_title(search.pickup_location_id), date=search.pickup_date,
                        time=search.pickup_time),
            dropoff=Stop(location=_location_title(search.return_location_id or search.pickup_location_id),
                         date=search.return_date, time=search.return_time),
            mileage=MILEAGE_PLANS[draft.mileage].title if draft.mileage else None,
            protection=PROTECTION_PACKAGES[draft.protection].name if draft.protection else None,
            extras=extras,
            driver=draft.driver,
            total_price=self._total(draft),
            currency=draft.currency,
            missing_driver_fields=self._missing_driver_fields(draft),
            terms=list(TERMS),
        )

    def confirm(self, booking_id: str, agreed_total_price: float, consent_ids: list[str]) -> Reservation:
        draft = self._draft(booking_id)

        missing = []
        if draft.mileage is None:
            missing.append("mileage_plan")
        missing += [f"driver.{name}" for name in self._missing_driver_fields(draft)]
        if missing:
            raise BookingNotReady(missing)

        total = self._total(draft)
        if abs(agreed_total_price - total) > 0.005:
            raise PriceChanged(total, draft.currency)

        known = {term.consent_id for term in TERMS}
        unknown = sorted(set(consent_ids) - known)
        if unknown:
            raise InvalidChoice(f"Unknown consent ids: {', '.join(unknown)}")
        if TEXT_MESSAGE_IDS <= set(consent_ids):
            raise InvalidChoice("Choose either text messages or no text messages, not both")
        required = {term.consent_id for term in TERMS if term.confirmation == "required"}
        if not required <= set(consent_ids):
            raise InvalidChoice(f"Required terms not accepted: {', '.join(sorted(required - set(consent_ids)))}")

        draft.reservation = Reservation(reservation_number=f"MOCK-RES-{secrets.randbelow(10**7):07d}",
                                        total_price=total, currency=draft.currency)
        return draft.reservation
