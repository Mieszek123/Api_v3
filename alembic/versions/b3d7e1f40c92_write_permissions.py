"""write_permissions: uprawnienia *.create obejmują też zmianę i usuwanie, więc nazywają się *.write

Revision ID: b3d7e1f40c92
Revises: 9d2f6a8c4e11
Create Date: 2026-11-24 12:00:00

Zmienia się tylko nazwa i opis; id zostają, więc przypisania do ról też.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b3d7e1f40c92'
down_revision: Union[str, Sequence[str], None] = '9d2f6a8c4e11'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# zasób -> opis w dopełniaczu
RESOURCES = {
    "organization": "organizacji",
    "course": "kursów",
    "exam": "egzaminów",
    "question": "pytań",
    "student_group": "grup uczniów",
}


def rename(old: str, new: str, description: str) -> None:
    for resource, label in RESOURCES.items():
        op.get_bind().execute(
            sa.text("UPDATE permissions SET name = :new, description = :d WHERE name = :old"),
            {"old": f"{resource}.{old}", "new": f"{resource}.{new}", "d": f"{description} {label}"},
        )


def upgrade() -> None:
    rename("create", "write", "Tworzenie, zmiana i usuwanie")


def downgrade() -> None:
    rename("write", "create", "Tworzenie")
