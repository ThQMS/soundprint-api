from __future__ import annotations

import io
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import FileTooLargeError
from app.models.db import IdentificationRequest, IdentificationStatus, Track
from app.services.acoustid_client import AcoustIDResult
from app.services.musicbrainz_client import TrackMetadata

pytestmark = pytest.mark.integration

# ─────────────────────────────────────────────────────────────────────────────
# Patch targets — always mock at the route's import path, not the definition
# ─────────────────────────────────────────────────────────────────────────────
_AP = "app.api.routes.identify.AudioProcessor"
_FP = "app.api.routes.identify.Fingerprinter"
_AID = "app.api.routes.identify.AcoustIDClient"
_MB = "app.api.routes.identify.MusicBrainzClient"
_TASK = "app.api.routes.identify.identify_audio_task"

_FAKE_AUDIO = np.zeros(44100 * 5, dtype=np.float32)
_FAKE_FP = ("A" * 64, 30)  # (fingerprint_string, duration_seconds)


def _wav_upload(content: bytes = b"RIFF\x00\x00\x00\x00WAVE") -> tuple:
    """Minimal multipart file tuple with a valid audio/wav content-type."""
    return ("test.wav", io.BytesIO(content), "audio/wav")


# ─────────────────────────────────────────────────────────────────────────────
# Mock-setup helpers
# ─────────────────────────────────────────────────────────────────────────────


def _patch_ap(MockAP: MagicMock) -> None:
    MockAP.return_value.validate_and_decode = AsyncMock(
        return_value=(_FAKE_AUDIO, 30.0, 1024)
    )


def _patch_fp(MockFP: MagicMock) -> None:
    MockFP.return_value.generate = AsyncMock(return_value=_FAKE_FP)


def _patch_acoustid(MockAID: MagicMock, results: list[AcoustIDResult]) -> None:
    # AcoustIDClient is used as "async with AcoustIDClient() as ac: ...".
    # AsyncMock.__aenter__ returns a fresh mock by default, so point it back at
    # the configured instance so ac.lookup returns the seeded results.
    inst = AsyncMock()
    inst.lookup = AsyncMock(return_value=results)
    inst.__aenter__.return_value = inst
    MockAID.return_value = inst


def _patch_mb(MockMB: MagicMock, data: TrackMetadata | None) -> None:
    inst = AsyncMock()
    inst.get_recording = AsyncMock(return_value=data)
    inst.__aenter__.return_value = inst
    MockMB.return_value = inst


# ─────────────────────────────────────────────────────────────────────────────
# DB cleanup — the identify route commits records; wipe before each test so
# assertions like "exactly 1 row" are reliable across arbitrary test orderings.
# ─────────────────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture(autouse=True)
async def _reset_db(db_session: AsyncSession) -> None:  # type: ignore[return]
    await db_session.execute(delete(IdentificationRequest))
    await db_session.execute(delete(Track))
    await db_session.commit()
    yield


# ─────────────────────────────────────────────────────────────────────────────
# Tests
# ─────────────────────────────────────────────────────────────────────────────


