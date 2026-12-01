from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.lobby import LobbyPlayer
from app.models.lobby_auction import LobbyAuctionBid, LobbyAuctionLot
from app.models.lobby_round import LobbyRound


PREMIUM_LETTERS = frozenset("ЖФЦЧШЩЪЫЬЭЮ")


def minimum_bid(letter: str) -> int:
    return 10 if letter in PREMIUM_LETTERS else 5


async def round_lots(session: AsyncSession, lobby_id: int, round_number: int) -> Sequence[LobbyAuctionLot]:
    lots = await session.scalars(
        select(LobbyAuctionLot)
        .where(LobbyAuctionLot.lobby_id == lobby_id, LobbyAuctionLot.round_number == round_number)
        .order_by(LobbyAuctionLot.number)
    )
    return lots.all()


def open_auction(
    session: AsyncSession, round_: LobbyRound, now: datetime, existing: Sequence[LobbyAuctionLot] = (),
) -> None:
    ends_at = now + timedelta(seconds=settings.game_auction_round_seconds)
    round_.phase_ends_at = ends_at
    by_number = {lot.number: lot for lot in existing}
    for number, letter in enumerate(round_.letters, start=1):
        lot = by_number.get(number)
        if lot is None:
            session.add(LobbyAuctionLot(
                lobby_id=round_.lobby_id, round_number=round_.number, number=number,
                letter=letter, ends_at=ends_at,
            ))
        elif lot.closed_at is None:
            lot.ends_at = ends_at


async def close_auction(session: AsyncSession, round_: LobbyRound, now: datetime) -> None:
    lots = [lot for lot in await round_lots(session, round_.lobby_id, round_.number) if lot.closed_at is None]
    if not lots:
        return
    bids = await session.execute(
        select(LobbyAuctionBid.lot_id, LobbyPlayer, LobbyAuctionBid.amount)
        .join(LobbyPlayer, LobbyAuctionBid.player_id == LobbyPlayer.id)
        .where(LobbyAuctionBid.lot_id.in_([lot.id for lot in lots]), LobbyPlayer.actor_key.is_not(None))
        .order_by(
            LobbyAuctionBid.lot_id, LobbyAuctionBid.amount.desc(),
            LobbyPlayer.turn_position.asc().nulls_last(), LobbyPlayer.id,
        )
    )
    winners: dict[int, tuple[LobbyPlayer, int]] = {}
    for lot_id, player, amount in bids:
        winners.setdefault(lot_id, (player, amount))
    for lot in lots:
        winner = winners.get(lot.id)
        if winner is not None:
            player, amount = winner
            player.balance -= amount
            lot.winner_player_id = player.id
            lot.winning_amount = amount
        lot.closed_at = now
