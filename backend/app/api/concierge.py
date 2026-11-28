from __future__ import annotations

from fastapi import APIRouter, Depends

from ..llm.client import LLMClient
from ..llm.factory import get_llm
from ..schemas_concierge import ConciergeRequest, ConciergeResponse
from ..services.concierge import interpret
from ..services.locations import LocationService
from .locations import get_location_service

router = APIRouter(prefix="/api")


def get_llm_client() -> LLMClient | None:
    return get_llm()


@router.post("/concierge", response_model=ConciergeResponse)
def concierge(request: ConciergeRequest, locations: LocationService = Depends(get_location_service),
              llm: LLMClient | None = Depends(get_llm_client)) -> ConciergeResponse:
    """Aus einem Satz eine Suche machen ("Freitag vier Leute, München Flughafen, bis Sonntag, elektrisch").

    Das Ergebnis ist eine geprüfte Suche für GET /api/offers. Das Modell sagt nur, was gesucht wird, nie
    etwas über Preise oder Rabatte. Ohne Modell antwortet eine Regel-Auswertung (`ai: false`).
    """
    return interpret(request.text, request.previous, llm, locations)
