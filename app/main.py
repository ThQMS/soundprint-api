from __future__ import annotations

import re
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import redis.asyncio as aioredis
import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.api.routes import health, history, identify, stats
from app.core.config import settings
from app.core.exceptions import AppBaseError, RateLimitExceededError
from app.core.logging import get_logger, setup_logging
from app.models.db import Base, engine

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Error-code helper — converts ExceptionClassName → exception_class_name
# ---------------------------------------------------------------------------

_SNAKE_RE_1 = re.compile(r"(.)([A-Z][a-z]+)")
_SNAKE_RE_2 = re.compile(r"([a-z0-9])([A-Z])")


def _error_code(exc: Exception) -> str:
    s = _SNAKE_RE_1.sub(r"\1_\2", type(exc).__name__)
    return _SNAKE_RE_2.sub(r"\1_\2", s).lower()


# ---------------------------------------------------------------------------
# Custom middlewares
# ---------------------------------------------------------------------------

class RequestIDMiddleware(BaseHTTPMiddleware):
    """Generates a UUID per request, binds it to the structlog context, and
    echoes it in the X-Request-Id response header."""

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        request_id = str(uuid.uuid4())
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response: Response = await call_next(request)
            response.headers["X-Request-Id"] = request_id
            return response
        finally:
            structlog.contextvars.unbind_contextvars("request_id")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Logs every HTTP request with method, path, status code, and wall-clock
    duration in milliseconds."""

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        t0 = time.perf_counter()
        response: Response = await call_next(request)
        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
        return response


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    startup_ts = time.time()
    setup_logging()

    # Database — verify connectivity and create tables when missing (dev/test).
    # Production deployments run Alembic migrations instead.
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
            await conn.run_sync(Base.metadata.create_all)
        logger.info("database_ready")
    except Exception as exc:
        logger.error("database_unavailable", error=str(exc))

    # Redis
    app.state.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    try:
        await app.state.redis.ping()
        logger.info("redis_ready")
    except Exception as exc:
        logger.error("redis_unavailable", error=str(exc))

    logger.info(
        "startup_complete",
        version=settings.app_version,
        debug=settings.debug,
        environment="development" if settings.debug else "production",
    )

    yield  # ── application is running ──────────────────────────────────────

    uptime_s = int(time.time() - startup_ts)
    await app.state.redis.aclose()
    logger.info("shutdown_complete", uptime_seconds=uptime_s)


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Music Fingerprint API",
    description=(
        "Identify songs from audio files using AcoustID fingerprinting "
        "and MusicBrainz metadata enrichment.\n\n"
        f"Supported formats: MP3, WAV, OGG, FLAC, M4A — up to {settings.max_file_size_mb} MB."
    ),
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={
        "name": "Music Fingerprint API",
        "url": "https://github.com/your-org/music-fingerprint-api",
    },
    license_info={"name": "MIT"},
)


# ---------------------------------------------------------------------------
# Exception handlers
# (registered before middlewares so they apply to the innermost layer)
# ---------------------------------------------------------------------------

@app.exception_handler(AppBaseError)
async def app_error_handler(request: Request, exc: AppBaseError) -> JSONResponse:
    headers: dict[str, str] = {}
    if isinstance(exc, RateLimitExceededError):
        headers["Retry-After"] = str(exc.retry_after_seconds)

    code = _error_code(exc)
    log = logger.error if exc.status_code >= 500 else logger.warning
    log(
        "app_error",
        code=code,
        detail=exc.detail,
        status_code=exc.status_code,
        method=request.method,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "code": code},
        headers=headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    logger.warning(
        "validation_error",
        method=request.method,
        path=request.url.path,
        errors=exc.errors(),
    )
    return JSONResponse(
        status_code=422,
        content={
            "error": "Request validation failed",
            "code": "request_validation_error",
            "detail": exc.errors(),
        },
    )


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_error",
        exc_type=type(exc).__name__,
        method=request.method,
        path=request.url.path,
    )
    # Avoid leaking implementation details outside development
    detail = str(exc) if settings.debug else "An unexpected error occurred"
    return JSONResponse(
        status_code=500,
        content={"error": detail, "code": "internal_server_error"},
    )


# ---------------------------------------------------------------------------
# Middlewares
# Starlette applies middlewares in reverse registration order:
# last added → outermost (first to see the request, last to see the response).
# Desired request flow: CORS → RequestID → Logging → GZip → route handler
# ---------------------------------------------------------------------------

app.add_middleware(GZipMiddleware, minimum_size=1024)   # innermost
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(                                     # outermost
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Prometheus instrumentation
# ---------------------------------------------------------------------------

Instrumentator().instrument(app).expose(app, include_in_schema=False)


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(health.router)                             # /health (no v1 prefix)
app.include_router(identify.router, prefix="/api/v1")
app.include_router(history.router,  prefix="/api/v1")
app.include_router(stats.router,    prefix="/api/v1")


# ---------------------------------------------------------------------------
# SPA — serve the React frontend when the static build is present.
# Registered last so it never intercepts API / docs / health routes.
# ---------------------------------------------------------------------------

_static = Path(__file__).parent / "static"
if _static.exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        idx = _static / "index.html"
        return FileResponse(idx) if idx.exists() else {"error": "frontend not built"}  # type: ignore[return-value]
