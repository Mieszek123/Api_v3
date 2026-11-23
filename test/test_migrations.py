"""Prove Alembic upgrade/downgrade path (not metadata.create_all)."""

import asyncio
import os

import pytest
import pytest_asyncio
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from test.conftest import alembic_config, reset_schema


MIGRATE_DATABASE_URL = os.environ.get(
    "MIGRATE_DATABASE_URL",
    "postgresql+asyncpg://app:app@localhost:5432/api_migrate",
)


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
    await reset_schema(MIGRATE_DATABASE_URL)
    yield
    await reset_schema(MIGRATE_DATABASE_URL)


@pytest.mark.asyncio
async def test_alembic_upgrade_and_downgrade(clean_migrate_db):
    cfg = alembic_config(MIGRATE_DATABASE_URL)

    # alembic/env.py robi asyncio.run(), a test już działa w pętli asyncio, więc migracje w osobnym wątku
    await asyncio.to_thread(command.upgrade, cfg, "head")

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
    assert version == ScriptDirectory.from_config(cfg).get_current_head()

    await asyncio.to_thread(command.downgrade, cfg, "base")
    tables_after = await _table_names(MIGRATE_DATABASE_URL)
    leftover = tables_after - {"alembic_version"}
    assert not leftover, f"tables left after downgrade: {sorted(leftover)}"
