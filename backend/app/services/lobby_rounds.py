import asyncio
import logging
import random
from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import SQLAlchemyError

from app.config import REMATCH_SECONDS, settings
from app.core.errors import ServiceError
from app.models.game import GameStatus
from app.schemas.lobby import LobbyResultsDto, PlayerRoundResult, RoundScores, ScoredWord
from app.services.lobby_auction import close_lot_group, inventory, open_lot_group
from app.services.lobby_state import Lobby, Rematch, Round
from app.services.match_reports import final_report, round_report
from app.services.statistics import record_match


logger = logging.getLogger(__name__)


def round_letters(words: list[str], player_count: int) -> list[str]:
    candidates = sorted(set(words), key=lambda word: (len(word), word))
    limit = max(settings.game_letters_per_auction, len(candidates[0]))
    target_count = 0
    available = limit
    for word in candidates[:player_count]:
        if len(word) > available:
            break
        available -= len(word)
        target_count += 1

    letters = []
    for remaining_targets in range(target_count, 0, -1):
        remaining = limit - len(letters)
        reserved_count = remaining_targets - 1
        reserved = sum(map(len, candidates[:reserved_count]))
        replacement = len(candidates[reserved_count])
        # После выбора должно остаться место для остальных целых слов.
        fitting = [
            word for index, word in enumerate(candidates)
            if reserved + (replacement if index < reserved_count else len(word)) <= remaining
        ]
        if target_count == 1:
            longest = len(fitting[-1])
            fitting = [word for word in fitting if len(word) == longest]
        chosen = random.choice(fitting)
        letters.extend(chosen)
        candidates.remove(chosen)

    while len(letters) < limit:
        remaining = limit - len(letters)
        fitting = [word for word in words if len(word) <= remaining]
        if not fitting:
            letters.extend(random.choices("".join(words), k=remaining))
            break
        letters.extend(random.choice(fitting))
    random.shuffle(letters)
    return letters


def start_round(lobby: Lobby, number: int, now: datetime) -> None:
    player_count = sum(player.actor_key is not None for player in lobby.players)
    round_ = Round(number, round_letters(lobby.words, max(2, player_count)))
    open_lot_group(round_, now, lobby.settings.auction_group_seconds)
    lobby.round = round_
    lobby.status = GameStatus.AUCTION


def validate_words(words: list[str], bank: list[str], letters: list[str]) -> list[str]:
    normalized = [word.strip().upper().replace("Ё", "Е") for word in words]
    if len(set(normalized)) != len(normalized):
        raise ServiceError("Каждое слово можно выбрать один раз", 400)
    if not set(normalized).issubset(bank):
        raise ServiceError("Можно отправлять только слова из банка", 400)
    if Counter("".join(normalized)) - Counter(letters):
        raise ServiceError("Для выбранных слов не хватает букв", 400)
    return normalized


def score_round(lobby: Lobby, round_: Round, final: bool) -> LobbyResultsDto:
    counts = Counter(word for words in round_.submissions.values() for word in words)
    first = next((player_id for player_id, words in round_.submissions.items() if words), None)
    results = []
    for player in lobby.players:
        words = [
            ScoredWord(word=word, points=len(word) ** 2 * (2 if counts[word] == 1 else 1), unique=counts[word] == 1)
            for word in round_.submissions.get(player.id, [])
        ]
        unused = len(inventory(round_, player.id)) - sum(len(word.word) for word in words)
        penalty = unused * lobby.settings.letter_penalty
        first_bonus = 10 if player.id == first else 0
        points = sum(word.points for word in words) + first_bonus - penalty
        coin_bonus = player.balance / 2 if final else 0
        results.append(PlayerRoundResult(
            player_id=player.id, nick=player.nick, words=words, first_bonus=first_bonus,
            unused_letters=unused, letter_penalty=penalty, round_points=points,
            coin_bonus=coin_bonus, total_points=lobby.total_points.get(player.id, 0) + points + coin_bonus,
        ))

    results.sort(key=lambda entry: -(entry.total_points if final else entry.round_points))
    winner_ids = []
    if final:
        active = {player.id for player in lobby.players if player.actor_key is not None}
        eligible = [entry for entry in results if entry.player_id in active]
        if eligible:
            winner_ids = [entry.player_id for entry in eligible if entry.total_points == eligible[0].total_points]
    return LobbyResultsDto(players=results, winner_ids=winner_ids)


async def complete_building(lobby: Lobby, round_: Round, now: datetime) -> bool:
    final = round_.number == lobby.settings.rounds
    if round_.results is None:
        if now < round_.phase_ends_at and any(
            player.actor_key is not None and player.id not in round_.submissions for player in lobby.players
        ):
            return False
        round_.results = score_round(lobby, round_, final)
        round_.completed_at = now

    if final:
        if round_.stats_retry_at is not None and now < round_.stats_retry_at:
            return False
        accounts = {player.id: player.account_id for player in lobby.players if player.account_id is not None}
        scores = {
            accounts[result.player_id]: result.total_points
            for result in round_.results.players if result.player_id in accounts
        }
        winners = {accounts[player_id] for player_id in round_.results.winner_ids if player_id in accounts}
        report = final_report(lobby, round_, round_report(lobby, round_))
        try:
            async with asyncio.timeout(3):
                await record_match(lobby.match_id, scores, winners, report)
        except (SQLAlchemyError, OSError, TimeoutError):
            logger.exception("Не удалось сохранить итоги партии %s", lobby.code)
            round_.stats_retry_at = datetime.now(timezone.utc) + timedelta(seconds=3)
            return False
        lobby.finished_at = datetime.now(timezone.utc)
        lobby.rematch = Rematch(
            expires_at=lobby.finished_at + timedelta(seconds=REMATCH_SECONDS),
            leader_id=next((player.id for player in lobby.players if player.actor_key is not None), None),
        )
        lobby.status = GameStatus.FINISHED
        round_.phase_ends_at = None
    else:
        lobby.round_reports.append(round_report(lobby, round_))
        lobby.status = GameStatus.ROUND_RESULTS
        round_.phase_ends_at = now + timedelta(seconds=settings.game_results_seconds)
    lobby.total_points = {result.player_id: result.total_points for result in round_.results.players}
    lobby.round_scores.append(RoundScores(
        number=round_.number,
        points={result.player_id: result.round_points for result in round_.results.players},
    ))
    return True


async def advance_due(lobby: Lobby, now: datetime) -> bool:
    round_ = lobby.round
    if round_ is None or round_.phase_ends_at is None:
        return False
    if round_.stats_retry_at is not None and lobby.status == GameStatus.BUILDING:
        return await complete_building(lobby, round_, now)
    if now < round_.phase_ends_at:
        return False
    if lobby.status == GameStatus.AUCTION:
        close_lot_group(round_, lobby.players)
        if not open_lot_group(round_, now, lobby.settings.auction_group_seconds):
            lobby.status = GameStatus.BUILDING
            round_.phase_ends_at = now + timedelta(seconds=settings.game_build_timeout_seconds)
        return True
    if lobby.status == GameStatus.BUILDING:
        return await complete_building(lobby, round_, now)
    if lobby.status == GameStatus.ROUND_RESULTS:
        start_round(lobby, round_.number + 1, now)
        return True
    return False
