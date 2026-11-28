from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import bookings, health, locations, offers, reservations, spin
from .config import cors_origins, web_dist
from .logging_setup import setup_logging
from .mcp.client import McpError
from .services.bookings import (AlreadyConfirmed, BookingDisabled, BookingNotFound, BookingNotReady,
                                InvalidChoice, PriceChanged)
from .services.offers import InvalidLocation
from .services.reservations import CancellationCostChanged, CancellationNotPossible, ReservationNotFound


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(title="SIXTSKIBIDI API")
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

    mount_frontend(app)
    return app


def mount_frontend(app: FastAPI) -> None:
    """Liefert das gebaute Frontend (apps/web/dist) unter denselben Origin aus wie die API.

    Gebaut wird mit `npm run build` im Repo-Root. Fehlt `dist`, läuft der Server wie
    bisher nur mit der API; dann startet das Frontend separat mit `npm run dev`.
    """
    dist = web_dist()
    if dist is None:
        return

    # Gehashte Bundles und Bilder. Der Mount gewinnt gegen den SPA-Fallback unten.
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False, response_model=None)
    async def spa(path: str) -> FileResponse | JSONResponse:
        # /api/... ist die API: ein unbekannter Pfad bleibt ein 404 statt der index.html.
        if path == "api" or path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})

        target = (dist / path).resolve()
        if path and target.is_file() and target.is_relative_to(dist):
            return FileResponse(target)

        # Client-seitiges Routing: jeder andere Pfad bekommt die SPA-Einstiegsseite.
        return FileResponse(dist / "index.html", media_type="text/html")


app = create_app()
