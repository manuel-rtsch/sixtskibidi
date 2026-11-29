from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from ..llm.client import LLMClient, LLMUnavailable
from ..llm.factory import get_llm
from ..schemas_concierge import ConciergeRequest, ConciergeResponse, TicketRequest
from ..services.concierge import interpret
from ..services.locations import LocationService
from ..services.ticket import TicketUnreadable, ticket_search
from .locations import get_location_service

router = APIRouter(prefix="/api")
log = logging.getLogger("sixtskibidi.concierge")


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


@router.post("/concierge/ticket", response_model=ConciergeResponse)
def concierge_ticket(request: TicketRequest, locations: LocationService = Depends(get_location_service),
                     llm: LLMClient | None = Depends(get_llm_client)) -> ConciergeResponse:
    """Ein Flugticket als Bild lesen und daraus eine Suche mit passender Abholzeit machen.

    Das Modell liest nur Felder aus dem Bild. Puffer, Abholzeit und Suche rechnet der Code, und jedes Feld wird geprüft.
    Das Bild wird weder gespeichert noch protokolliert. Ohne Modell mit Bildverständnis gibt es 503.
    """
    if llm is None:
        raise HTTPException(status_code=503, detail="Reading a ticket needs the AI model, which is not available right now. "
                                                    "Describe your trip in a sentence instead.")
    try:
        return ticket_search(llm, request, locations)
    except LLMUnavailable as exc:
        log.warning("ticket: no usable model (%s)", exc)
        raise HTTPException(status_code=503, detail="The AI model that reads pictures is not available right now. "
                                                    "Describe your trip in a sentence instead.") from exc
    except TicketUnreadable as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