async def test_identify_returns_track_on_success(
    async_client: AsyncClient,
    mock_acoustid: list[AcoustIDResult],
    mock_musicbrainz: TrackMetadata,
) -> None:
    with (
        patch(_AP) as MockAP,
        patch(_FP) as MockFP,
        patch(_AID) as MockAID,
        patch(_MB) as MockMB,
    ):
        _patch_ap(MockAP)
        _patch_fp(MockFP)
        _patch_acoustid(MockAID, mock_acoustid)
        _patch_mb(MockMB, mock_musicbrainz)

        response = await async_client.post(
            "/api/v1/identify",
            files={"audio": _wav_upload()},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "identified"
    assert body["confidence"] == pytest.approx(0.95)
    assert body["track"]["title"] == mock_musicbrainz.title
    assert body["track"]["artist"] == mock_musicbrainz.artist
    assert body["track"]["album"] == mock_musicbrainz.album
    assert body["track"]["release_year"] == mock_musicbrainz.release_year
    assert "X-Processing-Time-Ms" in response.headers
    assert "X-Request-Id" in response.headers


async def test_identify_returns_not_found_when_no_results(
    async_client: AsyncClient,
) -> None:
    with (
        patch(_AP) as MockAP,
        patch(_FP) as MockFP,
        patch(_AID) as MockAID,
    ):
        _patch_ap(MockAP)
        _patch_fp(MockFP)
        _patch_acoustid(MockAID, [])  # no matches → not_found branch

        response = await async_client.post(
            "/api/v1/identify",
            files={"audio": _wav_upload()},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "not_found"
    assert body["track"] is None
    assert body["confidence"] is None


async def test_identify_rejects_oversized_file(async_client: AsyncClient) -> None:
    with patch(_AP) as MockAP:
        MockAP.return_value.validate_and_decode = AsyncMock(
            side_effect=FileTooLargeError(25)
        )
        response = await async_client.post(
            "/api/v1/identify",
            files={"audio": _wav_upload()},
        )

    assert response.status_code == 413


async def test_identify_rejects_invalid_format(async_client: AsyncClient) -> None:
    # No mocking: AudioProcessor.validate_and_decode raises UnsupportedFormatError
    # immediately when content_type is not in the configured allow-list.
    response = await async_client.post(
        "/api/v1/identify",
        files={"audio": ("test.pdf", io.BytesIO(b"dummy"), "application/pdf")},
    )
    assert response.status_code == 415


async def test_identify_returns_429_on_rate_limit(
    async_client: AsyncClient,
    mock_redis: AsyncMock,
) -> None:
    # Lua script return [0, 5] → allowed=False, retry_after=5 s
    mock_redis.eval = AsyncMock(return_value=[0, 5])

    response = await async_client.post(
        "/api/v1/identify",
        files={"audio": _wav_upload()},
    )

    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert response.headers["Retry-After"] == "5"


async def test_identify_saves_to_database(
    async_client: AsyncClient,
    db_session: AsyncSession,
    mock_acoustid: list[AcoustIDResult],
    mock_musicbrainz: TrackMetadata,
) -> None:
    with (
        patch(_AP) as MockAP,
        patch(_FP) as MockFP,
        patch(_AID) as MockAID,
        patch(_MB) as MockMB,
    ):
        _patch_ap(MockAP)
        _patch_fp(MockFP)
        _patch_acoustid(MockAID, mock_acoustid)
        _patch_mb(MockMB, mock_musicbrainz)

        response = await async_client.post(
            "/api/v1/identify",
            files={"audio": _wav_upload()},
        )

    assert response.status_code == 200

    # Route committed its records; query via the shared session
    rows = (await db_session.execute(select(IdentificationRequest))).scalars().all()
    assert len(rows) == 1

    row = rows[0]
    assert row.status == IdentificationStatus.identified
    assert row.confidence == pytest.approx(0.95)
    assert row.file_size_bytes == 1024
    assert row.audio_duration_seconds == pytest.approx(30.0)
    assert row.fingerprint_hash == "A" * 64


async def test_batch_enqueues_tasks(async_client: AsyncClient) -> None:
    with patch(_TASK) as mock_task:
        mock_task.delay.side_effect = [
            MagicMock(id="task-id-1"),
            MagicMock(id="task-id-2"),
        ]

        response = await async_client.post(
            "/api/v1/identify/batch",
            files=[
                ("files", ("clip1.wav", io.BytesIO(b"audio1"), "audio/wav")),
                ("files", ("clip2.wav", io.BytesIO(b"audio2"), "audio/wav")),
            ],
        )

    assert response.status_code == 202
    body = response.json()
    assert body["total"] == 2
    assert len(body["task_ids"]) == 2
    assert mock_task.delay.call_count == 2
    # Verify each call received a file path, original filename, and client IP
    for call in mock_task.delay.call_args_list:
        file_path, filename, ip = call.args
        assert filename.endswith(".wav")
        assert ip is not None
