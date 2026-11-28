"""My Garage: Reservierung nachschlagen und stornieren (GetBooking, CancelBooking).

Mock und echte Variante liefern dieselben Modelle (app/schemas_booking.py).

**Stornieren ist endgültig.** Die echte Variante läuft deshalb wie das Bestätigen nur mit
ALLOW_REAL_BOOKING=1. Sie fragt immer zuerst die Kosten ab und storniert nur zu dem Betrag, dem der
Nutzer zugestimmt hat.

Achtung: Wir haben nie eine echte Reservierung gesehen. Die Form der Antworten von GetBooking und
CancelBooking ist eine Annahme (siehe booking_map.normalize_reservation); sie wird tolerant gelesen.
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any, Callable, Protocol

from ..config import allow_real_booking
from ..mcp.client import McpClient, McpToolError
from ..schemas_booking import (CancelCost, CancelPreview, CancelResult, DriverInfo, ReservationDetails)
from .booking_map import normalize_cancel_preview, normalize_reservation
from .bookings import BookingDisabled, MockBookingService, _stop, _vehicle

log = logging.getLogger("sixtskibidi.booking")

NOT_FOUND_TEXT = "No reservation found for these details"


class ReservationError(Exception):
    """Basis der Fehler von My Garage."""


class ReservationNotFound(ReservationError):
    """Keine Reservierung zu Nummer, Nachname und E-Mail (wir verraten nicht, was davon nicht passt)."""


class CancellationNotPossible(ReservationError):
    """Die Reservierung lässt sich nicht stornieren (zum Beispiel schon storniert)."""


class CancellationCostChanged(ReservationError):
    def __init__(self, cost: CancelCost):
        super().__init__(f"The cancellation cost is now {cost.amount:.2f} {cost.currency}; show it again")
        self.cost = cost


class ReservationService(Protocol):
    def lookup(self, reservation_number: str, last_name: str, email: str) -> ReservationDetails: ...
    def cancel_preview(self, reservation_number: str, last_name: str, email: str) -> CancelPreview: ...
    def cancel(self, reservation_number: str, last_name: str, email: str,
               agreed_amount: float, agreed_currency: str) -> CancelResult: ...


class MockReservationService:
    """Arbeitet auf den Reservierungen, die der Mock-Buchungsablauf erzeugt hat (nichts davon ist echt)."""

    FREE_CANCELLATION_DAYS = 2  # bis zu so vielen Tagen vor der Abholung kostet das Stornieren nichts
    LATE_FEE_PERCENT = 20

    def __init__(self, bookings: MockBookingService):
        self._bookings = bookings

    def _find(self, reservation_number: str, last_name: str, email: str):
        draft = self._bookings.find_by_reservation(reservation_number)
        driver = draft.driver if draft else None
        if (driver is None or driver.last_name.casefold() != last_name.strip().casefold()
                or driver.email.casefold() != email.strip().casefold()):
            raise ReservationNotFound(NOT_FOUND_TEXT)
        return draft

    def _cost(self, draft) -> CancelCost:
        pickup = draft.search.pickup_date if draft.search else None
        early = pickup is None or (pickup - dt.date.today()).days >= self.FREE_CANCELLATION_DAYS
        amount = 0.0 if early else round(self._bookings._total(draft) * self.LATE_FEE_PERCENT / 100, 2)
        return CancelCost(amount=amount, currency=draft.currency)

    def lookup(self, reservation_number: str, last_name: str, email: str) -> ReservationDetails:
        draft = self._find(reservation_number, last_name, email)
        search = draft.search
        return ReservationDetails(
            reservation_number=reservation_number,
            status="cancelled" if draft.cancelled else "confirmed",
            vehicle=_vehicle(draft.car),
            pickup=_stop(search.pickup_location_id if search else None, search.pickup_date if search else None,
                         search.pickup_time if search else None),
            dropoff=_stop((search.return_location_id or search.pickup_location_id) if search else None,
                          search.return_date if search else None, search.return_time if search else None),
            driver=DriverInfo(first_name=draft.driver.first_name, last_name=draft.driver.last_name,
                              email=draft.driver.email, phone_number=draft.driver.phone_number,
                              date_of_birth=draft.driver.date_of_birth.isoformat()),
            total_price=draft.reservation.total_price, currency=draft.currency)

    def cancel_preview(self, reservation_number: str, last_name: str, email: str) -> CancelPreview:
        draft = self._find(reservation_number, last_name, email)
        if draft.cancelled:
            return CancelPreview(reservation_number=reservation_number, can_cancel=False, cancellation_cost=None,
                                 reason="This reservation is already cancelled")
        return CancelPreview(reservation_number=reservation_number, can_cancel=True, cancellation_cost=self._cost(draft))

    def cancel(self, reservation_number: str, last_name: str, email: str,
               agreed_amount: float, agreed_currency: str) -> CancelResult:
        draft = self._find(reservation_number, last_name, email)
        if draft.cancelled:
            raise CancellationNotPossible("This reservation is already cancelled")
        cost = self._cost(draft)
        if abs(agreed_amount - cost.amount) > 0.005 or agreed_currency.upper() != cost.currency:
            raise CancellationCostChanged(cost)
        draft.cancelled = True
        return CancelResult(reservation_number=reservation_number, cancelled=True, cancellation_cost=cost)


class McpReservationService:
    def __init__(self, client: McpClient, language: str = "en",
                 cancel_allowed: Callable[[], bool] = allow_real_booking):
        self._client = client
        self._language = language
        self._cancel_allowed = cancel_allowed

    def _args(self, number: str, last_name: str, email: str, **extra: Any) -> dict[str, Any]:
        return {"reservation_id": number, "last_name": last_name.strip(), "email": email.strip(),
                "language": self._language, **extra}

    def _get(self, number: str, last_name: str, email: str) -> dict[str, Any]:
        try:
            return self._client.call_tool("GetBooking", self._args(number, last_name, email))
        except McpToolError as exc:
            log.info("reservation lookup failed number=%s (%s)", number, exc.text[:200])
            # Sixt: eine gerade bestätigte Reservierung kann bis zu einer Minute lang nicht auffindbar sein.
            raise ReservationNotFound(f"{NOT_FOUND_TEXT}. If you booked just now, wait a minute and try again.") from exc

    def lookup(self, reservation_number: str, last_name: str, email: str) -> ReservationDetails:
        raw = self._get(reservation_number, last_name, email)
        log.info("reservation lookup ok number=%s", reservation_number)
        return normalize_reservation(raw, reservation_number)

    def cancel_preview(self, reservation_number: str, last_name: str, email: str) -> CancelPreview:
        self._get(reservation_number, last_name, email)  # CancelBooking verlangt vorher GetBooking
        try:
            raw = self._client.call_tool("CancelBooking", self._args(reservation_number, last_name, email, confirmed=False))
        except McpToolError as exc:
            raise CancellationNotPossible(exc.text) from exc
        return normalize_cancel_preview(raw, reservation_number)

    def cancel(self, reservation_number: str, last_name: str, email: str,
               agreed_amount: float, agreed_currency: str) -> CancelResult:
        # Allererste Prüfung, vor jedem Aufruf bei Sixt: ohne ausdrückliche Freigabe wird nie storniert.
        if not self._cancel_allowed():
            log.warning("cancel BLOCKED (ALLOW_REAL_BOOKING is not set) number=%s", reservation_number)
            raise BookingDisabled("Real cancellation is disabled; set ALLOW_REAL_BOOKING=1 to cancel for real")
        log.warning("cancel requested number=%s agreed=%.2f %s", reservation_number, agreed_amount, agreed_currency)

        preview = self.cancel_preview(reservation_number, last_name, email)
        if preview.can_cancel is False:
            raise CancellationNotPossible(preview.reason or "This reservation cannot be cancelled")
        cost = preview.cancellation_cost or CancelCost(amount=0.0, currency=agreed_currency.upper())
        if abs(agreed_amount - cost.amount) > 0.005 or agreed_currency.upper() != cost.currency:
            raise CancellationCostChanged(cost)

        log.warning("sending CancelBooking number=%s cost=%.2f %s", reservation_number, cost.amount, cost.currency)
        try:
            self._client.call_tool("CancelBooking", self._args(
                reservation_number, last_name, email, confirmed=True,
                agreed_amount=cost.amount, agreed_currency=cost.currency))
        except McpToolError as exc:
            raise CancellationNotPossible(exc.text) from exc
        log.warning("RESERVATION CANCELLED number=%s cost=%.2f %s", reservation_number, cost.amount, cost.currency)
        return CancelResult(reservation_number=reservation_number, cancelled=True, cancellation_cost=cost)
