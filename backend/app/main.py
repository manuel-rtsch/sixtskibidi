from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import health, offers
from .config import cors_origins


def create_app() -> FastAPI:
    app = FastAPI(title="SIXTSKIBIDI API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(offers.router)
    return app


app = create_app()
