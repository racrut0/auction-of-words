from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MatchReport(Base):
    __tablename__ = "match_reports"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    room_code: Mapped[str] = mapped_column(String(6))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MatchReportParticipant(Base):
    __tablename__ = "match_report_participants"

    actor_key: Mapped[str] = mapped_column(String(48), primary_key=True)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("match_reports.id", ondelete="CASCADE"), primary_key=True)
