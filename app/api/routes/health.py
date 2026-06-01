from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from app.core.config import settings
from app.models.db import async_session_factory
from app.models.schemas import HealthResponse
from app.services.fingerprinter import Fingerprinter

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["health"],
    responses={503: {"model": HealthResponse}},
    summary="Service health check",
)
async def health_check(request: Request, response: Response) -> HealthResponse:
    checks: dict[str, str] = {}

    # ── Database ──────────────────────────────────────────────────────────────
    try:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"

    # ── Redis ─────────────────────────────────────────────────────────────────
    try:
        await request.app.state.redis.ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"

    # ── fpcalc binary ─────────────────────────────────────────────────────────
    try:
        available = await Fingerprinter().check_fpcalc_available()
        checks["fpcalc"] = "ok" if available else "unavailable"
    except Exception:
        checks["fpcalc"] = "error"

    # ── Overall status ────────────────────────────────────────────────────────
    # database and fpcalc are critical — their failure makes the service unable
    # to process any request. Redis failure is degraded (cache + rate-limit gone).
    critical_ok = checks["database"] == "ok" and checks["fpcalc"] == "ok"
    all_ok = all(v == "ok" for v in checks.values())

    if all_ok:
        status = "healthy"
    elif critical_ok:
        status = "degraded"
    else:
        status = "unhealthy"

    if status == "unhealthy":
        response.status_code = 503

    return HealthResponse(
        status=status,
        checks=checks,
        version=settings.app_version,
    )
