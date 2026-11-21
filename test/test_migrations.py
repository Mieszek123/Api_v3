"""Prove Alembic upgrade/downgrade path (not metadata.create_all)."""

import os
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]

MIGRATE_DATABASE_URL = os.environ.get(
    "MIGRATE_DATABASE_URL",
    "postgresql+asyncpg://app:app@localhost:5432/api_migrate",
)


def _alembic_config(database_url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


async def _reset_schema(database_url: str) -> None:
    engine = create_async_engine(database_url)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


async def _table_names(database_url: str) -> set[str]:
    engine = create_async_engine(database_url)

    def _names(sync_conn):
        return set(inspect(sync_conn).get_table_names())

    async with engine.connect() as conn:
        names = await conn.run_sync(_names)
    await engine.dispose()
    return names


@pytest_asyncio.fixture
async def clean_migrate_db():
    os.environ.setdefault("SECRET", "test-secret-for-migrations")
    os.environ["DATABASE_URL"] = MIGRATE_DATABASE_URL
    await _reset_schema(MIGRATE_DATABASE_URL)
    yield
    await _reset_schema(MIGRATE_DATABASE_URL)


@pytest.mark.asyncio
async def test_alembic_upgrade_and_downgrade(clean_migrate_db):
    cfg = _alembic_config(MIGRATE_DATABASE_URL)

    command.upgrade(cfg, "head")

    tables = await _table_names(MIGRATE_DATABASE_URL)
    expected = {
        "alembic_version",
        "users",
        "roles",
        "permissions",
        "organizations",
        "courses",
        "questions",
        "exams",
        "exam_instances",
        "answers",
        "printing_jobs",
    }
    missing = expected - tables
    assert not missing, f"missing tables after upgrade: {sorted(missing)}"

    engine = create_async_engine(MIGRATE_DATABASE_URL)
    async with engine.connect() as conn:
        version = (
            await conn.execute(text("SELECT version_num FROM alembic_version"))
        ).scalar_one()
    await engine.dispose()
    assert version == "873df25614ea"

    command.downgrade(cfg, "base")
    tables_after = await _table_names(MIGRATE_DATABASE_URL)
    leftover = tables_after - {"alembic_version"}
    assert not leftover, f"tables left after downgrade: {sorted(leftover)}"
