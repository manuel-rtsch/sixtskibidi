"""Übersetzt die rohen Antworten des Sixt-MCP in unseren Vertrag (app/schemas_booking.py).

Die Formen stammen aus echten Antworten (tests/fixtures/booking/). Alles, was der Server als Text
liefert ("199.49 EUR", "14.17 EUR / day", "2026-12-02 10:00:00"), wird hier in Zahlen und Daten
umgewandelt. Fehlt ein Pflichtfeld, gibt es einen KeyError (kein stilles Raten, wie bei den Angeboten).
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from ..mcp.client import McpError
from ..schemas_booking import (AddOn, BookingSummary, BookingVehicle, CancelCost, CancelPreview,
                               DriverInfo, MileagePlan, PriceLine, PriceSection, PriceTag,
                               ProtectionPackage, ReservationDetails, Stop, SummaryItem, Term, Totals)

# Der Server nennt zwei Fahrerfelder in missing_driver_fields anders als ConfigureDriver sie annimmt.
_DRIVER_FIELD_NAMES = {"phone": "phone_number", "birthdate": "date_of_birth"}

_MONEY = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*([A-Z]{3})\s*(.*?)\s*$")
_UNITS = {"day": "day", "one-time": "one_time", "day & driver": "day_and_driver"}


def parse_money(text: str) -> tuple[float, str]:
    """"199.49 EUR" -> (199.49, "EUR")."""
    match = _MONEY.match(text)
    if not match or match.group(3):
        raise ValueError(f"not a money amount: {text!r}")
    return float(match.group(1)), match.group(2)


def parse_price_tag(label: str | None) -> PriceTag | None:
    """"14.17 EUR / day" -> PriceTag(amount=14.17, unit="day"). Unlesbares bleibt als reiner Text."""
    if not label:
        return None
    match = _MONEY.match(label)
    if not match:
        return PriceTag(label=label)
    unit_text = match.group(3).lstrip("/").strip().lower()
    return PriceTag(label=label, amount=float(match.group(1)), unit=_UNITS.get(unit_text))


def map_driver_fields(names: list[str] | None) -> list[str]:
    return [_DRIVER_FIELD_NAMES.get(name, name) for name in names or []]


def normalize_totals(raw: dict[str, Any]) -> Totals:
    amount, currency = parse_money(raw["total_price"])
    return Totals(total_price=amount, currency=raw.get("currency") or currency,
                  missing_driver_fields=map_driver_fields(raw.get("missing_driver_fields")))


def normalize_vehicle(raw: dict[str, Any]) -> BookingVehicle:
    return BookingVehicle(title=raw["title"], subtitle=raw.get("sub_title"), image_url=raw.get("image"),
                          group_type=raw["group_type"], transmission=raw["transmission"],
                          passengers=raw["passengers"])


def normalize_mileage_plans(raw_plans: list[dict[str, Any]]) -> list[MileagePlan]:
    plans = []
    for raw in raw_plans:
        extra = raw.get("extra_mileage_cost")
        plans.append(MileagePlan(
            plan_number=str(raw["plan_number"]), title=raw["title"], description=raw.get("description"),
            price=parse_price_tag(raw.get("price_label")),
            extra_km_cost=parse_money(extra)[0] if extra else None,
            selected=bool(raw.get("is_selected"))))
    return plans


def normalize_packages(raw_packages: list[dict[str, Any]]) -> list[ProtectionPackage]:
    packages = []
    for raw in raw_packages:
        price = parse_price_tag(raw.get("price_label")) or PriceTag(label="", amount=raw.get("price"))
        packages.append(ProtectionPackage(
            id=str(raw["id"]), name=raw["name"], features=raw.get("features") or [], price=price,
            deductible=raw.get("deductible_text"), stars=raw.get("stars"),
            selected=bool(raw.get("is_selected"))))
    return packages


def normalize_addons(raw_addons: list[dict[str, Any]]) -> list[AddOn]:
    """CreateBooking nennt das Extra `name`, GetAddOns `title`; die Menge steht nur bei gewählten."""
    addons = []
    for raw in raw_addons:
        selected = bool(raw.get("is_selected"))
        addons.append(AddOn(
            charge_code=raw["charge_code"], name=raw.get("name") or raw["title"],
            description=raw.get("description"), price=parse_price_tag(raw["price_label"]),
            is_protection=bool(raw.get("is_protection")), max_quantity=raw.get("max_quantity"),
            quantity=raw.get("quantity", 1) if selected else 0))
    return addons


def _stop(location: str | None, at: str | None) -> Stop:
    if not at:
        return Stop(location=location)
    moment = dt.datetime.fromisoformat(at)  # "2026-12-02 10:00:00"
    return Stop(location=location, date=moment.date(), time=moment.strftime("%H:%M"))


# --- My Garage -------------------------------------------------------------------------------------
# ACHTUNG: Von GetBooking und CancelBooking haben wir nie eine echte Antwort gesehen (dafür bräuchte es eine
# echte Reservierung). Die Feldnamen sind aus den Tool-Beschreibungen und den verwandten Antworten
# (GetBookingSummary) abgeleitet. Deshalb wird hier tolerant gelesen: mehrere mögliche Namen, fehlende
# Felder bleiben leer. Sobald eine echte Antwort vorliegt, gehört sie als Fixture in die Tests.

def _first(raw: dict[str, Any], *keys: str) -> Any:
    return next((raw[key] for key in keys if raw.get(key) not in (None, "")), None)


def _amount(value: Any) -> tuple[float | None, str | None]:
    """Betrag und Währung aus einer Zahl, einem Text ("25.00 EUR") oder einem Objekt ({amount, currency})."""
    if isinstance(value, bool) or value is None:
        return None, None
    if isinstance(value, (int, float)):
        return float(value), None
    if isinstance(value, str):
        try:
            return parse_money(value)
        except ValueError:
            return None, None
    if isinstance(value, dict):
        amount = _first(value, "amount", "value")
        currency = _first(value, "currency", "currency_code")
        try:
            return (float(amount) if amount is not None else None), currency
        except (TypeError, ValueError):
            return None, None
    return None, None


def _safe_stop(location: str | None, at: str | None) -> Stop:
    try:
        return _stop(location, at)
    except ValueError:  # unbekanntes Datumsformat
        return Stop(location=location)


def normalize_reservation(raw: dict[str, Any], fallback_number: str) -> ReservationDetails:
    try:
        vehicle = normalize_vehicle(raw["vehicle"])
    except (KeyError, TypeError):
        vehicle = None
    driver = raw.get("driver")
    total, currency = _amount(raw.get("total_price"))
    return ReservationDetails(
        reservation_number=str(_first(raw, "reservation_id", "reservation_number", "reservation_no") or fallback_number),
        status=str(_first(raw, "status", "state") or "unknown").lower(),
        vehicle=vehicle,
        pickup=_safe_stop(raw.get("pickup_location"), raw.get("pickup_at")),
        dropoff=_safe_stop(raw.get("return_location"), raw.get("return_at")),
        driver=DriverInfo(**{k: driver.get(k) for k in DriverInfo.model_fields}) if isinstance(driver, dict) and driver else None,
        total_price=total,
        currency=currency or raw.get("currency"),
    )


def normalize_cancel_preview(raw: dict[str, Any], reservation_number: str) -> CancelPreview:
    can_cancel = next((raw[key] for key in ("can_cancel", "cancellable", "is_cancellable", "cancelable")
                       if isinstance(raw.get(key), bool)), None)
    amount, currency = _amount(raw.get("cancellation_cost"))
    cost = None
    if amount is not None:
        currency = currency or _first(raw, "cancellation_currency", "currency")
        if not currency:
            # Ohne Währung ließe sich dem Betrag nicht sicher zustimmen (CancelBooking verlangt agreed_currency).
            raise McpError(f"CancelBooking returned a cancellation cost without currency: {str(raw)[:200]}")
        cost = CancelCost(amount=amount, currency=str(currency).upper())
    return CancelPreview(reservation_number=reservation_number, can_cancel=can_cancel, cancellation_cost=cost,
                         reason=_first(raw, "reason", "message", "status_message"))


def normalize_summary(raw: dict[str, Any]) -> BookingSummary:
    totals = normalize_totals(raw)
    mileage = raw.get("mileage_plan")
    protection = raw.get("protection")
    driver = raw.get("driver")
    return BookingSummary(
        **totals.model_dump(),
        booking_id=raw["booking_id"],
        vehicle=normalize_vehicle(raw["vehicle"]),
        pickup=_stop(raw.get("pickup_location"), raw.get("pickup_at")),
        dropoff=_stop(raw.get("return_location"), raw.get("return_at")),
        mileage=SummaryItem(id=str(mileage["plan_number"]), name=mileage["label"],
                            price_label=mileage.get("price_label")) if mileage else None,
        protection=SummaryItem(id=str(protection["id"]), name=protection["name"],
                               price_label=protection.get("price_label")) if protection else None,
        extras=[SummaryItem(id=item["charge_code"], name=item["name"], quantity=item.get("quantity", 1),
                            price_label=item.get("price_label")) for item in raw.get("add_ons") or []],
        driver=DriverInfo(**{k: driver.get(k) for k in DriverInfo.model_fields}) if driver else None,
        price_breakdown=[PriceSection(type=section["type"], title=section["title"], lines=[
            PriceLine(description=line["description"], amount=line["amount"]) for line in section["lines"]])
            for section in raw.get("price_breakdown") or []],
        terms=[Term(consent_id=term["consent_id"], type=term["type"], confirmation=term["confirmation"],
                    required=bool(term.get("required")), text=term["text"]) for term in raw.get("terms") or []],
        payment_plan=raw["payment_plan"],
        payment_required_at_booking=bool(raw.get("payment_required_at_booking")),
        payment_method_on_profile=bool(raw.get("payment_method_on_profile")),
        expires_at=raw.get("expires_at"),
    )
