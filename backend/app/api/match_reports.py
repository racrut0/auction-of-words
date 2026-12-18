import asyncio
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from app.api.deps import DbSession, LobbyActor
from app.core.errors import ServiceError
from app.models.match_report import MatchReport
from app.schemas.common import CamelModel
from app.services.match_reports import participant_reports, report_path


router = APIRouter(prefix="/match-reports", tags=["match reports"])
PAGE_SIZE = 10


class ReportSummary(CamelModel):
    id: UUID
    room_code: str
    completed_at: datetime


class ReportPage(CamelModel):
    reports: list[ReportSummary]
    previous_offset: int | None
    next_offset: int | None


@router.get("")
async def history(
    actor: LobbyActor, session: DbSession, offset: Annotated[int, Query(ge=0)] = 0,
) -> ReportPage:
    query = participant_reports(actor.key).order_by(MatchReport.completed_at.desc(), MatchReport.id.desc())
    rows = (await session.scalars(query.offset(offset).limit(PAGE_SIZE + 1))).all()
    return ReportPage(
        reports=[ReportSummary(id=row.id, room_code=row.room_code, completed_at=row.completed_at)
                 for row in rows[:PAGE_SIZE]],
        previous_offset=max(0, offset - PAGE_SIZE) if offset else None,
        next_offset=offset + PAGE_SIZE if len(rows) > PAGE_SIZE else None,
    )


@router.get("/{match_id}", response_class=FileResponse)
async def report(match_id: UUID, actor: LobbyActor, session: DbSession) -> FileResponse:
    match = await session.scalar(participant_reports(actor.key).where(MatchReport.id == match_id))
    if match is None:
        raise ServiceError("Отчёт не найден", 404)
    file = report_path(match_id)
    if not await asyncio.to_thread(file.is_file):
        raise ServiceError("Файл отчёта недоступен", 404)
    return FileResponse(file, media_type="text/plain; charset=utf-8", headers={"Cache-Control": "private, no-store"})
