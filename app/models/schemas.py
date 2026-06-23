import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.db import IdentificationStatus

# ---------------------------------------------------------------------------
# Track
# ---------------------------------------------------------------------------


class TrackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    musicbrainz_id: str | None = None
    title: str
    artist: str
    album: str | None = None
    release_year: int | None = None
    isrc: str | None = None
    acoustid_fingerprint_id: str | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Identification
# ---------------------------------------------------------------------------


class IdentificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    track: TrackResponse | None = None
    fingerprint_hash: str
    confidence: float | None = None
    status: IdentificationStatus
    error_message: str | None = None
    processing_ms: int
    file_size_bytes: int
    audio_duration_seconds: float | None = None
    created_at: datetime
    ip_address: str | None = None


# ---------------------------------------------------------------------------
# Paginated history
# ---------------------------------------------------------------------------


class HistoryResponse(BaseModel):
    items: list[IdentificationResponse]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Aggregate stats
# ---------------------------------------------------------------------------


class ArtistCount(BaseModel):
    artist: str
    count: int


class TrackCount(BaseModel):
    title: str
    artist: str
    count: int


class StatsResponse(BaseModel):
    total_requests: int
    identified: int
    not_found: int
    errors: int
    today_count: int = 0
    week_count: int = 0
    identification_rate: float = Field(description="identified / total * 100")
    avg_processing_ms: float | None = None
    avg_confidence: float | None = None
    top_artists: list[ArtistCount] = []
    top_tracks: list[TrackCount] = []


# ---------------------------------------------------------------------------
# Batch — synchronous aggregate result (used by stats / history endpoints)
# ---------------------------------------------------------------------------


class BatchResponse(BaseModel):
    results: list[IdentificationResponse]
    total: int
    identified: int
    not_found: int
    errors: int


# ---------------------------------------------------------------------------
# Batch — async Celery task submission + status polling
# ---------------------------------------------------------------------------


class BatchSubmitResponse(BaseModel):
    task_ids: list[str]
    total: int


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str  # pending | processing | done | error
    identification_id: str | None = None  # populated when done
    error: str | None = None  # populated when failed


# ---------------------------------------------------------------------------
# Health (infrastructure)
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: str  # healthy | degraded | unhealthy
    checks: dict[str, str]
    version: str = "1.0.0"
