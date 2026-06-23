from __future__ import annotations

import io
import os
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest
import pytest_asyncio
import soundfile as sf
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# ─────────────────────────────────────────────────────────────────────────────
# Required env vars — must precede all app imports so pydantic-settings picks
# them up when Settings() is instantiated at module load time.
# ─────────────────────────────────────────────────────────────────────────────
os.environ.setdefault("ACOUSTID_API_KEY", "test_api_key")
os.environ.setdefault("MUSICBRAINZ_USER_AGENT", "TestApp/1.0 (test@example.com)")

from app.api.deps import get_db, get_redis  # noqa: E402
from app.main import app  # noqa: E402
from app.models.db import Base  # noqa: E402
from app.services.acoustid_client import AcoustIDResult  # noqa: E402
from app.services.musicbrainz_client import TrackMetadata  # noqa: E402

# ─────────────────────────────────────────────────────────────────────────────
# Shared in-memory SQLite engine.
# StaticPool ensures every checkout reuses the same underlying connection so
# the schema created by _create_tables stays visible to all sessions.
# ─────────────────────────────────────────────────────────────────────────────
_test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionFactory = async_sessionmaker(
    _test_engine, expire_on_commit=False, class_=AsyncSession
)


# ─────────────────────────────────────────────────────────────────────────────
# Schema lifecycle — session-scoped so tables are created once per pytest run.
# ─────────────────────────────────────────────────────────────────────────────
@pytest_asyncio.fixture(scope="session", autouse=True)
async def _create_tables() -> AsyncGenerator[None, None]:
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ─────────────────────────────────────────────────────────────────────────────
# db_session — function-scoped AsyncSession that rolls back after every test.
# Rollback (rather than drop/recreate) keeps test execution fast.
# ─────────────────────────────────────────────────────────────────────────────
@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with _TestSessionFactory() as session:
        try:
            yield session
        finally:
            await session.rollback()


# ─────────────────────────────────────────────────────────────────────────────
# mock_redis — AsyncMock that covers every redis-py async API call used by the
# app.  pipeline() is a sync MagicMock (matching redis-py behaviour) with an
# async execute.  eval() returns [1, 0] → rate limiter reads it as
# (allowed=True, retry_after=0 s).
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def mock_redis() -> AsyncMock:
    redis = AsyncMock()
    redis.ping = AsyncMock(return_value=True)
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.zcount = AsyncMock(return_value=0)
    redis.aclose = AsyncMock()

    pipeline = MagicMock()
    pipeline.execute = AsyncMock(return_value=[None, 1, 1, True])
    pipeline.__aenter__ = AsyncMock(return_value=pipeline)
    pipeline.__aexit__ = AsyncMock(return_value=None)
    redis.pipeline = MagicMock(return_value=pipeline)

    # Sliding-window Lua script result: (allowed=1, retry_after=0)
    redis.eval = AsyncMock(return_value=[1, 0])

    return redis


# ─────────────────────────────────────────────────────────────────────────────
# async_client — httpx AsyncClient bound to the FastAPI app.
# get_db and get_redis are overridden so handlers use the in-memory SQLite
# session and the mock Redis; no real PostgreSQL or Redis process is required.
# The app lifespan still executes — its connection failures are caught and
# logged internally and do not affect test results.
# ─────────────────────────────────────────────────────────────────────────────
@pytest_asyncio.fixture
async def async_client(
    db_session: AsyncSession,
    mock_redis: AsyncMock,
) -> AsyncGenerator[AsyncClient, None]:
    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    async def _override_redis() -> AsyncMock:
        return mock_redis

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_redis] = _override_redis

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Audio fixtures — 30 s 440 Hz sine wave generated with numpy + soundfile.
# session scope avoids re-encoding on every test.
# ─────────────────────────────────────────────────────────────────────────────


def _sine_wave(
    *, sr: int = 44100, duration_s: int = 30, freq_hz: float = 440.0
) -> np.ndarray:
    """Mono 440 Hz sine wave normalised to ±0.5, float32."""
    t = np.linspace(0, duration_s, sr * duration_s, endpoint=False)
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


@pytest.fixture(scope="session")
def sample_audio_wav() -> bytes:
    """30 s 440 Hz sine wave as 16-bit PCM WAV bytes."""
    buf = io.BytesIO()
    sf.write(buf, _sine_wave(), 44100, format="WAV", subtype="PCM_16")
    return buf.getvalue()


@pytest.fixture(scope="session")
def sample_audio_mp3() -> bytes:
    """30 s 440 Hz sine wave as MP3 bytes.

    libsndfile >= 1.1.0 writes MP3 natively.  On older installs the write
    raises and we fall back to WAV bytes — librosa decodes audio by content so
    the extension mismatch is harmless in unit/integration tests.
    """
    audio = _sine_wave()
    buf = io.BytesIO()
    try:
        sf.write(buf, audio, 44100, format="MP3")
    except Exception:
        buf = io.BytesIO()
        sf.write(buf, audio, 44100, format="WAV", subtype="PCM_16")
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# External-service mock data
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_acoustid() -> list[AcoustIDResult]:
    """Single AcoustID result with a high confidence score (0.95)."""
    return [
        AcoustIDResult(
            score=0.95,
            recording_id="test-recording-id-abc123",
            title="Test Song",
            artist_name="Test Artist",
        )
    ]


@pytest.fixture
def mock_musicbrainz() -> TrackMetadata:
    """Full MusicBrainz metadata corresponding to the mock AcoustID result."""
    return TrackMetadata(
        title="Test Song",
        artist="Test Artist",
        album="Test Album",
        release_year=2024,
        isrc="USTEST000001",
    )
