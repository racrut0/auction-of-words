from datetime import datetime

from app.schemas.lobby import RematchDto, RematchPlayerDto
from app.services.lobby_state import Lobby, Player, Rematch


def can_create(rematch: Rematch, player: Player, now: datetime) -> bool:
    return (
        rematch.next_code is None and player.id == rematch.leader_id
        and player.id in rematch.accepted
        and rematch.waiting_ends_at is not None and now < rematch.waiting_ends_at
    )


def can_claim(rematch: Rematch, player: Player, now: datetime) -> bool:
    return (
        rematch.next_code is None and player.id in rematch.accepted and player.id != rematch.leader_id
        and (rematch.leader_id is None or (
            rematch.waiting_ends_at is not None and now >= rematch.waiting_ends_at
        ))
    )


def decline_rematch(rematch: Rematch, player_id: int) -> None:
    rematch.accepted.discard(player_id)
    rematch.declined.add(player_id)
    if rematch.leader_id == player_id:
        rematch.leader_id = None


def rematch_view(lobby: Lobby, member: Player, member_room: str | None, now: datetime) -> RematchDto | None:
    rematch = lobby.rematch
    if rematch is None:
        return None
    destination = rematch.next_code if rematch.next_code and member_room == rematch.next_code else None
    players = []
    for player in lobby.players:
        if player.id in rematch.declined or player.actor_key is None:
            status = "declined"
        elif player.id in rematch.accepted:
            status = "accepted"
        else:
            status = "pending"
        players.append(RematchPlayerDto(id=player.id, nick=player.nick, avatar_url=player.avatar_url, status=status))
    return RematchDto(
        expires_at=rematch.expires_at, waiting_ends_at=rematch.waiting_ends_at, server_time=now,
        leader_id=rematch.leader_id, players=players,
        waiting=member.id in rematch.accepted and member_room == lobby.code and destination is None,
        can_create=can_create(rematch, member, now), can_claim=can_claim(rematch, member, now),
        destination_code=destination,
    )
