"""My Garage: Reservierung nachschlagen und stornieren.

Alles als POST mit Body: Nachname und E-Mail gehören nicht in eine URL (und damit in Server-Logs).
"""
from __future__ import annotations

import logging
from functools import lru_cache

from fastapi import APIRouter, Depends

from ..config import use_mock_mcp
from ..mcp.deps import get_client
from ..schemas_booking import (CancelPreview, CancelRequest, CancelResult, ReservationDetails,
                               ReservationLookup)
from ..services.reservations import McpReservationService, MockReservationService, ReservationService
from .bookings import _mock_service

router = APIRouter(prefix="/api/reservations")
log = logging.getLogger("sixtskibidi.booking")


@lru_cache(maxsize=1)
def _mock_reservations() -> MockReservationService:
    """Arbeitet auf demselben Mock-Speicher wie der Buchungsablauf: eine dort bestätigte Reservierung ist hier da."""
    return MockReservationService(_mock_service())


@lru_cache(maxsize=1)
def _real_reservations() -> McpReservationService:
    return McpReservationService(get_client())


def get_reservation_service() -> ReservationService:
    return _mock_reservations() if use_mock_mcp() else _real_reservations()


@router.post("/lookup", response_model=ReservationDetails)
def lookup(request: ReservationLookup, service: ReservationService = Depends(get_reservation_service)):
    """Details einer Reservierung. Nummer, Nachname und E-Mail müssen genau stimmen."""
    return service.lookup(request.reservation_number, request.last_name, request.email)


@router.post("/cancel-preview", response_model=CancelPreview)
def cancel_preview(request: ReservationLookup, service: ReservationService = Depends(get_reservation_service)):
    """Ob sich die Reservierung stornieren lässt und was es kostet. Storniert noch nichts."""
    return service.cancel_preview(request.reservation_number, request.last_name, request.email)


@router.post("/cancel", response_model=CancelResult)
def cancel(request: CancelRequest, service: ReservationService = Depends(get_reservation_service)):
    """Storniert die Reservierung. Endgültig. Nur nach ausdrücklichem Ja zu den Kosten aus cancel-preview."""
    result = service.cancel(request.reservation_number, request.last_name, request.email,
                            request.agreed_amount, request.agreed_currency)
    log.info("cancelled number=%s", result.reservation_number)
    return result
