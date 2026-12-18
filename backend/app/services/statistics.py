from collections.abc import Set
from itertools import groupby
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.models.game import Game, GameStatus, PlayerState
from app.models.lobby import Lobby, LobbyPlayer
from app.models.lobby_round import LobbyRound
from app.models.statistics import PlayerStats, RecordedMatch
from app.models.user import User
from app.schemas.profile import ProfileStats
from app.services.match_reports import CompletedMatchReport, store_report


async def profile_stats(session: AsyncSession, user_id: int | None) -> ProfileStats:
    stats = await session.get(PlayerStats, user_id) if user_id is not None else None
    if stats is None or stats.games_played == 0:
        return ProfileStats()
    return ProfileStats(
        games_played=stats.games_played,
        games_won=stats.games_won,
        win_rate=round(100.0 * stats.games_won / stats.games_played, 1),
        best_score=stats.best_score,
    )


async def store_match(
    session: AsyncSession, match_id: UUID, scores: dict[int, float], winners: set[int]
) -> None:
    if not scores:
        return
    recorded = await session.scalar(
        insert(RecordedMatch).values(id=match_id).on_conflict_do_nothing().returning(RecordedMatch.id)
    )
    if recorded is None:
        return

    existing = await session.scalars(
        select(User.id).where(User.id.in_(scores)).order_by(User.id).with_for_update(read=True, key_share=True)
    )
    rows = [
        {"user_id": user_id, "games_played": 1, "games_won": int(user_id in winners), "best_score": scores[user_id]}
        for user_id in existing
    ]
    if rows:
        entry = insert(PlayerStats).values(rows)
        await session.execute(entry.on_conflict_do_update(
            index_elements=[PlayerStats.user_id],
            set_={
                "games_played": PlayerStats.games_played + entry.excluded.games_played,
                "games_won": PlayerStats.games_won + entry.excluded.games_won,
                "best_score": func.greatest(PlayerStats.best_score, entry.excluded.best_score),
            },
        ))


async def record_match(
    match_id: UUID, scores: dict[int, float], winners: set[int], report: CompletedMatchReport | None = None,
) -> None:
    if scores or report is not None:
        async with SessionLocal.begin() as session:
            await store_match(session, match_id, scores, winners)
            if report is not None:
                await store_report(session, match_id, report)


async def import_old_statistics(session: AsyncSession, tables: Set[str]) -> None:
    if {"games", "player_states"} <= tables:
        states = await session.execute(
            select(PlayerState.game_id, PlayerState.user_id, PlayerState.score)
            .join(Game, Game.id == PlayerState.game_id)
            .where(Game.status == GameStatus.FINISHED)
            .order_by(PlayerState.game_id)
        )
        for game_id, players in groupby(states, key=lambda row: row.game_id):
            scores = {row.user_id: row.score for row in players}
            best = max(scores.values())
            await store_match(session, uuid5(NAMESPACE_URL, f"word-auction/game/{game_id}"),
                              scores, {user_id for user_id, score in scores.items() if score == best})

    if {"lobbies", "lobby_rounds", "lobby_players"} <= tables:
        rows = await session.execute(
            select(Lobby.id, LobbyRound.results, LobbyPlayer.id, LobbyPlayer.account_id)
            .join(LobbyRound, (LobbyRound.lobby_id == Lobby.id) & (LobbyRound.number == Lobby.current_round))
            .join(LobbyPlayer, LobbyPlayer.lobby_id == Lobby.id)
            .where(Lobby.status == GameStatus.FINISHED, LobbyPlayer.account_id.is_not(None))
            .order_by(Lobby.id)
        )
        for lobby_id, players in groupby(rows, key=lambda row: row[0]):
            members = list(players)
            results = members[0][1]
            if not isinstance(results, dict):
                continue
            accounts = {player_id: user_id for _, _, player_id, user_id in members}
            scores = {
                accounts[result["player_id"]]: result["total_points"]
                for result in results.get("players", []) if result["player_id"] in accounts
            }
            winners = {accounts[player_id] for player_id in results.get("winner_ids", []) if player_id in accounts}
            await store_match(session, uuid5(NAMESPACE_URL, f"word-auction/lobby/{lobby_id}"), scores, winners)
