from __future__ import annotations

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException

from ..config import allow_spin_seed
from ..game.bodies import body_for, sprite_path
from ..game.rarity import (WEIGHTS, SpinResult, spin, spin_slot, win_chance_percent,
                           win_share_percent)
from ..schemas import ReelResult, SlotResponse, SpinRequest, SpinResponse
from ..services.offers import OfferPool, OfferService, SearchParams
from .offers import get_offer_service
from .validation import check_period

router = APIRouter(prefix="/api")
log = logging.getLogger("sixtskibidi.game")


def _search_label(request: SpinRequest) -> str:
    return f"{request.pickup_location_id} {request.pickup_date}..{request.return_date}"


def _resolve_seed(requested: int | None) -> int:
    if requested is None:
        return secrets.randbits(32)  # vom Server gewürfelt, der Client hat keinen Einfluss
    if not allow_spin_seed():
        raise HTTPException(status_code=403, detail="Choosing the seed is not allowed (ALLOW_SPIN_SEED)")
    return requested


def _prepare(request: SpinRequest, service: OfferService) -> tuple[int, OfferPool]:
    """Gemeinsamer Anfang beider Endpunkte: Eingabe prüfen, Seed festlegen, Pool holen."""
    check_period(request.pickup_date, request.return_date, request.pickup_time, request.return_time)
    seed = _resolve_seed(request.seed)
    search = SearchParams(request.pickup_location_id, request.return_location_id,
                          request.pickup_date, request.return_date,
                          request.pickup_time, request.return_time, request.driver_age)
    pool = service.get_pool(search)  # bei wiederholten Spins aus dem Cache
    if not pool.cars:
        raise HTTPException(status_code=404, detail="No offers available for this search")
    return seed, pool


def _reel(result: SpinResult) -> ReelResult:
    body = body_for(result.car.group_type)
    return ReelResult(rarity=result.rarity.value, car=result.car, body=body.value,
                      sprite=sprite_path(body, result.rarity))


def _odds() -> dict[str, int]:
    return {rarity.value: weight for rarity, weight in WEIGHTS.items()}


@router.post("/spin", response_model=SpinResponse)
def spin_endpoint(request: SpinRequest, service: OfferService = Depends(get_offer_service)) -> SpinResponse:
    """Ein einzelner Spin: zieht ein Auto aus dem Angebotspool der Suche."""
    seed, pool = _prepare(request, service)
    result = spin(pool.cars, seed)
    log.info("spin seed=%s search=%s pool=%d rarity=%s car=%r", seed, _search_label(request), len(pool.cars),
             result.rarity.value, result.car.title)
    reel = _reel(result)
    return SpinResponse(**reel.model_dump(), seed=seed, offer_matrix_id=pool.offer_matrix_id,
                        odds=_odds())


@router.post("/slot", response_model=SlotResponse)
def slot_endpoint(request: SpinRequest, service: OfferService = Depends(get_offer_service)) -> SlotResponse:
    """Eine Runde an der Slot-Machine mit drei Walzen. Der Server entscheidet über den Gewinn."""
    seed, pool = _prepare(request, service)
    result = spin_slot(pool.cars, seed)
    # Eine Zeile pro gewürfelter Runde: so lässt sich später genau nachvollziehen, was die Seite bekam.
    log.info("slot seed=%s search=%s pool=%d reels=[%s] won=%s prize=%r", seed, _search_label(request),
             len(pool.cars), " | ".join(f"{r.rarity.value}:{r.car.title}" for r in result.reels), result.won,
             result.prize.car.title if result.prize else None)
    return SlotResponse(
        reels=[_reel(r) for r in result.reels],
        won=result.won,
        prize=_reel(result.prize) if result.prize else None,
        seed=seed,
        offer_matrix_id=pool.offer_matrix_id,
        odds=_odds(),
        win_chance=round(win_chance_percent(), 1),
        win_share={rarity.value: round(share, 1) for rarity, share in win_share_percent().items()},
    )
