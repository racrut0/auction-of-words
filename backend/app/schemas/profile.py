from app.schemas.common import CamelModel


class ProfileStats(CamelModel):
    games_played: int = 0
    games_won: int = 0
    win_rate: float = 0
    best_score: float = 0


class ProfileDto(ProfileStats):
    username: str
    role: str
    email: str | None
    email_confirmed: bool
    avatar_url: str | None = None


class PlayerProfileDto(ProfileStats):
    username: str
    guest: bool
    avatar_url: str | None


class AvatarDto(CamelModel):
    avatar_url: str


class ChangeEmailRequest(CamelModel):
    email: str | None = None
