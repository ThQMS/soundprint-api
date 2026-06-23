from __future__ import annotations

import contextlib
import json
from dataclasses import asdict
from typing import Any

import httpx
import redis

from app.core.config import settings
from app.core.logging import get_logger
from app.services.musicbrainz_client import TrackMetadata, _cache_key

logger = get_logger(__name__)

_CACHE_TTL = 86_400  # 24 h
_BASE_URL = settings.musicbrainz_api_url


class SyncMusicBrainzClient:
    """Synchronous MusicBrainz client for use inside Celery tasks.

    Shares ``TrackMetadata``, ``_cache_key``, and the 24 h Redis cache key
    scheme with the async counterpart so both clients benefit from a common
    warm cache.
    """

    def __init__(self, redis_client: redis.Redis) -> None:  # type: ignore[type-arg]
        self._redis = redis_client
        self._http = httpx.Client(
            timeout=8.0,
            headers={"User-Agent": settings.musicbrainz_user_agent},
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> SyncMusicBrainzClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get_recording(self, recording_id: str) -> TrackMetadata | None:
        key = _cache_key(recording_id)

        cached = self._redis.get(key)
        if cached:
            try:
                return TrackMetadata(**json.loads(cached))
            except Exception:
                pass

        url = f"{_BASE_URL}/recording/{recording_id}"
        params = {"inc": "releases+artist-credits+isrcs", "fmt": "json"}

        try:
            response = self._http.get(url, params=params)
        except httpx.RequestError as exc:
            logger.warning(
                "musicbrainz_network_error_sync",
                recording_id=recording_id,
                error=str(exc),
            )
            return None

        if response.status_code == 404:
            return None

        if response.status_code != 200:
            logger.warning(
                "musicbrainz_http_error_sync",
                recording_id=recording_id,
                status=response.status_code,
            )
            return None

        data: dict[str, Any] = response.json()
        title: str = data.get("title", "Unknown")

        artist_credit: list[dict[str, Any]] = data.get("artist-credit", [])
        artist = artist_credit[0].get("name", "Unknown") if artist_credit else "Unknown"

        album: str | None = None
        release_year: int | None = None
        releases: list[dict[str, Any]] = data.get("releases", [])
        if releases:
            album = releases[0].get("title")
            date: str = releases[0].get("date", "")
            if len(date) >= 4:
                with contextlib.suppress(ValueError):
                    release_year = int(date[:4])

        isrcs: list[str] = data.get("isrcs", [])
        isrc = isrcs[0] if isrcs else None

        track = TrackMetadata(
            title=title,
            artist=artist,
            album=album,
            release_year=release_year,
            isrc=isrc,
        )

        try:
            self._redis.set(key, json.dumps(asdict(track)), ex=_CACHE_TTL)
        except Exception as exc:
            logger.warning(
                "musicbrainz_cache_write_error_sync",
                recording_id=recording_id,
                error=str(exc),
            )

        logger.info(
            "musicbrainz_fetched_sync",
            recording_id=recording_id,
            title=title,
            artist=artist,
        )
        return track
