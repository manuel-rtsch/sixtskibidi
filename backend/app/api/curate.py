from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from ..llm.client import LLMClient, LLMUnavailable
from ..schemas_concierge import CurateRequest, CurateResponse
from ..services.curator import curate
from ..services.offers import OfferFilters, OfferService, SearchParams, _matches
from .concierge import get_llm_client
from .offers import get_offer_service
from .validation import check_period

router = APIRouter(prefix="/api")
log = logging.getLogger("sixtskibidi.concierge")


@router.post("/curate", response_model=CurateResponse)
def curate_endpoint(request: CurateRequest, service: OfferService = Depends(get_offer_service),
                    llm: LLMClient | None = Depends(get_llm_client)) -> CurateResponse:
    """Die passendsten Autos der Suche nach den Wünschen des Spielers, mit je einem Satz Begründung.

    Das Modell wählt nur aus den echten Angeboten dieser Suche aus (der Code prüft Ids und Begründung) und sieht keine Preise.
    Ohne Modell gibt es 503: eine Auswahl nach Wünschen lässt sich nicht mit Regeln nachbauen.
    """
    if llm is None:
        raise HTTPException(status_code=503, detail="The AI picks need the AI model, which is not available right now. "
                                                    "Use the filters or the list instead.")
    check_period(request.pickup_date, request.return_date, request.pickup_time, request.return_time)
    search = SearchParams(request.pickup_location_id, request.return_location_id, request.pickup_date, request.return_date,
                          request.pickup_time, request.return_time)
    pool = service.get_pool(search)
    filters = OfferFilters(request.transmission, request.electric_only, request.min_passengers, request.min_bags)
    cars = [car for car in pool.cars if _matches(car, filters)]
    if not cars:
        raise HTTPException(status_code=404, detail="No offers match these filters")
    try:
        picks = curate(llm, cars, request.wish)
    except LLMUnavailable as exc:
        log.warning("curator: no usable model (%s)", exc)
        raise HTTPException(status_code=503, detail="The AI model is not available right now. Use the filters or the list "
                                                    "instead.") from exc
    model = getattr(llm, "model_used", None) or getattr(llm, "model", None)
    return CurateResponse(ai=True, model=model, picks=picks, offer_matrix_id=pool.offer_matrix_id)
