from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DbDep
from app.models.db import IdentificationRequest, IdentificationStatus
from app.models.schemas import HistoryResponse, IdentificationResponse

router = APIRouter()


@router.get(
    "/history",
    response_model=HistoryResponse,
    tags=["history"],
    summary="Paginated identification history with optional filters",
)
async def get_history(
    db: DbDep = None,  # type: ignore[assignment]
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: IdentificationStatus | None = Query(
        None, description="Filter by result: identified | not_found | error"
    ),
    date_from: datetime | None = Query(
        None, description="ISO 8601 lower bound on created_at (inclusive)"
    ),
    date_to: datetime | None = Query(
        None, description="ISO 8601 upper bound on created_at (inclusive)"
    ),
) -> HistoryResponse:
    offset = (page - 1) * page_size

    base = select(IdentificationRequest)
    count_base = select(func.count()).select_from(IdentificationRequest)

    if status is not None:
        base = base.where(IdentificationRequest.status == status)
        count_base = count_base.where(IdentificationRequest.status == status)

    if date_from is not None:
        base = base.where(IdentificationRequest.created_at >= date_from)
        count_base = count_base.where(IdentificationRequest.created_at >= date_from)

    if date_to is not None:
        base = base.where(IdentificationRequest.created_at <= date_to)
        count_base = count_base.where(IdentificationRequest.created_at <= date_to)

    total: int = (await db.execute(count_base)).scalar_one()

    stmt = (
        base
        .options(selectinload(IdentificationRequest.track))
        .order_by(IdentificationRequest.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()

    return HistoryResponse(
        items=[IdentificationResponse.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
