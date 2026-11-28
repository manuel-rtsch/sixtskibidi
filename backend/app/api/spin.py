from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException

from ..config import allow_spin_seed
from ..game.bodies import body_for, sprite_path
from ..game.rarity import WEIGHTS, spin
from ..schemas import SpinRequest, SpinResponse
from ..services.offers import OfferService, SearchParams
from .offers import get_offer_service
from .validation import check_period

router = APIRouter(prefix="/api")


def _resolve_seed(requested: int | None) -> int:
    if requested is None:
        return secrets.randbits(32)  # vom Server gewürfelt, der Client hat keinen Einfluss
    if not allow_spin_seed():
        raise HTTPException(status_code=403, detail="Choosing the seed is not allowed (ALLOW_SPIN_SEED)")
    return requested


@router.post("/spin", response_model=SpinResponse)
def spin_endpoint(request: SpinRequest, service: OfferService = Depends(get_offer_service)) -> SpinResponse:
    """Ein Spin der Slot-Machine: zieht ein Auto aus dem Angebotspool der Suche."""
    check_period(request.pickup_date, request.return_date, request.pickup_time, request.return_time)
    seed = _resolve_seed(request.seed)
    search = SearchParams(request.pickup_location_id, request.return_location_id,
                          request.pickup_date, request.return_date,
                          request.pickup_time, request.return_time, request.driver_age)
    pool = service.get_pool(search)  # bei wiederholten Spins aus dem Cache
    if not pool.cars:
        raise HTTPException(status_code=404, detail="No offers available for this search")

    result = spin(pool.cars, seed)
    body = body_for(result.car.group_type)
    return SpinResponse(
        rarity=result.rarity.value,
        car=result.car,
        body=body.value,
        sprite=sprite_path(body, result.rarity),
        seed=seed,
        offer_matrix_id=pool.offer_matrix_id,
        odds={rarity.value: weight for rarity, weight in WEIGHTS.items()},
    )
