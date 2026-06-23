from __future__ import annotations

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------


class AppBaseError(Exception):
    """Root for every application-level exception.

    Subclasses set a class-level ``status_code`` that the single FastAPI
    handler uses directly, so each exception encodes its own HTTP semantics.
    """

    status_code: int = 500

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


# ---------------------------------------------------------------------------
# Audio / fingerprint pipeline
# ---------------------------------------------------------------------------


class AudioProcessingError(AppBaseError):
    """Audio decoding or pre-processing failed (client supplied bad data)."""

    status_code = 422

    def __init__(self, message: str, original_error: Exception | None = None) -> None:
        self.original_error = original_error
        super().__init__(detail=message)


class FingerprintGenerationError(AppBaseError):
    """Chromaprint / fpcalc failed to produce a fingerprint."""

    status_code = 500

    def __init__(self, message: str, original_error: Exception | None = None) -> None:
        self.original_error = original_error
        super().__init__(detail=message)


# ---------------------------------------------------------------------------
# Upstream API errors
# ---------------------------------------------------------------------------


class AcoustIDError(AppBaseError):
    """AcoustID lookup failed.

    Pass ``status_code`` to override the default 502 when the upstream
    HTTP status is meaningful to propagate (e.g. 401 bad API key).
    """

    status_code = 502

    def __init__(self, message: str, status_code: int | None = None) -> None:
        if status_code is not None:
            self.status_code = status_code  # instance attr shadows class attr
        super().__init__(detail=message)


class MusicBrainzError(AppBaseError):
    """MusicBrainz metadata fetch failed."""

    status_code = 502

    def __init__(self, message: str) -> None:
        super().__init__(detail=message)


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------


class FileTooLargeError(AppBaseError):
    """Uploaded file exceeds the configured size limit."""

    status_code = 413

    def __init__(self, max_mb: int) -> None:
        self.max_mb = max_mb
        super().__init__(detail=f"File exceeds the maximum allowed size of {max_mb} MB")


class UnsupportedFormatError(AppBaseError):
    """MIME type is not in the allow-list."""

    status_code = 415

    def __init__(self, received_format: str) -> None:
        self.received_format = received_format
        super().__init__(detail=f"Unsupported media type: {received_format!r}")


class RateLimitExceededError(AppBaseError):
    """Client exceeded the per-IP request rate."""

    status_code = 429

    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(
            detail=f"Rate limit exceeded. Retry after {retry_after_seconds}s"
        )


# ---------------------------------------------------------------------------
# FastAPI integration — single handler for the whole hierarchy
# ---------------------------------------------------------------------------


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppBaseError)
    async def app_error_handler(request: Request, exc: AppBaseError) -> JSONResponse:
        headers: dict[str, str] = {}
        if isinstance(exc, RateLimitExceededError):
            headers["Retry-After"] = str(exc.retry_after_seconds)

        log = logger.error if exc.status_code >= 500 else logger.warning
        log(
            "app_error",
            exc_type=type(exc).__name__,
            detail=exc.detail,
            status_code=exc.status_code,
            path=str(request.url),
        )

        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=headers,
        )
