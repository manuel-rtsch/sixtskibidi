"""API-Vertrag für den Buchungsablauf (CreateBooking bis ConfirmBooking).

Das Frontend kennt nur diese Modelle. Wie der Sixt-MCP die Daten liefert, steckt allein im Service
(und in services/booking_map.py). Die Form orientiert sich an den echten Antworten des Servers
(Fixtures in tests/fixtures/booking/).

Wichtig zu Preisen: Nur `total_price` ist verbindlich. Die Preise einzelner Zeilen (`PriceTag`)
sind Anhaltswerte (netto, pro Tag oder einmalig), Steuern und Gebühren kommen beim Gesamtpreis dazu.
"""
from __future__ import annotations

import datetime as dt
import re
from datetime import date

from pydantic import BaseModel, Field, field_validator

from .schemas import TIME_PATTERN

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
# Der Sixt-Server lehnt Nummern ohne Ländervorwahl ab (ConfigureDriver).
PHONE_PATTERN = r"^\+\d{1,3}[\d\s\-]{5,15}$"
MIN_DRIVER_AGE = 18

# Unsere Namen. Der Server nennt sie in missing_driver_fields teils anders (phone, birthdate).
DRIVER_FIELDS = ("first_name", "last_name", "email", "phone_number", "date_of_birth")


# --- Anfragen ---------------------------------------------------------------------------

class SearchContext(BaseModel):
    """Die Suche, aus der das Angebot stammt. Optional: der echte MCP kennt sie selbst
    (über die offer_matrix_id), der Mock zeigt sie nur in der Zusammenfassung an."""

    pickup_location_id: str | None = None
    return_location_id: str | None = None
    pickup_date: date | None = None
    return_date: date | None = None
    pickup_time: str | None = Field(None, pattern=TIME_PATTERN)
    return_time: str | None = Field(None, pattern=TIME_PATTERN)


class CreateBookingRequest(BaseModel):
    offer_matrix_id: str = Field(min_length=1, description="aus /api/offers, /api/spin oder /api/slot")
    offer_id: str = Field(min_length=1)
    currency: str | None = Field(None, min_length=3, max_length=3, description="ISO 4217, z. B. EUR")
    search: SearchContext | None = None
    game_proof: str | None = Field(None, description="Gewinnnachweis aus /api/slot; gibt den simulierten Spielbonus")


class MileageChoice(BaseModel):
    plan_number: str = Field(min_length=1)


class ProtectionChoice(BaseModel):
    package_id: str | None = Field(None, description="null = kein Schutzpaket")


class AddOnItem(BaseModel):
    charge_code: str = Field(min_length=1)
    quantity: int = Field(ge=0, le=9, description="0 entfernt das Extra wieder")


class AddOnsChoice(BaseModel):
    items: list[AddOnItem]


