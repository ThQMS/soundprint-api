from __future__ import annotations

import tempfile
import time
import uuid
from pathlib import Path

import structlog
from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from sqlalchemy import select

from app.api.deps import DbDep, RateLimitDep, RedisDep
from app.models.db import IdentificationRequest, IdentificationStatus, Track  # noqa: F401 Track used in identify_audio
from app.models.schemas import (
    BatchSubmitResponse,
    IdentificationResponse,
    TaskStatusResponse,
    TrackResponse,
)
from app.services.acoustid_client import AcoustIDClient
from app.services.audio_processor import AudioProcessor
from app.services.fingerprinter import Fingerprinter
from app.services.musicbrainz_client import MusicBrainzClient
from app.workers.tasks import identify_audio_task

logger = structlog.get_logger(__name__)
router = APIRouter()

_MAX_BATCH = 10

# Celery state → our vocabulary
_CELERY_STATE_MAP: dict[str, str] = {
    "PENDING": "pending",
    "RECEIVED": "pending",
    "STARTED": "processing",
    "RETRY": "processing",
    "SUCCESS": "done",
    "FAILURE": "error",
    "REVOKED": "error",
}


# ---------------------------------------------------------------------------
# POST /api/v1/identify
# ---------------------------------------------------------------------------

@router.post(
    "/identify",
    response_model=IdentificationResponse,
    tags=["identification"],
    summary="Identify a song from an audio file",
)
async def identify_audio(
    request: Request,
    response: Response,
    audio: UploadFile = File(..., description="Audio file (MP3, WAV, OGG, FLAC, M4A)"),
    db: DbDep = None,  # type: ignore[assignment]
    redis: RedisDep = None,  # type: ignore[assignment]
    _: RateLimitDep = None,  # type: ignore[assignment]
) -> IdentificationResponse:
    request_id = str(uuid.uuid4())
    log = logger.bind(request_id=request_id)
    t0 = time.perf_counter()
    client_ip = request.client.host if request.client else None

    log.info("identify_start", filename=audio.filename, client_ip=client_ip)

    # ── 1. Decode audio ──────────────────────────────────────────────────────
    processor = AudioProcessor()
    audio_array, duration, file_size = await processor.validate_and_decode(audio)
    log.info("audio_decoded", duration_s=round(duration, 2), size_bytes=file_size)

    # ── 2. Generate fingerprint ──────────────────────────────────────────────
    fingerprinter = Fingerprinter()
    fingerprint, fp_duration = await fingerprinter.generate(audio_array)
    log.info("fingerprint_ready", fp_duration_s=fp_duration, fp_prefix=fingerprint[:12])

    # Create the DB record early so we always have a row to update on error
    record = IdentificationRequest(
        fingerprint_hash=fingerprint[:64],
        status=IdentificationStatus.not_found,
        processing_ms=0,
        file_size_bytes=file_size,
        audio_duration_seconds=duration,
        ip_address=client_ip,
    )
    db.add(record)
    await db.flush()

    track: Track | None = None
    track_is_new = False

    try:
        # ── 3. AcoustID lookup ────────────────────────────────────────────────
        async with AcoustIDClient() as acoustid:
            results = await acoustid.lookup(fingerprint, fp_duration)

        if not results:
            log.info("acoustid_no_match")
        else:
            best = results[0]
            record.confidence = best.score
            log.info(
                "acoustid_match",
                recording_id=best.recording_id,
                score=best.score,
                title=best.title,
            )

            # ── 4. Track upsert ───────────────────────────────────────────────
            existing = (
                await db.execute(
                    select(Track).where(Track.musicbrainz_id == best.recording_id)
                )
            ).scalar_one_or_none()

            if existing:
                track = existing
                log.info("track_cache_hit", track_id=str(track.id))
            else:
                # ── 5. MusicBrainz enrichment ─────────────────────────────────
                async with MusicBrainzClient(redis_client=redis) as mb:
                    mb_data = await mb.get_recording(best.recording_id)

                track = Track(
                    musicbrainz_id=best.recording_id,
                    title=mb_data.title if mb_data else best.title,
                    artist=mb_data.artist if mb_data else best.artist_name,
                    album=mb_data.album if mb_data else None,
                    release_year=mb_data.release_year if mb_data else None,
                    isrc=mb_data.isrc if mb_data else None,
                )
                db.add(track)
                await db.flush()
                track_is_new = True
                log.info("track_created", track_id=str(track.id), title=track.title)

            record.track_id = track.id
            record.status = IdentificationStatus.identified

        # ── 6. Persist ────────────────────────────────────────────────────────
        record.processing_ms = int((time.perf_counter() - t0) * 1000)
        await db.commit()
        await db.refresh(record)
        if track_is_new and track is not None:
            await db.refresh(track)

        log.info(
            "identify_complete",
            identification_id=str(record.id),
            status=record.status,
            confidence=record.confidence,
            processing_ms=record.processing_ms,
        )

    except Exception as exc:
        record.processing_ms = int((time.perf_counter() - t0) * 1000)
        record.status = IdentificationStatus.error
        record.error_message = str(exc)
        await db.commit()
        log.error("identify_failed", error=str(exc), exc_info=True)
        raise

    # ── 7. Response ───────────────────────────────────────────────────────────
    response.headers["X-Processing-Time-Ms"] = str(record.processing_ms)
    response.headers["X-Request-Id"] = request_id

    return IdentificationResponse(
        id=record.id,
        track=TrackResponse.model_validate(track) if track else None,
        fingerprint_hash=record.fingerprint_hash,
        confidence=record.confidence,
        status=record.status,
        error_message=record.error_message,
        processing_ms=record.processing_ms,
        file_size_bytes=record.file_size_bytes,
        audio_duration_seconds=record.audio_duration_seconds,
        created_at=record.created_at,
        ip_address=record.ip_address,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/identify/batch
# ---------------------------------------------------------------------------

@router.post(
    "/identify/batch",
    response_model=BatchSubmitResponse,
    status_code=202,
    tags=["identification"],
    summary="Submit multiple audio files for async identification",
)
async def identify_batch(
    request: Request,
    files: list[UploadFile] = File(..., description="Up to 10 audio files"),
    _: RateLimitDep = None,  # type: ignore[assignment]
) -> BatchSubmitResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    if len(files) > _MAX_BATCH:
        raise HTTPException(
            status_code=400,
            detail=f"Batch limit is {_MAX_BATCH} files per request",
        )

    request_id = str(uuid.uuid4())
    log = logger.bind(request_id=request_id)
    client_ip = request.client.host if request.client else None

    task_ids: list[str] = []

    for audio in files:
        content = await audio.read()
        filename = audio.filename or "unknown"

        # Write to a temp file so the Celery worker can pass the path directly
        # to fpcalc (no base64 overhead, no event-loop dependency in the worker).
        # The task deletes the file in its finally block.
        suffix = Path(filename).suffix or ".tmp"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        task = identify_audio_task.delay(
            tmp_path,
            filename,
            client_ip or "unknown",
        )
        task_ids.append(task.id)
        log.info("batch_task_enqueued", task_id=task.id, filename=filename, tmp=tmp_path)

    log.info("batch_submitted", total=len(task_ids))

    return BatchSubmitResponse(task_ids=task_ids, total=len(task_ids))


# ---------------------------------------------------------------------------
# GET /api/v1/identify/batch/{task_id}
# ---------------------------------------------------------------------------

@router.get(
    "/identify/batch/{task_id}",
    response_model=TaskStatusResponse,
    tags=["identification"],
    summary="Poll the status of a batch identification task",
)
async def get_batch_task_status(task_id: str) -> TaskStatusResponse:
    from app.workers.celery_app import celery_app

    result = celery_app.AsyncResult(task_id)
    status = _CELERY_STATE_MAP.get(result.state, "pending")

    identification_id: str | None = None
    error: str | None = None

    if result.state == "SUCCESS":
        payload = result.result or {}
        identification_id = payload.get("identification_id")
    elif result.state == "FAILURE":
        error = str(result.result) if result.result else "Unknown error"

    return TaskStatusResponse(
        task_id=task_id,
        status=status,
        identification_id=identification_id,
        error=error,
    )
