from datetime import datetime, timedelta
from itertools import count

from app.services.lobby_state import Lot, Player, Round


PREMIUM_LETTERS = frozenset("ЖФЦЧШЩЪЫЬЭЮ")
LOTS_PER_GROUP = 4
lot_ids = count(1)


def minimum_bid(letter: str, base: int) -> int:
    return base * 2 if letter in PREMIUM_LETTERS else base


def open_lot_group(round_: Round, now: datetime, seconds: int) -> bool:
    offset = len(round_.lots)
    letters = round_.letters[offset:offset + LOTS_PER_GROUP]
    if not letters:
        return False

    round_.lots.extend(
        Lot(id=next(lot_ids), number=number, letter=letter)
        for number, letter in enumerate(letters, start=offset + 1)
    )
    round_.phase_ends_at = now + timedelta(seconds=seconds)
    return True


def close_lot_group(round_: Round, players: list[Player]) -> None:
    active = {player.id: player for player in players if player.actor_key is not None}
    for lot in round_.lots:
        if lot.closed:
            continue
        offers = [(active[player_id], amount) for player_id, amount in lot.bids.items() if player_id in active]
        if offers:
            winner, amount = min(offers, key=lambda offer: (-offer[1], offer[0].turn_position, offer[0].id))
            winner.balance -= amount
            lot.winner_player_id = winner.id
            lot.winning_amount = amount
        lot.bids.clear()
        lot.closed = True


def reserved_coins(round_: Round, player_id: int) -> int:
    return sum(lot.bids.get(player_id, 0) for lot in round_.lots if not lot.closed)


def inventory(round_: Round, player_id: int) -> list[str]:
    return [lot.letter for lot in round_.lots if lot.winner_player_id == player_id]
