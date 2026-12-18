from fastapi import APIRouter

from app.api.deps import DbSession, LobbyActor
from app.schemas.lobby import (
    BidRequest, CreateLobbyRequest, LobbyRoom, LobbySummary, ReadyRequest, RoundRequest, SubmitWordsRequest,
)
from app.services import lobbies
from app.schemas.profile import PlayerProfileDto
from app.services.avatars import avatar_url
from app.services.statistics import profile_stats


router = APIRouter(prefix="/lobbies", tags=["lobbies"])


@router.get("")
async def list_lobbies(actor: LobbyActor) -> list[LobbySummary]:
    return lobbies.list_lobbies(actor)


@router.post("", status_code=201)
async def create_lobby(request: CreateLobbyRequest, actor: LobbyActor, session: DbSession) -> LobbyRoom:
    return lobbies.create_lobby(actor, request, await avatar_url(session, actor.account_id))


@router.get("/{code}")
async def lobby_room(code: str, actor: LobbyActor) -> LobbyRoom:
    return lobbies.get_room(actor, code)


@router.post("/{code}/join")
async def join_lobby(code: str, actor: LobbyActor, session: DbSession) -> LobbyRoom:
    return await lobbies.join_lobby(actor, code, await avatar_url(session, actor.account_id))


@router.get("/{code}/players/{player_id}/profile", response_model=PlayerProfileDto)
async def player_profile(code: str, player_id: int, actor: LobbyActor, session: DbSession) -> PlayerProfileDto:
    player = lobbies.player_in_room(actor, code, player_id)
    stats = await profile_stats(session, player.account_id)
    return PlayerProfileDto(
        username=player.nick, guest=player.account_id is None,
        avatar_url=await avatar_url(session, player.account_id), **stats.model_dump(),
    )


@router.put("/{code}/ready")
async def set_ready(code: str, request: ReadyRequest, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.set_ready(actor, code, request.ready)


@router.post("/{code}/start")
async def start_game(code: str, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.start_game(actor, code)


@router.put("/{code}/auction/bid")
async def submit_bid(code: str, request: BidRequest, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.change_bid(actor, code, request.lot_id, request.amount)


@router.delete("/{code}/auction/bid/{lot_id}")
async def cancel_bid(code: str, lot_id: int, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.change_bid(actor, code, lot_id, None)


@router.post("/{code}/words")
async def submit_words(code: str, request: SubmitWordsRequest, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.submit_words(actor, code, request.round_number, request.words)


@router.post("/{code}/round/next")
async def next_round(code: str, request: RoundRequest, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.next_round(actor, code, request.round_number)


@router.post("/{code}/rematch")
async def accept_rematch(code: str, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.accept_rematch(actor, code)


@router.delete("/{code}/rematch")
async def cancel_rematch(code: str, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.cancel_rematch(actor, code)


@router.post("/{code}/rematch/lead")
async def claim_rematch(code: str, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.claim_rematch(actor, code)


@router.post("/{code}/rematch/lobby", status_code=201)
async def create_rematch_lobby(code: str, request: CreateLobbyRequest, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.create_rematch_lobby(actor, code, request)


@router.delete("/membership")
async def leave_current_lobby(actor: LobbyActor) -> dict[str, bool]:
    await lobbies.leave_lobby(actor)
    return {"ok": True}


@router.delete("/{code}/players/me")
async def leave_lobby(code: str, actor: LobbyActor) -> dict[str, bool]:
    await lobbies.leave_lobby(actor, code)
    return {"ok": True}


@router.delete("/{code}/players/{player_id}")
async def remove_player(code: str, player_id: int, actor: LobbyActor) -> LobbyRoom:
    return await lobbies.remove_player(actor, code, player_id)
