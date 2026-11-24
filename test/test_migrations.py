"""Prove Alembic upgrade/downgrade path (not metadata.create_all)."""

import asyncio
import hashlib
import os

import pytest
import pytest_asyncio
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.access import RESOURCES
from app.models import Permission, Role, RolePermission
from test.conftest import ROOT, TestSessionLocal, alembic_config, reset_schema
from test.helpers import TEACHER_ROLE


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


# sha256 wszystkich rewizji. Wypuszczonych na main się nie edytuje, bo baza prod mogła je już wykonać:
# zmiana schematu albo seeda = nowa rewizja. Hash można poprawić tylko rewizji, która nie trafiła na main.
FROZEN_REVISIONS = {
    "873df25614ea_initial_schema.py": "918a75c9878c3b85a3c8729976f1e7b1dfa58fab317e1baa582633e84af619aa",
    "c4f1a2b9d7e3_rbac_seed.py": "eef2c1c434443182c57c44abd5515bfadca9f003b0546ffdeadee0ffe05dc189",
    "5b8e3d1f0a27_refresh_tokens.py": "9a49ed8fd7b11e63af0802bbf39f9422da008c4f42fb37c3f619543afd05a4f2",
    "e7a9c3d5b1f4_verify_existing_users.py": "58a2fac3035ca979a5c65ae3de059c294976a7860cb1490734446551689b9425",
    "9d2f6a8c4e11_catalog_and_testimonials.py": "d5ec992affe03939e3275239101b3c20c5b622ed2b29005840f429e502474435",
    "b3d7e1f40c92_write_permissions.py": "71a33574ee699166344a955194875f7d4be8ef04652dcde6a24160810f32e616",
}


def test_every_migration_is_frozen():
    assert {path.name for path in (ROOT / "alembic" / "versions").glob("*.py")} == set(FROZEN_REVISIONS)


@pytest.mark.parametrize("filename", FROZEN_REVISIONS)
def test_released_migration_not_edited(filename):
    # read_text normalizuje końce linii, więc checkout na Windows daje ten sam hash
    source = (ROOT / "alembic" / "versions" / filename).read_text(encoding="utf-8")
    assert hashlib.sha256(source.encode()).hexdigest() == FROZEN_REVISIONS[filename], (
        f"{filename} is already released, add a new revision instead"
    )


@pytest.mark.asyncio
async def test_rbac_seed_matches_code():
    """Po upgrade head rola teacher ma w bazie każde uprawnienie, o które pyta kod (app/access.py)."""
    async with TestSessionLocal() as session:
        teacher = set(
            await session.scalars(
                select(Permission.name)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .join(Role, Role.id == RolePermission.role_id)
                .where(Role.name == TEACHER_ROLE)
            )
        )
    assert {resource.permission for resource in RESOURCES.values()} <= teacher


@pytest.mark.asyncio
async def test_write_permissions_rename_keeps_roles(clean_migrate_db):
    """*.create -> *.write i z powrotem: rola teacher nie gubi uprawnień."""
    cfg = alembic_config(MIGRATE_DATABASE_URL)

    async def teacher_permissions():
        engine = create_async_engine(MIGRATE_DATABASE_URL)
        async with engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT p.name FROM permissions p JOIN role_permissions rp ON rp.permission_id = p.id "
                    "JOIN roles r ON r.id = rp.role_id WHERE r.name = 'teacher'"
                )
            )
            names = set(rows.scalars())
        await engine.dispose()
        return names

    resources = ["organization", "course", "exam", "question", "student_group"]
    for step, target, suffix in [
        (command.upgrade, "9d2f6a8c4e11", "create"),
        (command.upgrade, "b3d7e1f40c92", "write"),
        (command.downgrade, "9d2f6a8c4e11", "create"),
    ]:
        await asyncio.to_thread(step, cfg, target)
        assert await teacher_permissions() == {f"{resource}.{suffix}" for resource in resources}
