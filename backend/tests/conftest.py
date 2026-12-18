import os

# Тестовая БД должна быть выбрана до импорта приложения.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5433/wordauction_test",
)

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import Base, engine, init_models
from app.main import app
from app.services import lobbies


@pytest.fixture(autouse=True)
async def reset_database(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "match_reports_dir", tmp_path / "reports")
    lobbies.rooms.clear()
    lobbies.memberships.clear()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await init_models()
    yield
    lobbies.rooms.clear()
    lobbies.memberships.clear()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
