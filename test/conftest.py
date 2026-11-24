import asyncio
import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from httpx import ASGITransport, AsyncClient
from sqlalchemy.pool import NullPool

from app.db import get_async_session
from app.app import app
from app.rate_limit import limiter

os.environ.setdefault("SECRET", "test-secret-for-ci")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://app:app@localhost:5432/api_test",
)

# .env dewelopera może mieć console; testy nie zależą od niego
os.environ["MAIL_BACKEND"] = "none"

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://app:app@localhost:5432/api_test",
)

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)

TestSessionLocal = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False
)

ROOT = Path(__file__).resolve().parents[1]


def alembic_config(database_url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["database_url"] = database_url
    return cfg


async def reset_schema(database_url: str) -> None:
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    # schemat z migracji Alembic (to samo co prod), razem z seedem RBAC; czysta baza na każdy test
    await reset_schema(TEST_DATABASE_URL)
    # alembic/env.py robi asyncio.run(), a test już działa w pętli asyncio, więc migracje w osobnym wątku
    await asyncio.to_thread(command.upgrade, alembic_config(TEST_DATABASE_URL), "head")
    yield


@pytest_asyncio.fixture(autouse=True)
async def override_db():

    async def _test_session():
        async with TestSessionLocal() as session:
            yield session

    app.dependency_overrides[get_async_session] = _test_session
    yield
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(autouse=True)
def no_rate_limit():
    # testy rejestrują i logują wielu userów z jednego IP; limiter testuje osobno test_rate_limit.py
    limiter.enabled = False
    limiter.reset()
    yield
    limiter.enabled = True
    limiter.reset()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# resolvery GraphQL biorą sesję z app.db, nie z dependency, więc podmieniamy ją na testową bazę
@pytest.fixture(autouse=True)
def gql_test_db(monkeypatch):
    for name, module in list(sys.modules.items()):
        if name.startswith("app.gql") and hasattr(module, "async_session_maker"):
            monkeypatch.setattr(module, "async_session_maker", TestSessionLocal)
