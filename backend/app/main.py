import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import bookings, concierge, curate, health, locations, offers, reservations, spin
from .config import cors_origins
from .llm.factory import get_llm
from .logging_setup import setup_logging
from .mcp.client import McpError
from .services.bookings import (AlreadyConfirmed, BookingDisabled, BookingNotFound, BookingNotReady,
                                InvalidChoice, PriceChanged)
from .services.offers import InvalidLocation
from .services.reservations import CancellationCostChanged, CancellationNotPossible, ReservationNotFound


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Beim Start: das Sprachmodell anlegen, damit im Log sofort steht, welche Modelle bereitstehen."""
    if get_llm() is None:
        logging.getLogger("sixtskibidi.llm").info("No language model configured: the concierge uses its rule-based parser (ai: false)")
    yield


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title="SIXTSKIBIDI API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(McpError)
    async def mcp_error_handler(request: Request, exc: McpError) -> JSONResponse:
        # Der Sixt-Server ist schuld, nicht unser Client: 502 Bad Gateway.
        return JSONResponse(status_code=502, content={"detail": f"Sixt MCP error: {exc}"})

    @app.exception_handler(InvalidLocation)
    async def invalid_location_handler(request: Request, exc: InvalidLocation) -> JSONResponse:
        # Eingabefehler (unbekannte ID oder keine Filiale), kein Serverfehler.
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    # Buchungsablauf: Fehler des Nutzers oder des Zustands, kein Serverfehler.
    @app.exception_handler(BookingNotFound)
    async def booking_not_found_handler(request: Request, exc: BookingNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(InvalidChoice)
    async def invalid_choice_handler(request: Request, exc: InvalidChoice) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(AlreadyConfirmed)
    async def already_confirmed_handler(request: Request, exc: AlreadyConfirmed) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(BookingDisabled)
    async def booking_disabled_handler(request: Request, exc: BookingDisabled) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.exception_handler(BookingNotReady)
    async def not_ready_handler(request: Request, exc: BookingNotReady) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc), "missing": exc.missing})

    @app.exception_handler(PriceChanged)
    async def price_changed_handler(request: Request, exc: PriceChanged) -> JSONResponse:
        return JSONResponse(status_code=409, content={
            "detail": str(exc), "total_price": exc.total_price, "currency": exc.currency})

    # My Garage
    @app.exception_handler(ReservationNotFound)
    async def reservation_not_found_handler(request: Request, exc: ReservationNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(CancellationNotPossible)
    async def cancellation_not_possible_handler(request: Request, exc: CancellationNotPossible) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(CancellationCostChanged)
    async def cancellation_cost_changed_handler(request: Request, exc: CancellationCostChanged) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc), "cancellation_cost": exc.cost.model_dump()})

    app.include_router(health.router)
    app.include_router(locations.router)
    app.include_router(offers.router)
    app.include_router(spin.router)
    app.include_router(bookings.router)
    app.include_router(reservations.router)
    app.include_router(concierge.router)
    app.include_router(curate.router)
    return app


app = create_app()
