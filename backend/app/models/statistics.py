from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PlayerStats(Base):
    __tablename__ = "player_stats"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    games_played: Mapped[int]
    games_won: Mapped[int]
    best_score: Mapped[float]


class RecordedMatch(Base):
    __tablename__ = "recorded_matches"

    id: Mapped[UUID] = mapped_column(primary_key=True)
