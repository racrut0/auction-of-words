import asyncio
import re
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from itertools import count

from app.api.deps import LobbyIdentity
from app.config import REMATCH_SECONDS, settings
from app.core.errors import ServiceError
from app.models.game import GameStatus
from app.schemas.lobby import (
    AuctionLotDto, CreateLobbyRequest, LobbyAuctionDto, LobbyBuildingDto, LobbyPlayerDto,
    LobbyRoom, LobbySummary, LotResult,
)
from app.services.lobby_auction import inventory, minimum_bid, reserved_coins
from app.services.lobby_rematch import can_claim, can_create, decline_rematch, rematch_view
from app.services.lobby_rounds import advance_due, complete_building, start_round, validate_words
from app.services.lobby_state import Lobby, Player, Rematch
from app.util.word_bank import default_words


CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LIST_LIMIT = 50
rooms: dict[str, Lobby] = {}
memberships: dict[str, str] = {}
room_ids = count(1)
player_ids = count(1)


def server_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_code(code: str) -> str:
    normalized = code.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{6}", normalized):
        raise ServiceError("Код должен содержать 6 латинских букв или цифр", 400)
    return normalized


def player_for(lobby: Lobby, actor: LobbyIdentity) -> Player | None:
    return next((player for player in lobby.players if player.actor_key == actor.key), None)


def require_player(lobby: Lobby, actor: LobbyIdentity) -> Player:
    player = player_for(lobby, actor)
    if player is None:
        raise ServiceError("Вы не участник этой партии", 403)
    return player


def host_for(lobby: Lobby) -> Player:
    return next(player for player in lobby.players if player.actor_key is not None)


def require_host(lobby: Lobby, actor: LobbyIdentity) -> Player:
    player = require_player(lobby, actor)
    if player is not host_for(lobby):
        raise ServiceError("Это действие доступно только создателю", 403)
    return player


def require_waiting(lobby: Lobby) -> None:
    if lobby.status != GameStatus.LOBBY:
        raise ServiceError("Партия уже началась")


def find_room(code: str) -> Lobby:
    lobby = rooms.get(normalize_code(code))
    if lobby is None:
        raise ServiceError("Лобби не найдено", 404)
    return lobby


@asynccontextmanager
async def locked_room(code: str) -> AsyncIterator[Lobby]:
    lobby = find_room(code)
    async with lobby.lock:
        if rooms.get(lobby.code) is not lobby:
            raise ServiceError("Лобби не найдено", 404)
        yield lobby


def add_player(lobby: Lobby, actor: LobbyIdentity, avatar_url: str | None = None) -> Player:
    if actor.key in memberships:
        raise ServiceError("Сначала нужно выйти из текущей партии")
    player = Player(
        next(player_ids), actor.key, actor.key, actor.account_id, actor.nick, lobby.settings.starting_coins,
        avatar_url=avatar_url,
    )
    lobby.players.append(player)
    memberships[actor.key] = lobby.code
    return player


def remove_room(lobby: Lobby) -> None:
    rooms.pop(lobby.code)
    for player in lobby.players:
        if player.actor_key is not None and memberships.get(player.actor_key) == lobby.code:
            memberships.pop(player.actor_key, None)


