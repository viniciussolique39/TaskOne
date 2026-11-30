from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.api.health import router
from server.startup import lifespan
from server.web.router import router as portal_router

VERSION = "0.1.0"

app = FastAPI(
    title="TaskOne",
    version=VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(router, prefix="/api/v1")
app.include_router(portal_router)
app.mount(
    "/portal/assets",
    StaticFiles(directory=Path(__file__).parent / "web" / "assets"),
    name="portal-assets",
)
