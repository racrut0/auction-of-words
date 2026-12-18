import asyncio
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.match_report import MatchReport, MatchReportParticipant
from app.services.lobby_auction import inventory
from app.services.lobby_state import Lobby, Round


@dataclass(frozen=True)
class CompletedMatchReport:
    room_code: str
    completed_at: datetime
    participant_keys: tuple[str, ...]
    text: str


def round_report(lobby: Lobby, round_: Round) -> str:
    lines = [f"Раунд {round_.number}", f"Буквы на аукционе: {' '.join(round_.letters)}"]
    for result in round_.results.players:
        words = ", ".join(f"{word.word} (+{word.points})" for word in result.words) or "нет"
        letters = " ".join(inventory(round_, result.player_id)) or "нет"
        lines.extend((
            f"{player_label(lobby, result.player_id)}: {result.round_points} очков",
            f"  Купленные буквы: {letters}. Слова: {words}",
            f"  Бонус за первое завершение: {result.first_bonus}. Штраф за буквы: {result.letter_penalty}",
        ))
    return "\n".join(lines)


def player_label(lobby: Lobby, player_id: int) -> str:
    index, player = next((index, p) for index, p in enumerate(lobby.players, 1) if p.id == player_id)
    return f"{' '.join(player.nick.split())} (игрок {index})"


def final_report(lobby: Lobby, round_: Round, last_round: str) -> CompletedMatchReport:
    results = round_.results
    winners = ", ".join(player_label(lobby, player_id) for player_id in results.winner_ids) or "нет"
    header = "\n".join((
        "Аукцион слов",
        f"Партия {lobby.code}",
        f"Завершена: {round_.completed_at:%d.%m.%Y %H:%M} UTC",
        f"Победители: {winners}",
    ))
    totals = ["Итоговый счёт"]
    for player in results.players:
        totals.append(
            f"{player_label(lobby, player.player_id)}: {player.total_points:g} очков "
            f"(бонус за монеты: {player.coin_bonus:g})"
        )
    return CompletedMatchReport(
        lobby.code, round_.completed_at,
        tuple(dict.fromkeys(player.participant_key for player in lobby.players)),
        "\n\n".join((header, "\n".join(totals), *lobby.round_reports, last_round)) + "\n",
    )


def report_path(match_id: UUID) -> Path:
    return settings.match_reports_dir / f"{match_id}.txt"


def write_report(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8-sig") as file:
            temporary = Path(file.name)
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


async def store_report(session: AsyncSession, match_id: UUID, report: CompletedMatchReport) -> None:
    saved = await session.scalar(
        insert(MatchReport).values(id=match_id, room_code=report.room_code, completed_at=report.completed_at)
        .on_conflict_do_nothing().returning(MatchReport.id)
    )
    if saved is not None:
        await session.execute(insert(MatchReportParticipant).values([
            {"actor_key": key, "match_id": match_id} for key in report.participant_keys
        ]))
        await asyncio.to_thread(write_report, report_path(match_id), report.text)


def participant_reports(actor_key: str):
    return select(MatchReport).join(MatchReportParticipant).where(MatchReportParticipant.actor_key == actor_key)