def room_view(lobby: Lobby, member: Player) -> LobbyRoom:
    round_ = lobby.round
    now = server_now()
    lobby.last_seen_at = now
    room = LobbyRoom(
        id=lobby.id, code=lobby.code, status=lobby.status,
        current_round=round_.number if round_ else 0,
        creator_id=host_for(lobby).id, my_player_id=member.id, settings=lobby.settings, word_count=len(lobby.words),
        players=[
            LobbyPlayerDto(
                id=p.id, nick=p.nick, ready=p.ready, balance=p.balance,
                turn_position=p.turn_position, left=p.actor_key is None, avatar_url=p.avatar_url,
            )
            for p in lobby.players
        ],
    )
    if round_ is None:
        return room
    if lobby.status in (GameStatus.ROUND_RESULTS, GameStatus.FINISHED):
        room.results = round_.results.model_copy(update={
            "ends_at": round_.phase_ends_at,
            "server_time": now if round_.phase_ends_at else None,
            "round_scores": lobby.round_scores if lobby.status == GameStatus.FINISHED else [],
            "report_id": lobby.match_id if lobby.status == GameStatus.FINISHED else None,
        })
        if lobby.status == GameStatus.FINISHED:
            room.rematch = rematch_view(lobby, member, memberships.get(member.actor_key), now)
        return room

    names = {player.id: player.nick for player in lobby.players}
    history = [
        LotResult(
            number=lot.number, letter=lot.letter, winner_player_id=lot.winner_player_id,
            winner_nick=names.get(lot.winner_player_id), winning_amount=lot.winning_amount,
        )
        for lot in round_.lots if lot.closed
    ]
    if lobby.status == GameStatus.AUCTION:
        reserved = reserved_coins(round_, member.id)
        room.auction = LobbyAuctionDto(
            ends_at=round_.phase_ends_at, server_time=now, lot_count=len(round_.letters),
            lots=[
                AuctionLotDto(
                    id=lot.id, number=lot.number, letter=lot.letter,
                    min_bid=minimum_bid(lot.letter, lobby.settings.minimum_bid),
                    my_bid=lot.bids.get(member.id), closed=lot.closed,
                )
                for lot in round_.lots
            ],
            available_coins=member.balance - reserved, reserved_coins=reserved, closed_lots=history,
        )
    elif lobby.status == GameStatus.BUILDING:
        room.building = LobbyBuildingDto(
            ends_at=round_.phase_ends_at, server_time=now, letters=inventory(round_, member.id),
            word_bank=lobby.words, submitted_words=round_.submissions.get(member.id), closed_lots=history,
        )
    return room


def summarize(lobby: Lobby, is_member: bool) -> LobbySummary:
    return LobbySummary(
        code=lobby.code, status=lobby.status, creator_nick=host_for(lobby).nick,
        player_count=sum(player.actor_key is not None for player in lobby.players),
        max_players=lobby.settings.max_players, is_member=is_member,
    )


def list_lobbies(actor: LobbyIdentity) -> list[LobbySummary]:
    own = memberships.get(actor.key)
    summaries = [summarize(rooms[own], True)] if own else []
    for lobby in reversed(rooms.values()):
        if len(summaries) == LIST_LIMIT:
            break
        if lobby.status == GameStatus.LOBBY and lobby.code != own:
            summaries.append(summarize(lobby, False))
    return summaries


def get_room(actor: LobbyIdentity, code: str) -> LobbyRoom:
    lobby = find_room(code)
    return room_view(lobby, require_player(lobby, actor))


def player_in_room(actor: LobbyIdentity, code: str, player_id: int) -> Player:
    lobby = find_room(code)
    require_player(lobby, actor)
    player = next((p for p in lobby.players if p.id == player_id), None)
    if player is None:
        raise ServiceError("Участник не найден", 404)
    return player


def update_avatar(actor: LobbyIdentity, avatar_url: str) -> None:
    code = memberships.get(actor.key)
    lobby = rooms.get(code) if code else None
    player = player_for(lobby, actor) if lobby else None
    if player:
        player.avatar_url = avatar_url


def new_room(request: CreateLobbyRequest) -> Lobby:
    words = request.words or default_words()
    if min(map(len, words)) > settings.game_letters_per_auction:
        raise ServiceError(
            f"В банке должно быть хотя бы одно слово не длиннее {settings.game_letters_per_auction} букв", 400
        )
    for _ in range(8):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if code not in rooms:
            return Lobby(next(room_ids), code, request.settings, words, server_now())
    raise ServiceError("Не удалось выдать код. Попробуйте ещё раз", 503)


def create_lobby(actor: LobbyIdentity, request: CreateLobbyRequest, avatar_url: str | None = None) -> LobbyRoom:
    lobby = new_room(request)
    player = add_player(lobby, actor, avatar_url)
    rooms[lobby.code] = lobby
    return room_view(lobby, player)


async def join_lobby(actor: LobbyIdentity, code: str, avatar_url: str | None = None) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = player_for(lobby, actor)
        if player is None:
            require_waiting(lobby)
            if len(lobby.players) >= lobby.settings.max_players:
                raise ServiceError("В этом лобби нет свободных мест")
            player = add_player(lobby, actor, avatar_url)
        return room_view(lobby, player)


async def set_ready(actor: LobbyIdentity, code: str, ready: bool) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        require_waiting(lobby)
        player.ready = ready
        return room_view(lobby, player)


async def remove_player(actor: LobbyIdentity, code: str, player_id: int) -> LobbyRoom:
    async with locked_room(code) as lobby:
        host = require_host(lobby, actor)
        require_waiting(lobby)
        player = next((p for p in lobby.players if p.id == player_id), None)
        if player is None:
            raise ServiceError("Участник не найден", 404)
        if player is host:
            raise ServiceError("Создатель не может исключить себя")
        lobby.players.remove(player)
        memberships.pop(player.actor_key, None)
        return room_view(lobby, host)


