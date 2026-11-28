from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from ..config import use_mock_mcp
from ..mcp.deps import get_client, pool_cache, selection_cache
from ..schemas import OffersResponse
from ..services.offers import McpOfferService, MockOfferService, OfferService, SearchParams

router = APIRouter(prefix="/api")

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"  # HH:MM


def get_offer_service() -> OfferService:
    if use_mock_mcp():
        return MockOfferService()
    return McpOfferService(get_client(), selection_cache=selection_cache(), pool_cache=pool_cache())


@router.get("/offers", response_model=OffersResponse)
def offers(
    pickup_location_id: str = Query(..., min_length=1, description="location_id aus /api/locations"),
    return_location_id: str | None = Query(None, description="leer = Rückgabe am Abholort"),
    pickup_date: date = Query(...),
    return_date: date = Query(...),
    pickup_time: str | None = Query(None, pattern=TIME_PATTERN, description="HH:MM"),
    return_time: str | None = Query(None, pattern=TIME_PATTERN, description="HH:MM"),
    driver_age: int | None = Query(None, ge=18, le=99),
    service: OfferService = Depends(get_offer_service),
) -> OffersResponse:
    if return_date < pickup_date:
        raise HTTPException(status_code=422, detail="return_date must not be before pickup_date")
    if (return_date == pickup_date and pickup_time and return_time
            and return_time <= pickup_time):  # "HH:MM" lässt sich als Text vergleichen
        raise HTTPException(status_code=422, detail="return_time must be after pickup_time")
    search = SearchParams(pickup_location_id, return_location_id, pickup_date, return_date,
                          pickup_time, return_time, driver_age)
    return OffersResponse(offers=service.get_offers(search))
