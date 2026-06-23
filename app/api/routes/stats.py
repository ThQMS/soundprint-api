from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import case, func, select

from app.api.deps import DbDep, RedisDep
from app.models.db import IdentificationRequest, IdentificationStatus, Track
from app.models.schemas import ArtistCount, StatsResponse, TrackCount

router = APIRouter()

_CACHE_KEY = "stats:all:v1"
_CACHE_TTL = 300  # 5 minutes


@router.get(
    "/stats",
    response_model=StatsResponse,
    tags=["stats"],
    summary="Aggregate identification statistics",
)
async def get_stats(
    db: DbDep = None,  # type: ignore[assignment]
    redis: RedisDep = None,  # type: ignore[assignment]
) -> StatsResponse:
    # ── Cache read ────────────────────────────────────────────────────────────
    cached = await redis.get(_CACHE_KEY)
    if cached:
        return StatsResponse.model_validate_json(cached)

    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = now - timedelta(days=7)

    # ── Main aggregate (single round-trip) ───────────────────────────────────
    agg = (
        await db.execute(
            select(
                func.count().label("total"),
                func.sum(
                    case(
                        (
                            IdentificationRequest.status
                            == IdentificationStatus.identified,
                            1,
                        ),
                        else_=0,
                    )
                ).label("identified"),
                func.sum(
                    case(
                        (
                            IdentificationRequest.status
                            == IdentificationStatus.not_found,
                            1,
                        ),
                        else_=0,
                    )
                ).label("not_found"),
                func.sum(
                    case(
                        (IdentificationRequest.status == IdentificationStatus.error, 1),
                        else_=0,
                    )
                ).label("errors"),
                func.sum(
                    case((IdentificationRequest.created_at >= today_start, 1), else_=0)
                ).label("today"),
                func.sum(
                    case((IdentificationRequest.created_at >= week_start, 1), else_=0)
                ).label("this_week"),
                func.avg(IdentificationRequest.processing_ms).label("avg_ms"),
                func.avg(IdentificationRequest.confidence).label("avg_conf"),
            ).select_from(IdentificationRequest)
        )
    ).one()

    # ── Top 10 artists ───────────────────────────────────────────────────────
    artist_rows = (
        await db.execute(
            select(Track.artist, func.count(IdentificationRequest.id).label("cnt"))
            .select_from(IdentificationRequest)
            .join(Track, IdentificationRequest.track_id == Track.id)
            .where(IdentificationRequest.status == IdentificationStatus.identified)
            .group_by(Track.artist)
            .order_by(func.count(IdentificationRequest.id).desc())
            .limit(10)
        )
    ).all()

    # ── Top 10 tracks ────────────────────────────────────────────────────────
    track_rows = (
        await db.execute(
            select(
                Track.title,
                Track.artist,
                func.count(IdentificationRequest.id).label("cnt"),
            )
            .select_from(IdentificationRequest)
            .join(Track, IdentificationRequest.track_id == Track.id)
            .where(IdentificationRequest.status == IdentificationStatus.identified)
            .group_by(Track.title, Track.artist)
            .order_by(func.count(IdentificationRequest.id).desc())
            .limit(10)
        )
    ).all()

    # ── Assemble response ─────────────────────────────────────────────────────
    total: int = agg.total or 0
    identified: int = int(agg.identified or 0)

    result = StatsResponse(
        total_requests=total,
        identified=identified,
        not_found=int(agg.not_found or 0),
        errors=int(agg.errors or 0),
        today_count=int(agg.today or 0),
        week_count=int(agg.this_week or 0),
        identification_rate=round(identified / total * 100, 2) if total else 0.0,
        avg_processing_ms=float(agg.avg_ms) if agg.avg_ms is not None else None,
        avg_confidence=float(agg.avg_conf) if agg.avg_conf is not None else None,
        top_artists=[ArtistCount(artist=r.artist, count=r.cnt) for r in artist_rows],
        top_tracks=[
            TrackCount(title=r.title, artist=r.artist, count=r.cnt) for r in track_rows
        ],
    )

    # ── Cache write ───────────────────────────────────────────────────────────
    await redis.set(_CACHE_KEY, result.model_dump_json(), ex=_CACHE_TTL)

    return result