async def start_game(actor: LobbyIdentity, code: str) -> LobbyRoom:
    async with locked_room(code) as lobby:
        host = require_host(lobby, actor)
        if lobby.status == GameStatus.AUCTION:
            return room_view(lobby, host)
        require_waiting(lobby)
        if len(lobby.players) < 2 or any(not player.ready for player in lobby.players):
            raise ServiceError("Нужны хотя бы два игрока. Все должны подтвердить готовность")
        order = lobby.players.copy()
        if lobby.settings.player_order == "random":
            secrets.SystemRandom().shuffle(order)
        for position, player in enumerate(order, start=1):
            player.turn_position = position
        start_round(lobby, 1, server_now())
        return room_view(lobby, host)


async def change_bid(actor: LobbyIdentity, code: str, lot_id: int, amount: int | None) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        if lobby.status != GameStatus.AUCTION:
            raise ServiceError("Ставку можно сделать во время аукциона")
        round_ = lobby.round
        now = server_now()
        if round_.phase_ends_at <= now:
            await advance_due(lobby, now)
            raise ServiceError("Приём ставок завершён")
        lot = next((item for item in round_.lots if item.id == lot_id and not item.closed), None)
        if lot is None:
            raise ServiceError("Этот лот уже недоступен")

        if amount is None:
            lot.bids.pop(player.id, None)
        else:
            minimum = minimum_bid(lot.letter, lobby.settings.minimum_bid)
            if amount < minimum:
                raise ServiceError(f"Минимальная ставка для этой буквы: {minimum}", 400)
            reserved_elsewhere = reserved_coins(round_, player.id) - lot.bids.get(player.id, 0)
            if reserved_elsewhere + amount > player.balance:
                raise ServiceError("На эту ставку не хватает свободных монет", 400)
            lot.bids[player.id] = amount
        return room_view(lobby, player)


async def submit_words(actor: LobbyIdentity, code: str, round_number: int, words: list[str]) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        round_ = lobby.round
        if lobby.status != GameStatus.BUILDING or round_ is None or round_.number != round_number:
            raise ServiceError("Приём слов для этого раунда закрыт")
        now = server_now()
        if round_.results is not None or now >= round_.phase_ends_at:
            await complete_building(lobby, round_, now)
            raise ServiceError("Время сборки слов закончилось")
        if player.id in round_.submissions:
            raise ServiceError("Слова уже отправлены")
        round_.submissions[player.id] = validate_words(words, lobby.words, inventory(round_, player.id))
        await complete_building(lobby, round_, now)
        return room_view(lobby, player)


async def next_round(actor: LobbyIdentity, code: str, round_number: int) -> LobbyRoom:
    async with locked_room(code) as lobby:
        host = require_host(lobby, actor)
        if lobby.status != GameStatus.ROUND_RESULTS or lobby.round.number != round_number:
            raise ServiceError("Этот раунд уже недоступен")
        start_round(lobby, round_number + 1, server_now())
        return room_view(lobby, host)


def require_rematch(lobby: Lobby) -> Rematch:
    if lobby.rematch is None:
        raise ServiceError("Повтор доступен после завершения партии")
    return lobby.rematch


def move_player(player: Player, destination: Lobby) -> None:
    key = player.actor_key
    memberships.pop(key, None)
    add_player(destination, LobbyIdentity(key, player.nick, player.account_id), player.avatar_url)


async def accept_rematch(actor: LobbyIdentity, code: str) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        rematch = require_rematch(lobby)
        current = memberships.get(actor.key)
        if rematch.next_code and current == rematch.next_code:
            return room_view(lobby, player)
        now = server_now()
        if current != lobby.code or now >= rematch.expires_at:
            raise ServiceError("Время для повторной игры вышло")
        if rematch.next_code:
            async with locked_room(rematch.next_code) as destination:
                if server_now() >= rematch.expires_at:
                    raise ServiceError("Время для повторной игры вышло")
                require_waiting(destination)
                if len(destination.players) >= destination.settings.max_players:
                    raise ServiceError("В новом лобби нет свободных мест")
                move_player(player, destination)
        elif rematch.waiting_ends_at is None:
            rematch.waiting_ends_at = now + timedelta(seconds=REMATCH_SECONDS)
        rematch.declined.discard(player.id)
        rematch.accepted.add(player.id)
        return room_view(lobby, player)


