from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..config import use_mock_mcp
from ..mcp.deps import get_client, suggestion_cache
from ..schemas import LocationsResponse
from ..services.locations import LocationService, McpLocationService, MockLocationService

router = APIRouter(prefix="/api")


def get_location_service() -> LocationService:
    if use_mock_mcp():
        return MockLocationService()
    return McpLocationService(get_client(), cache=suggestion_cache())


@router.get("/locations", response_model=LocationsResponse)
def locations(
    query: str = Query(..., min_length=2, description="Suchtext, z. B. 'Munich'"),
    purpose: int | None = Query(None, ge=1, le=2, description="1 = Abholung, 2 = Rückgabe"),
    service: LocationService = Depends(get_location_service),
) -> LocationsResponse:
    return LocationsResponse(locations=service.suggest(query, purpose))
