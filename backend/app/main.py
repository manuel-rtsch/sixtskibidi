from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import health, locations, offers
from .config import cors_origins
from .mcp.client import McpError
from .services.offers import LocationNotSelectable


def create_app() -> FastAPI:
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

    @app.exception_handler(LocationNotSelectable)
    async def not_selectable_handler(request: Request, exc: LocationNotSelectable) -> JSONResponse:
        # Kein Serverfehler: der Nutzer hat einen Ort gewählt, der keine Filiale ist.
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    app.include_router(health.router)
    app.include_router(locations.router)
    app.include_router(offers.router)
    return app


app = create_app()
