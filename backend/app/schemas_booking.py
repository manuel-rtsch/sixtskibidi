"""API-Vertrag für den Buchungsablauf (CreateBooking bis ConfirmBooking).

Das Frontend kennt nur diese Modelle. Wie der Sixt-MCP die Daten liefert, steckt allein im Service.
"""
from __future__ import annotations

import datetime as dt
from datetime import date

from pydantic import BaseModel, Field, field_validator

from .schemas import TIME_PATTERN, Car

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
# Der Sixt-Server lehnt Nummern ohne Ländervorwahl ab (ConfigureDriver).
PHONE_PATTERN = r"^\+\d{1,3}[\d\s\-]{5,15}$"
MIN_DRIVER_AGE = 18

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
    email: str = Field(pattern=EMAIL_PATTERN)
    phone_number: str = Field(pattern=PHONE_PATTERN, description="mit Ländervorwahl, z. B. +49 151 12345678")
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

class Totals(BaseModel):
    """Aktueller Gesamtpreis nach einer Änderung."""

    total_price: float
    currency: str
    missing_driver_fields: list[str] = Field(default_factory=list)


class BookingDraft(Totals):
    booking_id: str
    vehicle: Car
    expires_in_minutes: int = 60  # der Entwurf verfällt beim Server nach etwa 60 Minuten


class MileagePlan(BaseModel):
    plan_number: str
    title: str
    price: float  # Aufpreis zum Angebotspreis
    included_km: int | None  # None = unbegrenzt
    extra_km_price: float | None  # Preis pro zusätzlichem km, None bei unbegrenzt


class MileagePlansResponse(BaseModel):
    plans: list[MileagePlan]
    selected: str | None
    auto_selected: bool  # nur ein Paket: schon gewählt, der Nutzer muss nicht entscheiden


class ProtectionPackage(BaseModel):
    id: str
    name: str
    price: float
    deductible: float  # Selbstbeteiligung
    stars: int  # 1 bis 5


class ProtectionResponse(BaseModel):
    packages: list[ProtectionPackage]
    selected: str | None


class AddOn(BaseModel):
    charge_code: str
    name: str
    price: float
    is_protection: bool  # einzelnes Schutzprodukt, auch ohne Schutzpaket buchbar
    max_quantity: int


class AddOnsResponse(BaseModel):
    addons: list[AddOn]
    selected: dict[str, int]  # charge_code -> Menge


class SummaryLine(BaseModel):
    label: str
    price: float


class Stop(BaseModel):
    location: str | None = None
    date: dt.date | None = None  # dt.date, weil das Feld "date" den Typ im Klassenkörper überdeckt
    time: str | None = None


class Term(BaseModel):
    consent_id: str
    type: str
    confirmation: str  # "required" | "optional" | "none" (nur anzeigen, nicht annehmen)
    text: str


class BookingSummary(BaseModel):
    booking_id: str
    vehicle: Car
    pickup: Stop
    dropoff: Stop
    mileage: str | None
    protection: str | None
    extras: list[SummaryLine]
    driver: DriverDetails | None
    total_price: float
    currency: str
    missing_driver_fields: list[str]
    terms: list[Term]
    pay_on_pickup: bool = True  # nichts wird jetzt bezahlt
    payment_required_at_booking: bool = False  # manche Stationen verlangen eine Zahlungsmethode im Profil
    payment_method_on_profile: bool = False


class Reservation(BaseModel):
    reservation_number: str
    total_price: float
    currency: str
    pay_on_pickup: bool = True