async def cancel_rematch(actor: LobbyIdentity, code: str) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        rematch = require_rematch(lobby)
        if memberships.get(actor.key) == lobby.code:
            decline_rematch(rematch, player.id)
        return room_view(lobby, player)


async def claim_rematch(actor: LobbyIdentity, code: str) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        rematch = require_rematch(lobby)
        now = server_now()
        if memberships.get(actor.key) != lobby.code or not can_claim(rematch, player, now):
            raise ServiceError("Пока нельзя стать лидером")
        rematch.leader_id = player.id
        rematch.waiting_ends_at = now + timedelta(seconds=REMATCH_SECONDS)
        return room_view(lobby, player)


async def create_rematch_lobby(actor: LobbyIdentity, code: str, request: CreateLobbyRequest) -> LobbyRoom:
    async with locked_room(code) as lobby:
        player = require_player(lobby, actor)
        rematch = require_rematch(lobby)
        if rematch.next_code and memberships.get(actor.key) == rematch.next_code:
            return get_room(actor, rematch.next_code)
        if memberships.get(actor.key) != lobby.code or not can_create(rematch, player, server_now()):
            raise ServiceError("Создать лобби может только текущий лидер")
        joining = [
            member for member in lobby.players
            if member is not player and member.id in rematch.accepted and memberships.get(member.actor_key) == lobby.code
        ]
        if len(joining) + 1 > request.settings.max_players:
            raise ServiceError("Выберите больше мест для игроков, согласившихся на повтор")
        destination = new_room(request)
        move_player(player, destination)
        for member in joining:
            move_player(member, destination)
        rooms[destination.code] = destination
        rematch.next_code = destination.code
        return room_view(destination, destination.players[0])


async def leave_lobby(actor: LobbyIdentity, code: str | None = None) -> None:
    if code is None:
        code = memberships.get(actor.key)
    if code is None:
        return
    try:
        async with locked_room(code) as lobby:
            player = player_for(lobby, actor)
            if player is None or memberships.get(actor.key) != lobby.code:
                return
            if lobby.rematch:
                decline_rematch(lobby.rematch, player.id)
            round_ = lobby.round
            saving_results = lobby.status == GameStatus.BUILDING and round_.results is not None
            if not saving_results and not any(p is not player and p.actor_key is not None for p in lobby.players):
                remove_room(lobby)
                return
            now = server_now()
            if lobby.status in (GameStatus.AUCTION, GameStatus.BUILDING):
                await advance_due(lobby, now)
            memberships.pop(actor.key, None)
            if lobby.status == GameStatus.LOBBY:
                lobby.players.remove(player)
            else:
                player.actor_key = None
                if lobby.status == GameStatus.BUILDING:
                    await complete_building(lobby, round_, now)
    except ServiceError as error:
        if error.status_code != 404:
            raise


def expired(lobby: Lobby, now: datetime) -> bool:
    if lobby.finished_at is not None:
        return now >= lobby.finished_at + timedelta(seconds=settings.game_summary_seconds)
    if lobby.status == GameStatus.BUILDING and lobby.round.results is not None:
        return False
    timeout = settings.lobby_idle_seconds if lobby.status == GameStatus.LOBBY else settings.game_idle_seconds
    return now >= lobby.last_seen_at + timedelta(seconds=timeout)


async def advance_room(lobby: Lobby) -> bool:
    async with lobby.lock:
        if rooms.get(lobby.code) is not lobby:
            return False
        now = server_now()
        if expired(lobby, now):
            remove_room(lobby)
            return True
        return await advance_due(lobby, now)


def needs_maintenance(lobby: Lobby, now: datetime) -> bool:
    if expired(lobby, now):
        return True
    if lobby.round is None:
        return False
    next_at = lobby.round.phase_ends_at
    if lobby.status == GameStatus.BUILDING and lobby.round.stats_retry_at:
        next_at = lobby.round.stats_retry_at
    return next_at is not None and next_at <= now


async def advance_due_rooms() -> int:
    now = server_now()
    due = [lobby for lobby in rooms.values() if needs_maintenance(lobby, now)]
    return sum(await asyncio.gather(*(advance_room(lobby) for lobby in due)))


async def run_rounds() -> None:
    while True:
        await advance_due_rooms()
        await asyncio.sleep(0.5)
