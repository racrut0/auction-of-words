from collections.abc import AsyncIterator

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(settings.database_url, 
                             pool_pre_ping=True,
                             pool_size = 5,
                             max_overflow = 10,
                             pool_recycle = 1800) # Время жизни соединения

SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_models() -> None:
    from app.models.avatar import UserAvatar
    from app.models.match_report import MatchReport, MatchReportParticipant
    from app.models.statistics import PlayerStats, RecordedMatch
    from app.models.user import User
    from app.services.statistics import import_old_statistics

    async with engine.begin() as connection:
        existing = await connection.run_sync(lambda conn: set(inspect(conn).get_table_names()))
        tables = [
            User.__table__, UserAvatar.__table__, PlayerStats.__table__, RecordedMatch.__table__,
            MatchReport.__table__, MatchReportParticipant.__table__,
        ]
        await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=tables))
        if PlayerStats.__tablename__ not in existing:
            async with AsyncSession(bind=connection) as session:
                await import_old_statistics(session, existing)
                await session.commit()