class DriverDetails(BaseModel):
    first_name: str = Field(min_length=1, max_length=60)
    last_name: str = Field(min_length=1, max_length=60)
    email: str
    phone_number: str = Field(description="mit Ländervorwahl, z. B. +49 151 12345678")
    date_of_birth: date
    street: str | None = None
    city: str | None = None
    zip_code: str | None = None
    country_code: str | None = Field(None, pattern=r"^[A-Z]{2}$", description="ISO 3166-1 alpha-2, z. B. DE")

    @field_validator("date_of_birth")
    @classmethod
    def _adult(cls, value: date) -> date:
        today = date.today()
        age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
        if age < MIN_DRIVER_AGE:
            raise ValueError(f"driver must be at least {MIN_DRIVER_AGE} years old")
        return value

    # Eigene Prüfungen statt `pattern=`: die Standardmeldung zeigt den Spielern nur den regulären Ausdruck.
    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        if not re.match(EMAIL_PATTERN, value):
            raise ValueError("must be a valid email address, e.g. max@example.com")
        return value

    @field_validator("phone_number")
    @classmethod
    def _phone(cls, value: str) -> str:
        if not re.match(PHONE_PATTERN, value):
            raise ValueError("must include the country code, e.g. +49 151 12345678")
        return value

    @field_validator("first_name", "last_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class ConfirmRequest(BaseModel):
    confirmed: bool = Field(description="muss true sein: nur nach ausdrücklichem Ja des Nutzers senden")
    agreed_total_price: float = Field(gt=0, description="total_price aus der Zusammenfassung, die der Nutzer gesehen hat")
    consent_ids: list[str] = Field(default_factory=list, description="consent_id jeder akzeptierten Bedingung")

    @field_validator("confirmed")
    @classmethod
    def _must_be_true(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("confirmed must be true")
        return value


# --- Antworten --------------------------------------------------------------------------

class PriceTag(BaseModel):
    """Preis einer Zeile, aus dem Text des Servers gelesen ("14.17 EUR / day")."""

    label: str  # Originaltext, direkt anzeigbar
    amount: float | None = None
    unit: str | None = None  # "day" | "one_time" | "day_and_driver"


class BookingVehicle(BaseModel):
    title: str
    subtitle: str | None = None
    image_url: str | None = None
    group_type: str
    transmission: str
    passengers: int


class Totals(BaseModel):
    """Aktueller Gesamtpreis (verbindlich) nach einer Änderung."""

    total_price: float
    currency: str
    missing_driver_fields: list[str] = Field(default_factory=list)


class BookingDraft(Totals):
    booking_id: str
    vehicle: BookingVehicle
    expires_in_minutes: int = 60  # der Entwurf verfällt beim Server nach etwa 60 Minuten


class MileagePlan(BaseModel):
    plan_number: str
    title: str
    description: str | None = None
    price: PriceTag | None = None  # None = im Preis enthalten
    extra_km_cost: float | None = None  # Preis pro zusätzlichem km bei begrenztem Paket
    selected: bool


class MileagePlansResponse(Totals):
    plans: list[MileagePlan]
    auto_selected: bool  # nur ein Paket: schon gewählt, der Nutzer muss nicht entscheiden


class ProtectionPackage(BaseModel):
    id: str
    name: str
    features: list[str] = Field(default_factory=list)
    price: PriceTag
    deductible: str | None = None  # Text, z. B. "Deductible: up to €1,100.00"
    stars: int | None = None  # None bei "kein Schutz"
    selected: bool


class ProtectionResponse(Totals):
    packages: list[ProtectionPackage]


class AddOn(BaseModel):
    charge_code: str
    name: str
    description: str | None = None
    price: PriceTag
    is_protection: bool  # einzelnes Schutzprodukt, auch ohne Schutzpaket buchbar
    max_quantity: int | None = None
    quantity: int  # 0 = nicht gewählt


class AddOnsResponse(Totals):
    addons: list[AddOn]


class SummaryItem(BaseModel):
    """Eine gewählte Position der Zusammenfassung (Kilometerpaket, Schutz oder Extra)."""

    id: str
    name: str
    quantity: int = 1
    price_label: str | None = None


class DriverInfo(BaseModel):
    """Fahrer, wie ihn die Zusammenfassung zeigt (ohne unsere Eingabeprüfung, nur Anzeige)."""

    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    phone_number: str | None = None
    date_of_birth: str | None = None


class Stop(BaseModel):
    location: str | None = None
    date: dt.date | None = None  # dt.date, weil das Feld "date" den Typ im Klassenkörper überdeckt
    time: str | None = None


class PriceLine(BaseModel):
    description: str
    amount: float  # negativ bei Rabatten


class PriceSection(BaseModel):
    type: str  # RENTAL_CHARGES | FEES_AND_TAXES | DISCOUNT | TOTAL
    title: str
    lines: list[PriceLine]


class Term(BaseModel):
    consent_id: str
    type: str
    confirmation: str  # "optional" | "required" | "none" (nur anzeigen, nicht annehmen)
    required: bool
    text: str  # kann Markdown-Links enthalten


class GameBonusLine(BaseModel):
    """Der simulierte Spielbonus in der Zusammenfassung. Er ändert `total_price` nicht."""

    name: str = "Game bonus (simulated)"
    amount: float  # positiver Betrag, der vom Preis abgezogen gedacht ist
    currency: str
    percent: int
    total_after_bonus: float  # total_price minus Bonus, nie unter 0


class BookingSummary(Totals):
    booking_id: str
    vehicle: BookingVehicle
    pickup: Stop
    dropoff: Stop
    mileage: SummaryItem | None
    protection: SummaryItem | None
    extras: list[SummaryItem]
    driver: DriverInfo | None
    price_breakdown: list[PriceSection]
    terms: list[Term]
    payment_plan: str  # z. B. "pay on pickup": jetzt wird nichts bezahlt
    payment_required_at_booking: bool = False  # manche Stationen verlangen eine Zahlungsmethode im Profil
    payment_method_on_profile: bool = False
    expires_at: str | None = None
    game_bonus: GameBonusLine | None = None


class Reservation(BaseModel):
    reservation_number: str
    total_price: float
    currency: str


# --- My Garage: Reservierung nachschlagen und stornieren -------------------------------------------

class ReservationLookup(BaseModel):
    """Sixt verlangt Reservierungsnummer, Nachname und E-Mail genau wie auf der Reservierung.
    Als POST-Body und nicht in der URL, damit Name und E-Mail nicht in Server-Logs landen."""

    reservation_number: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        if not re.match(EMAIL_PATTERN, value.strip()):
            raise ValueError("must be a valid email address, e.g. max@example.com")
        return value.strip()


class ReservationDetails(BaseModel):
    reservation_number: str
    status: str  # "confirmed" | "cancelled" | sonst der Text von Sixt
    vehicle: BookingVehicle | None = None
    pickup: Stop
    dropoff: Stop
    driver: DriverInfo | None = None
    total_price: float | None = None
    currency: str | None = None


class CancelCost(BaseModel):
    amount: float
    currency: str


class CancelPreview(BaseModel):
    """Was Sixt zum Stornieren sagt (noch nichts storniert)."""

    reservation_number: str
    can_cancel: bool | None  # None: Sixt hat es nicht gesagt
    cancellation_cost: CancelCost | None  # None: Sixt nennt keine Kosten
    reason: str | None = None


class CancelRequest(ReservationLookup):
    confirmed: bool = Field(description="muss true sein: nur nach ausdrücklichem Ja zu den Kosten")
    agreed_amount: float = Field(ge=0, description="die Kosten aus cancel-preview, denen der Nutzer zugestimmt hat")
    agreed_currency: str = Field(min_length=3, max_length=3)

    @field_validator("confirmed")
    @classmethod
    def _must_be_true(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("confirmed must be true")
        return value


class CancelResult(BaseModel):
    reservation_number: str
    cancelled: bool
    cancellation_cost: CancelCost | None = None
