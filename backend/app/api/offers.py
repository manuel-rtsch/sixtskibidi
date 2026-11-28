from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from ..config import use_mock_mcp
from ..mcp.deps import get_client, pool_cache, selection_cache
from ..schemas import TIME_PATTERN, OffersResponse
from ..services.offers import (McpOfferService, MockOfferService, OfferFilters, OfferService,
                               SearchParams)
from .validation import check_period

router = APIRouter(prefix="/api")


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
    transmission: Literal["automatic", "manual"] | None = Query(None, description="Filter: Getriebe"),
    electric_only: bool = Query(False, description="Filter: nur Elektroautos"),
    min_passengers: int | None = Query(None, ge=1, le=12, description="Filter: mindestens so viele Plätze"),
    min_bags: int | None = Query(None, ge=0, le=10, description="Filter: mindestens so viel Gepäck"),
    page: int = Query(1, ge=1, description="Seite, 8 Angebote pro Seite, aufsteigend nach Preis"),
    offer_matrix_id: str | None = Query(None, description="aus der ersten Seite, nötig für page > 1"),
    service: OfferService = Depends(get_offer_service),
) -> OffersResponse:
    check_period(pickup_date, return_date, pickup_time, return_time)
    if page > 1 and not offer_matrix_id:
        raise HTTPException(status_code=422, detail="offer_matrix_id is required for page > 1")
    search = SearchParams(pickup_location_id, return_location_id, pickup_date, return_date,
                          pickup_time, return_time, driver_age)
    filters = OfferFilters(transmission, electric_only, min_passengers, min_bags)
    result = service.get_page(search, filters, page, offer_matrix_id)
    return OffersResponse(offers=result.cars, page=result.page, total_pages=result.total_pages,
                          total_offers=result.total_offers, offer_matrix_id=result.offer_matrix_id)
