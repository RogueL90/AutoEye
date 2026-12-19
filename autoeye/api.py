"""AutoEye owner API: one FastAPI app under /ae/v1 on 127.0.0.1:8100.

    python -m uvicorn autoeye.api:app --host 127.0.0.1 --port 8100 --workers 1
"""

import asyncio
from contextlib import asynccontextmanager
import importlib
import logging

from fastapi import APIRouter, FastAPI, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, config
from .core import auth, errors
from .core.errors import ApiError, feature_pending, not_found
from .core.middleware import Idempotency, RequestContext

PREFIX = "/ae/v1"
log = logging.getLogger("autoeye.api")

# First path segment → owning domain, for typed 503s before a domain router lands.
PENDING_SEGMENTS = {
    "cameras": "Parking", "parking": "Parking", "watches": "Parking", "incidents": "Parking",
    "vehicles": "Recovery", "cases": "Recovery", "invites": "Recovery", "drop": "Recovery",
    "sightings": "Recovery", "exports": "Recovery",
}


def _domain_router(name: str) -> APIRouter | None:
    try:
        module = importlib.import_module(f"autoeye.{name}.routes")
    except ImportError as err:
        log.warning("autoeye.%s.routes unavailable: %s", name, err)
        return None
    return getattr(module, "router", None)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Run the car watch checker beside the API (off with AE_CARWATCH_ENABLED=false)."""
    stop, task = asyncio.Event(), None
    if config.get_bool("AE_CARWATCH_ENABLED", True):
        from .platform import carwatch

        task = asyncio.create_task(carwatch.run(stop))
    try:
        yield
    finally:
        stop.set()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)


def create_app() -> FastAPI:
    config.load_env()
    app = FastAPI(title="AutoEye", version=__version__, openapi_url=f"{PREFIX}/openapi.json",
                  docs_url=f"{PREFIX}/docs", redoc_url=None, lifespan=_lifespan)
    errors.install(app)

    from .platform.routes import router as platform_router
    from .platform.carwatch_routes import router as carwatch_router
    from .platform.escalation_routes import router as escalation_router
    from .platform.marketplace_routes import router as marketplace_router

    app.include_router(platform_router, prefix=PREFIX)
    app.include_router(carwatch_router, prefix=PREFIX)
    app.include_router(escalation_router, prefix=PREFIX)
    app.include_router(marketplace_router, prefix=PREFIX)
    try:
        from .platform.asi_routes import router as asi_router

        app.include_router(asi_router, prefix=PREFIX)
    except ImportError:
        pass
    for name in ("parking", "recovery"):
        router = _domain_router(name)
        if router is not None:
            app.include_router(router, prefix=PREFIX)

    @app.api_route(PREFIX + "/{rest:path}", methods=["GET", "POST", "PATCH", "DELETE", "PUT"],
                   include_in_schema=False)
    async def _unmatched(rest: str, request: Request):
        domain = PENDING_SEGMENTS.get(rest.split("/", 1)[0])
        if domain:
            raise feature_pending(f"{domain} endpoint /{rest.split('/', 1)[0]}")
        raise not_found("Unknown AutoEye route")

    app.add_middleware(Idempotency, prefix=PREFIX)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=auth.allowed_hosts())
    app.add_middleware(RequestContext)
    return app


app = create_app()

__all__ = ["app", "create_app", "ApiError"]
