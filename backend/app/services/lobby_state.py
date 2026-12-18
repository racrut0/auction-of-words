import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.models.game import GameStatus
from app.schemas.lobby import LobbyResultsDto, LobbySettings, RoundScores


@dataclass
class Player:
    id: int
    actor_key: str | None
    participant_key: str
    account_id: int | None
    nick: str
    balance: int
    ready: bool = False
    turn_position: int | None = None
    avatar_url: str | None = None


@dataclass
class Lot:
    id: int
    number: int
    letter: str
    bids: dict[int, int] = field(default_factory=dict)
    closed: bool = False
    winner_player_id: int | None = None
    winning_amount: int | None = None


@dataclass
class Round:
    number: int
    letters: list[str]
    phase_ends_at: datetime | None = None
    lots: list[Lot] = field(default_factory=list)
    submissions: dict[int, list[str]] = field(default_factory=dict)
    results: LobbyResultsDto | None = None
    completed_at: datetime | None = None
    stats_retry_at: datetime | None = None


@dataclass
class Rematch:
    expires_at: datetime
    leader_id: int | None
    waiting_ends_at: datetime | None = None
    accepted: set[int] = field(default_factory=set)
    declined: set[int] = field(default_factory=set)
    next_code: str | None = None


@dataclass
class Lobby:
    id: int
    code: str
    settings: LobbySettings
    words: list[str]
    last_seen_at: datetime
    match_id: UUID = field(default_factory=uuid4)
    status: GameStatus = GameStatus.LOBBY
    players: list[Player] = field(default_factory=list)
    round: Round | None = None
    total_points: dict[int, float] = field(default_factory=dict)
    round_scores: list[RoundScores] = field(default_factory=list)
    round_reports: list[str] = field(default_factory=list)
    finished_at: datetime | None = None
    rematch: Rematch | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
