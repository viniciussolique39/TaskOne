from fastapi import FastAPI

from server.api.health import router

VERSION = "0.1.0"

app = FastAPI(
    title="TaskOne",
    version=VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(router, prefix="/api/v1")
