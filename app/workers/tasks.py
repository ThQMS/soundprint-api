"""Celery tasks for async audio identification.

The task runs entirely synchronously — no asyncio, no async SQLAlchemy — so
the Celery worker process never needs an event loop.  ``psycopg2`` provides the
sync DB driver; ``httpx.Client`` provides sync HTTP.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from typing import Any

import redis
import structlog
from celery import Task
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.exceptions import FingerprintGenerationError
from app.workers.celery_app import celery_app

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Sync DB session factory (psycopg2 driver, separate from the async engine)
# ---------------------------------------------------------------------------

_sync_db_url = settings.database_url.replace("+asyncpg", "+psycopg2")
_sync_engine = create_engine(
    _sync_db_url, pool_pre_ping=True, pool_size=5, max_overflow=10
)
SyncSession: sessionmaker[Session] = sessionmaker(_sync_engine, expire_on_commit=False)


# ---------------------------------------------------------------------------
# Sync fingerprinting helper
# ---------------------------------------------------------------------------


def _fingerprint_file(file_path: str) -> tuple[str, int]:
    """Run fpcalc against *file_path* and return (fingerprint, duration_seconds)."""
    try:
        result = subprocess.run(
            ["fpcalc", "-raw", "-length", "120", file_path],
            capture_output=True,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise FingerprintGenerationError("fpcalc binary not found in PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise FingerprintGenerationError("fpcalc timed out after 30 s") from exc

    if result.returncode != 0:
        stderr = result.stderr.decode(errors="replace").strip()
        raise FingerprintGenerationError(f"fpcalc exited {result.returncode}: {stderr}")

    fingerprint = ""
    duration = 0
    for line in result.stdout.decode().splitlines():
        if line.startswith("FINGERPRINT="):
            fingerprint = line[12:].strip()
        elif line.startswith("DURATION="):
            duration = int(line[9:].strip())

    if not fingerprint:
        raise FingerprintGenerationError("fpcalc produced no FINGERPRINT value")

    return fingerprint, duration


# ---------------------------------------------------------------------------
# Task
# ---------------------------------------------------------------------------


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    name="app.workers.tasks.identify_audio_task",
    max_retries=3,
)
def identify_audio_task(
    self: Task,
    file_path: str,
    original_filename: str,
    ip_address: str,
) -> dict[str, Any]:
    """Identify an audio file and persist the result to PostgreSQL.

    Args:
        file_path:         Absolute path to the audio file on disk.
        original_filename: Original upload name (for logging only).
        ip_address:        Client IP that triggered the batch request.
    """
    from app.models.db import IdentificationRequest, IdentificationStatus, Track
    from app.services.sync_acoustid_client import SyncAcoustIDClient
    from app.services.sync_musicbrainz_client import SyncMusicBrainzClient

    log = logger.bind(task_id=self.request.id, filename=original_filename)
    t0 = time.perf_counter()

    redis_client: redis.Redis = redis.from_url(  # type: ignore[type-arg]
        settings.redis_url, decode_responses=True
    )

    try:
        file_size = os.path.getsize(file_path)

        # ── 1. Fingerprint ────────────────────────────────────────────────────
        log.info("task_fingerprinting")
        fingerprint, fp_duration = _fingerprint_file(file_path)
        log.info(
            "task_fingerprint_ready",
            fp_duration=fp_duration,
            fp_prefix=fingerprint[:12],
        )

        # ── 2. AcoustID lookup ────────────────────────────────────────────────
        with SyncAcoustIDClient() as acoustid:
            results = acoustid.lookup(fingerprint, fp_duration)

        # ── 3. MusicBrainz enrichment + Track upsert ──────────────────────────
        track: Track | None = None

        with SyncSession() as session:
            if results:
                best = results[0]
                log.info(
                    "task_acoustid_match",
                    recording_id=best.recording_id,
                    score=best.score,
                )

                existing = session.execute(
                    select(Track).where(Track.musicbrainz_id == best.recording_id)
                ).scalar_one_or_none()

                if existing:
                    track = existing
                else:
                    with SyncMusicBrainzClient(redis_client=redis_client) as mb:
                        mb_data = mb.get_recording(best.recording_id)

                    track = Track(
                        musicbrainz_id=best.recording_id,
                        title=mb_data.title if mb_data else best.title,
                        artist=mb_data.artist if mb_data else best.artist_name,
                        album=mb_data.album if mb_data else None,
                        release_year=mb_data.release_year if mb_data else None,
                        isrc=mb_data.isrc if mb_data else None,
                    )
                    session.add(track)
                    session.flush()

            # ── 4. Persist IdentificationRequest ─────────────────────────────
            processing_ms = int((time.perf_counter() - t0) * 1000)
            record = IdentificationRequest(
                fingerprint_hash=fingerprint[:64],
                status=IdentificationStatus.identified
                if results
                else IdentificationStatus.not_found,
                confidence=results[0].score if results else None,
                track_id=track.id if track else None,
                processing_ms=processing_ms,
                file_size_bytes=file_size,
                audio_duration_seconds=float(fp_duration),
                ip_address=ip_address,
            )
            session.add(record)
            session.commit()
            session.refresh(record)

        log.info(
            "task_complete",
            identification_id=str(record.id),
            status=record.status.value,
            processing_ms=processing_ms,
        )

        return {
            "identification_id": str(record.id),
            "status": record.status.value,
            "confidence": record.confidence,
            "processing_ms": processing_ms,
            "track": {
                "musicbrainz_id": track.musicbrainz_id,
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
                "release_year": track.release_year,
                "isrc": track.isrc,
            }
            if track
            else None,
        }

    except Exception as exc:
        log.error("task_failed", error=str(exc), retries=self.request.retries)
        # Exponential backoff: 1 s, 2 s, 4 s
        raise self.retry(exc=exc, countdown=2**self.request.retries) from exc

    finally:
        redis_client.close()
        # Always clean up the temp file regardless of success or failure
        with contextlib.suppress(OSError):
            os.unlink(file_path)
