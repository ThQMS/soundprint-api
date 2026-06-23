from __future__ import annotations

from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.core.exceptions import AcoustIDError
from app.core.logging import get_logger
from app.services.acoustid_client import AcoustIDResult

logger = get_logger(__name__)

_SCORE_THRESHOLD = 0.5


class SyncAcoustIDClient:
    """Synchronous AcoustID client for use inside Celery tasks.

    Shares the same ``AcoustIDResult`` dataclass and retry strategy as the
    async counterpart, but uses ``httpx.Client`` so no event loop is needed.
    """

    def __init__(self) -> None:
        self._http = httpx.Client(timeout=10.0)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> SyncAcoustIDClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @retry(
        retry=retry_if_exception_type(httpx.RequestError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        reraise=True,
    )
    def _post(self, data: dict[str, object]) -> dict[str, object]:
        try:
            response = self._http.post(settings.acoustid_api_url, data=data)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AcoustIDError(
                f"AcoustID HTTP {exc.response.status_code}",
                status_code=exc.response.status_code,
            ) from exc
        return response.json()  # type: ignore[no-any-return]

    def lookup(self, fingerprint: str, duration: int) -> list[AcoustIDResult]:
        payload: dict[str, object] = {
            "client": settings.acoustid_api_key,
            "meta": "recordings+releasegroups+compress",
            "fingerprint": fingerprint,
            "duration": duration,
            "format": "json",
        }

        try:
            body = self._post(payload)
        except AcoustIDError:
            raise
        except httpx.RequestError as exc:
            raise AcoustIDError(
                f"AcoustID connection error after retries: {exc}"
            ) from exc

        if body.get("status") != "ok":
            raise AcoustIDError(f"AcoustID returned status {body.get('status')!r}")

        raw: list[dict[str, Any]] = body.get("results", [])  # type: ignore[assignment]
        sorted_raw = sorted(raw, key=lambda r: float(r.get("score", 0.0)), reverse=True)

        results: list[AcoustIDResult] = []
        for item in sorted_raw:
            score = float(item.get("score", 0.0))
            if score < _SCORE_THRESHOLD:
                break

            recordings: list[dict[str, Any]] = item.get("recordings", [])
            if not recordings:
                continue

            rec = recordings[0]
            artists: list[dict[str, Any]] = rec.get("artists", [])
            results.append(
                AcoustIDResult(
                    score=score,
                    recording_id=str(rec.get("id", "")),
                    title=str(rec.get("title", "Unknown")),
                    artist_name=str(artists[0].get("name", "Unknown"))
                    if artists
                    else "Unknown",
                )
            )

        best_score = results[0].score if results else 0.0
        logger.info(
            "acoustid_lookup_sync",
            duration=duration,
            results_count=len(results),
            best_score=round(best_score, 4),
        )
        return results
