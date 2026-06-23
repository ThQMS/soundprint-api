from __future__ import annotations

import contextlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Self

import httpx
import redis.asyncio as aioredis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_CACHE_TTL = 86_400  # 24 h
_BASE_URL = settings.musicbrainz_api_url  # https://musicbrainz.org/ws/2


@dataclass
class TrackMetadata:
    title: str
    artist: str
    album: str | None = None
    release_year: int | None = None
    isrc: str | None = None


def _cache_key(recording_id: str) -> str:
    return f"musicbrainz:recording:{recording_id}"


class MusicBrainzClient:
    def __init__(self, redis_client: aioredis.Redis[bytes]) -> None:
        self._redis = redis_client
        self._http = httpx.AsyncClient(
            timeout=8.0,
            headers={"User-Agent": settings.musicbrainz_user_agent},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def get_recording(self, recording_id: str) -> TrackMetadata | None:
        key = _cache_key(recording_id)

        cached = await self._redis.get(key)
        if cached:
            try:
                return TrackMetadata(**json.loads(cached))
            except Exception:
                # Corrupt cache entry — fall through and re-fetch
                pass

        url = f"{_BASE_URL}/recording/{recording_id}"
        params = {"inc": "releases+artist-credits+isrcs", "fmt": "json"}

        try:
            response = await self._http.get(url, params=params)
        except httpx.RequestError as exc:
            logger.warning(
                "musicbrainz_network_error", recording_id=recording_id, error=str(exc)
            )
            return None

        if response.status_code == 404:
            return None

        if response.status_code != 200:
            logger.warning(
                "musicbrainz_http_error",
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
            await self._redis.set(key, json.dumps(asdict(track)), ex=_CACHE_TTL)
        except Exception as exc:
            # Cache write failure is non-fatal
            logger.warning(
                "musicbrainz_cache_write_error",
                recording_id=recording_id,
                error=str(exc),
            )

        logger.info(
            "musicbrainz_fetched",
            recording_id=recording_id,
            title=title,
            artist=artist,
        )
        return track
