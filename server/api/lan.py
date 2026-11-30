from fastapi import FastAPI

from server.api.health import router
from server.startup import lifespan

# Esta aplicação recebe somente as rotas destinadas ao app Android.
app = FastAPI(
    title="TaskOne API local",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    redirect_slashes=False,
)
app.include_router(router, prefix="/api/v1")
