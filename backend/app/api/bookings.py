from __future__ import annotations

import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException

from ..config import use_mock_mcp
from ..game.discount import GameBonus, InvalidProof, verify
from ..mcp.deps import get_client
from ..schemas_booking import (AddOnsChoice, AddOnsResponse, BookingDraft, BookingSummary, GameBonusLine,
                               ConfirmRequest, CreateBookingRequest, DriverDetails, MileageChoice,
                               MileagePlansResponse, ProtectionChoice, ProtectionResponse,
                               Reservation, Totals)
from ..services.bookings import BookingService, MockBookingService
from ..services.bookings_mcp import McpBookingService

router = APIRouter(prefix="/api/bookings")
log = logging.getLogger("sixtskibidi.booking")


# Spielboni der offenen Entwürfe (booking_id -> Bonus). Im Speicher: ein Bonus lebt höchstens so lange wie der Entwurf.
_bonuses: dict[str, GameBonus] = {}


@lru_cache(maxsize=1)
def _mock_service() -> MockBookingService:
    """Ein einziger Mock für die ganze App, denn er hält den Zustand der Entwürfe."""
    return MockBookingService()


@lru_cache(maxsize=1)
def _real_service() -> McpBookingService:
    """Ein einziger Service für die ganze App, denn er merkt sich Währung und fehlende Fahrerfelder."""
    return McpBookingService(get_client())


def get_booking_service() -> BookingService:
    return _mock_service() if use_mock_mcp() else _real_service()


@router.post("", response_model=BookingDraft, status_code=201)
def create_booking(request: CreateBookingRequest, service: BookingService = Depends(get_booking_service)):
    """Legt einen Buchungsentwurf zu einem gewählten Angebot an. Bestätigt wird hier nichts."""
    bonus = None
    if request.game_proof:  # zuerst prüfen: ein gefälschter Nachweis legt keinen Entwurf an
        try:
            bonus = verify(request.game_proof, request.offer_id)
        except InvalidProof as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    draft = service.create(request.offer_matrix_id, request.offer_id, request.currency, request.search)
    if bonus:
        _bonuses[draft.booking_id] = bonus
        log.info("game bonus attached booking=%s rarity=%s percent=%d", draft.booking_id, bonus.rarity, bonus.percent)
    log.info("draft created booking=%s offer=%s car=%r total=%.2f %s", draft.booking_id, request.offer_id,
             draft.vehicle.title, draft.total_price, draft.currency)
    return draft


@router.get("/{booking_id}/mileage-plans", response_model=MileagePlansResponse)
def mileage_plans(booking_id: str, service: BookingService = Depends(get_booking_service)):
    return service.mileage_plans(booking_id)


@router.put("/{booking_id}/mileage-plan", response_model=Totals)
def choose_mileage(booking_id: str, choice: MileageChoice, service: BookingService = Depends(get_booking_service)):
    return service.choose_mileage(booking_id, choice.plan_number)


@router.get("/{booking_id}/protection", response_model=ProtectionResponse)
def protection(booking_id: str, service: BookingService = Depends(get_booking_service)):
    return service.protection_packages(booking_id)


@router.put("/{booking_id}/protection", response_model=Totals)
def choose_protection(booking_id: str, choice: ProtectionChoice, service: BookingService = Depends(get_booking_service)):
    return service.choose_protection(booking_id, choice.package_id)


@router.get("/{booking_id}/addons", response_model=AddOnsResponse)
def addons(booking_id: str, service: BookingService = Depends(get_booking_service)):
    return service.addons(booking_id)


@router.put("/{booking_id}/addons", response_model=Totals)
def choose_addons(booking_id: str, choice: AddOnsChoice, service: BookingService = Depends(get_booking_service)):
    return service.choose_addons(booking_id, {item.charge_code: item.quantity for item in choice.items})


@router.put("/{booking_id}/driver", response_model=Totals)
def set_driver(booking_id: str, driver: DriverDetails, service: BookingService = Depends(get_booking_service)):
    return service.set_driver(booking_id, driver)


@router.get("/{booking_id}/summary", response_model=BookingSummary)
def summary(booking_id: str, service: BookingService = Depends(get_booking_service)):
    """Zusammenfassung mit Preis und Bedingungen. Immer zeigen, bevor bestätigt wird."""
    result = service.summary(booking_id)
    bonus = _bonuses.get(booking_id)
    if bonus and bonus.currency == result.currency:
        # Der Bonus wird nur angezeigt: total_price bleibt der Preis von Sixt (nur der ist verbindlich).
        amount = min(bonus.amount, result.total_price)
        result.game_bonus = GameBonusLine(amount=amount, currency=bonus.currency, percent=bonus.percent,
                                          total_after_bonus=round(result.total_price - amount, 2))
    return result


@router.post("/{booking_id}/confirm", response_model=Reservation)
def confirm(booking_id: str, request: ConfirmRequest, service: BookingService = Depends(get_booking_service)):
    """Bestätigt die Buchung. Endgültig. Nur nach ausdrücklichem Ja des Nutzers aufrufen."""
    reservation = service.confirm(booking_id, request.agreed_total_price, request.consent_ids)
    log.info("confirmed booking=%s reservation=%s total=%.2f %s", booking_id, reservation.reservation_number,
             reservation.total_price, reservation.currency)
    return reservation
