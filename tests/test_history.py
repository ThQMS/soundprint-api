from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import IdentificationRequest, IdentificationStatus, Track

pytestmark = pytest.mark.integration

# ─────────────────────────────────────────────────────────────────────────────
# Helpers — use flush (not commit) so the db_session rollback in conftest
# undoes all test data automatically; no explicit cleanup fixture needed.
# ─────────────────────────────────────────────────────────────────────────────


async def _make_track(
    db: AsyncSession,
    *,
    title: str = "Test Song",
    artist: str = "Test Artist",
    musicbrainz_id: str | None = None,
) -> Track:
    track = Track(musicbrainz_id=musicbrainz_id, title=title, artist=artist)
    db.add(track)
    await db.flush()
    return track


async def _make_request(
    db: AsyncSession,
    *,
    status: IdentificationStatus = IdentificationStatus.identified,
    track: Track | None = None,
    confidence: float | None = None,
) -> IdentificationRequest:
    req = IdentificationRequest(
        fingerprint_hash="a" * 64,
        status=status,
        confidence=confidence
        if confidence is not None
        else (0.9 if status == IdentificationStatus.identified else None),
        track_id=track.id if track else None,
        processing_ms=100,
        file_size_bytes=1024,
        audio_duration_seconds=30.0,
        ip_address="127.0.0.1",
    )
    db.add(req)
    await db.flush()
    return req


# ─────────────────────────────────────────────────────────────────────────────
# Tests
# ─────────────────────────────────────────────────────────────────────────────


async def test_history_returns_paginated_results(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    track = await _make_track(db_session)
    for _ in range(5):
        await _make_request(db_session, track=track)

    response = await async_client.get("/api/v1/history?page=1&page_size=3")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 5
    assert len(body["items"]) == 3
    assert body["page"] == 1
    assert body["page_size"] == 3

    # Second page contains the remaining 2 records
    resp2 = await async_client.get("/api/v1/history?page=2&page_size=3")
    assert resp2.status_code == 200
    assert len(resp2.json()["items"]) == 2


async def test_history_filter_by_status(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    track = await _make_track(db_session)
    await _make_request(db_session, status=IdentificationStatus.identified, track=track)
    await _make_request(db_session, status=IdentificationStatus.identified, track=track)
    await _make_request(db_session, status=IdentificationStatus.not_found)
    await _make_request(db_session, status=IdentificationStatus.error)

    # Filter: identified only
    resp = await async_client.get("/api/v1/history?status=identified")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert all(item["status"] == "identified" for item in body["items"])

    # Filter: not_found only
    resp_nf = await async_client.get("/api/v1/history?status=not_found")
    assert resp_nf.json()["total"] == 1
    assert resp_nf.json()["items"][0]["status"] == "not_found"

    # Filter: error only
    resp_err = await async_client.get("/api/v1/history?status=error")
    assert resp_err.json()["total"] == 1


async def test_stats_returns_correct_counts(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    track = await _make_track(
        db_session,
        title="Popular Song",
        artist="Famous Artist",
        musicbrainz_id="mb-test-001",
    )

    # 3 identified (linked to track), 1 not_found, 1 error
    for _ in range(3):
        await _make_request(
            db_session,
            status=IdentificationStatus.identified,
            track=track,
            confidence=0.92,
        )
    await _make_request(db_session, status=IdentificationStatus.not_found)
    await _make_request(db_session, status=IdentificationStatus.error)

    response = await async_client.get("/api/v1/stats")

    assert response.status_code == 200
    body = response.json()

    assert body["total_requests"] == 5
    assert body["identified"] == 3
    assert body["not_found"] == 1
    assert body["errors"] == 1
    assert body["identification_rate"] == pytest.approx(60.0)

    # The top-artists list must include the artist with 3 identifications
    assert any(a["artist"] == "Famous Artist" for a in body["top_artists"])
    artist_entry = next(
        a for a in body["top_artists"] if a["artist"] == "Famous Artist"
    )
    assert artist_entry["count"] == 3

    # Top-tracks must include our track
    assert any(
        t["title"] == "Popular Song" and t["artist"] == "Famous Artist"
        for t in body["top_tracks"]
    )
