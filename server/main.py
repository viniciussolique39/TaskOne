from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from server.api import account, items, settings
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
app.include_router(account.router, prefix="/api/v1")
app.include_router(items.router, prefix="/api/v1")
app.include_router(settings.router, prefix="/api/v1")
app.include_router(portal_router)
app.mount(
    "/portal/assets",
    StaticFiles(directory=Path(__file__).parent / "web" / "assets"),
    name="portal-assets",
)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def validate_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and origin:
        if origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return JSONResponse({"detail": "Origem não autorizada."}, status_code=403)
    return await call_next(request)
