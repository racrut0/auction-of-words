from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_AUCTION_GROUP_SECONDS = 20
MAX_AUCTION_GROUP_SECONDS = 120
REMATCH_SECONDS = 30


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Word Auction API"
    debug: bool = False

    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5433/wordauction"
    )

    jwt_secret: str = "change-me-in-production-very-long-secret-key-please-1234567890"
    jwt_expiration_minutes: int = 1440
    jwt_algorithm: str = "HS256"

    frontend_url: AnyHttpUrl = AnyHttpUrl("http://localhost:5173")
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""

    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8080",
    ]

    game_letters_per_auction: int = Field(default=16, ge=2, le=60)
    game_build_timeout_seconds: int = Field(default=40, ge=1)
    game_results_seconds: int = Field(default=15, ge=1)
    lobby_idle_seconds: int = Field(default=1800, ge=1)
    game_idle_seconds: int = Field(default=900, ge=1)
    game_summary_seconds: int = Field(default=900, ge=1)
    match_reports_dir: Path = Path(__file__).resolve().parents[1] / "match-reports"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
