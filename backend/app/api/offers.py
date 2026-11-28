from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from ..config import use_mock_mcp
from ..schemas import OffersResponse
from ..services.offers import MockOfferService, OfferService

router = APIRouter(prefix="/api")


def get_offer_service() -> OfferService:
    """Hier später McpOfferService einhängen, wenn USE_MOCK_MCP=0."""
    if use_mock_mcp():
        return MockOfferService()
    raise HTTPException(status_code=501, detail="Real MCP service not implemented yet")


@router.get("/offers", response_model=OffersResponse)
def offers(
    pickup: str = Query(..., min_length=1, description="Abholort, z. B. 'Munich Flughafen'"),
    return_location: str = Query(..., min_length=1),
    pickup_date: date = Query(...),
    return_date: date = Query(...),
    service: OfferService = Depends(get_offer_service),
) -> OffersResponse:
    if return_date < pickup_date:
        raise HTTPException(status_code=422, detail="return_date must not be before pickup_date")
    return OffersResponse(offers=service.get_offers(pickup, return_location, pickup_date, return_date))
