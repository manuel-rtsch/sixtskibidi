"""Echte Buchung über den Sixt-MCP (CreateBooking bis ConfirmBooking).

Jede Methode ruft das passende MCP-Tool auf und übersetzt die Antwort mit booking_map.py in unseren
Vertrag (app/schemas_booking.py). Bis einschließlich der Zusammenfassung entstehen nur Entwürfe, die
Sixt nach etwa 60 Minuten von selbst verwirft.

**Bestätigen (ConfirmBooking) ist eine echte, endgültige Reservierung.** Es ist deshalb standardmäßig
gesperrt und läuft nur mit ALLOW_REAL_BOOKING=1. Vorher prüfen wir selbst, ob alles passt (Fahrer
vollständig, Preis wie gezeigt, Bedingungen gültig), und rufen ConfirmBooking erst dann auf.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

from ..config import allow_real_booking
from ..mcp.client import McpClient, McpError, McpToolError
from ..schemas_booking import (AddOnsResponse, BookingDraft, BookingSummary, DriverDetails,
                               MileagePlansResponse, ProtectionResponse, Reservation, SearchContext,
                               Totals)
from .booking_map import (map_driver_fields, normalize_addons, normalize_mileage_plans,
                          normalize_packages, normalize_summary, normalize_totals, normalize_vehicle)
from .bookings import (NO_PROTECTION_ID, BookingDisabled, BookingNotFound, BookingNotReady,
                       InvalidChoice, PriceChanged, check_consents)

# Unter diesen Namen kann ConfirmBooking die Reservierungsnummer zurückgeben. Die Antwort haben wir
# noch nie gesehen (wir bestätigen nie zum Testen), deshalb sind mehrere Namen erlaubt.
RESERVATION_KEYS = ("reservation_number", "reservation_id", "reservation_no", "reservation")

log = logging.getLogger("sixtskibidi.booking")


def _translate(error: McpToolError) -> Exception:
    """Meldung eines Tools in einen Fehler unseres Ablaufs (echte Texte, siehe tests/test_bookings_mcp.py)."""
    text = error.text.lower()
    if "unknown booking_id" in text or "expired" in text:
        return BookingNotFound(f"{error.text} (drafts expire after about 60 minutes)")
    return InvalidChoice(error.text)


class McpBookingService:
    def __init__(self, client: McpClient, language: str = "en",
                 confirm_allowed: Callable[[], bool] = allow_real_booking):
        self._client = client
        self._language = language
        self._confirm_allowed = confirm_allowed
        # Der Server nennt die fehlenden Fahrerfelder nicht in jeder Antwort; wir merken uns den letzten Stand.
        self._missing: dict[str, list[str]] = {}
        self._currency: dict[str, str] = {}

    # --- Hilfen ---

    def _call(self, tool: str, booking_id: str | None = None, **arguments: Any) -> dict[str, Any]:
        args = {"language": self._language, **arguments}
        if booking_id is not None:
            args["booking_id"] = booking_id
            if booking_id in self._currency:
                args["currency"] = self._currency[booking_id]  # Preise in derselben Währung halten
        try:
            return self._client.call_tool(tool, args)
        except McpToolError as exc:
            raise _translate(exc) from exc

    def _totals(self, raw: dict[str, Any], booking_id: str) -> Totals:
        totals = normalize_totals(raw)
        if "missing_driver_fields" in raw:
            self._missing[booking_id] = totals.missing_driver_fields
        else:
            totals.missing_driver_fields = self._missing.get(booking_id, [])
        self._currency[booking_id] = totals.currency
        return totals

    # --- Ablauf ---

    def create(self, offer_matrix_id: str, offer_id: str, currency: str | None,
               search: SearchContext | None) -> BookingDraft:
        # `search` brauchen wir nicht: der Server kennt die Suche über die offer_matrix_id.
        raw = self._call("CreateBooking", offer_matrix_id=offer_matrix_id, offer_id=offer_id, currency=currency)
        booking_id = raw["booking_id"]
        return BookingDraft(booking_id=booking_id, vehicle=normalize_vehicle(raw["vehicle"]),
                            **self._totals(raw, booking_id).model_dump())

    def mileage_plans(self, booking_id: str) -> MileagePlansResponse:
        raw = self._call("GetMileagePlans", booking_id)
        plans = normalize_mileage_plans(raw["mileage_plans"])
        return MileagePlansResponse(plans=plans, auto_selected=bool(raw.get("auto_selected", len(plans) == 1)),
                                    **self._totals(raw, booking_id).model_dump())

    def choose_mileage(self, booking_id: str, plan_number: str) -> Totals:
        return self._totals(self._call("ConfigureMileagePlan", booking_id, plan_number=plan_number), booking_id)

    def protection_packages(self, booking_id: str) -> ProtectionResponse:
        raw = self._call("GetProtectionPackages", booking_id)
        return ProtectionResponse(packages=normalize_packages(raw["packages"]),
                                  **self._totals(raw, booking_id).model_dump())

    def choose_protection(self, booking_id: str, package_id: str | None) -> Totals:
        # Bei Sixt heißt "kein Schutz" ein eigenes Paket.
        raw = self._call("ConfigureAddOns", booking_id, packages=[package_id or NO_PROTECTION_ID])
        return self._totals(raw, booking_id)

    def addons(self, booking_id: str) -> AddOnsResponse:
        raw = self._call("GetAddOns", booking_id)
        return AddOnsResponse(addons=normalize_addons(raw["addons"]), **self._totals(raw, booking_id).model_dump())

    def choose_addons(self, booking_id: str, items: dict[str, int]) -> Totals:
        # Sixt prüft max_quantity nicht (zwei GPS-Geräte wurden akzeptiert), also prüfen wir es selbst.
        limits = {a["charge_code"]: a.get("max_quantity") for a in self._call("GetAddOns", booking_id)["addons"]}
        for code, quantity in items.items():
            limit = limits.get(code)
            if limit is not None and quantity > limit:
                raise InvalidChoice(f"At most {limit} of {code!r} allowed")
        options = [{"charge_code": code, "quantity": quantity} for code, quantity in items.items()]
        return self._totals(self._call("ConfigureAddOns", booking_id, product_options=options), booking_id)

    def set_driver(self, booking_id: str, driver: DriverDetails) -> Totals:
        raw = self._call("ConfigureDriver", booking_id, **driver.model_dump(mode="json", exclude_none=True))
        return self._totals(raw, booking_id)

    def summary(self, booking_id: str) -> BookingSummary:
        summary = normalize_summary(self._call("GetBookingSummary", booking_id))
        self._missing[booking_id] = summary.missing_driver_fields
        return summary

    def confirm(self, booking_id: str, agreed_total_price: float, consent_ids: list[str]) -> Reservation:
        # Allererste Prüfung, vor jedem Aufruf bei Sixt: ohne ausdrückliche Freigabe wird nie bestätigt.
        if not self._confirm_allowed():
            log.warning("confirm BLOCKED (ALLOW_REAL_BOOKING is not set) booking=%s", booking_id)
            raise BookingDisabled("Real booking is disabled; set ALLOW_REAL_BOOKING=1 to confirm for real")
        log.warning("confirm requested booking=%s agreed_total=%.2f", booking_id, agreed_total_price)

        summary = self.summary(booking_id)
        if summary.missing_driver_fields:
            raise BookingNotReady([f"driver.{name}" for name in summary.missing_driver_fields])
        if abs(agreed_total_price - summary.total_price) > 0.005:
            raise PriceChanged(summary.total_price, summary.currency)
        check_consents(summary.terms, consent_ids)

        log.warning("sending ConfirmBooking booking=%s total=%.2f %s", booking_id, summary.total_price, summary.currency)
        raw = self._call("ConfirmBooking", booking_id, confirmed=True,
                         agreed_total_price=f"{summary.total_price:.2f} {summary.currency}",
                         consent_ids=consent_ids or None)
        number = next((str(raw[key]) for key in RESERVATION_KEYS if raw.get(key)), None)
        if number is None:
            # Sixt hat womöglich trotzdem gebucht: die Antwort mitgeben, damit man nachsehen kann.
            log.error("ConfirmBooking answered without a reservation number booking=%s answer=%s", booking_id, str(raw)[:300])
            raise McpError(f"ConfirmBooking returned no reservation number: {str(raw)[:300]}")
        log.warning("REAL RESERVATION CREATED number=%s booking=%s total=%.2f %s",
                    number, booking_id, summary.total_price, summary.currency)
        return Reservation(reservation_number=number, total_price=summary.total_price, currency=summary.currency)
