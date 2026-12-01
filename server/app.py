"""Fábrica da aplicação FastAPI (API REST)."""

from __future__ import annotations

from fastapi import FastAPI

from server.api.routes import router
from shared.constants import APP_NAME, APP_VERSION


def create_api_app() -> FastAPI:
    app = FastAPI(
        title=f"{APP_NAME} API",
        version=APP_VERSION,
        docs_url=None,  # sem documentação interativa exposta na rede
        redoc_url=None,
        openapi_url=None,
    )
    app.include_router(router)
    return app
