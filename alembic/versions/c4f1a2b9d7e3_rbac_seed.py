"""rbac_seed: uprawnienia do tworzenia zasobów + rola teacher

Revision ID: c4f1a2b9d7e3
Revises: 873df25614ea
Create Date: 2026-11-23 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4f1a2b9d7e3'
down_revision: Union[str, Sequence[str], None] = '873df25614ea'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# kopia nazw z app/gql/permissions.py (migracja nie importuje kodu aplikacji, bo ten się zmienia)
PERMISSIONS = {
    "organization.create": "Tworzenie organizacji",
    "course.create": "Tworzenie kursów",
    "exam.create": "Tworzenie egzaminów",
    "question.create": "Tworzenie pytań",
    "student_group.create": "Tworzenie grup uczniów",
}
TEACHER = "teacher"


def upgrade() -> None:
    conn = op.get_bind()
    for name, description in PERMISSIONS.items():
        conn.execute(
            sa.text("INSERT INTO permissions (name, description) VALUES (:n, :d) ON CONFLICT (name) DO NOTHING"),
            {"n": name, "d": description},
        )
    conn.execute(
        sa.text("INSERT INTO roles (name, description) VALUES (:n, :d) ON CONFLICT (name) DO NOTHING"),
        {"n": TEACHER, "d": "Tworzy organizacje, kursy, egzaminy, pytania i grupy"},
    )
    conn.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r, permissions p WHERE r.name = :r AND p.name = ANY(:p) "
            "ON CONFLICT DO NOTHING"
        ),
        {"r": TEACHER, "p": list(PERMISSIONS)},
    )
    # istniejące konta tworzyły te rzeczy przed RBAC, więc dostają teacher, żeby nic im nie zniknęło;
    # nowe konta z /auth/register startują bez roli
    conn.execute(
        sa.text(
            "INSERT INTO user_roles (user_id, role_id) "
            "SELECT u.id, r.id FROM users u, roles r WHERE r.name = :r "
            "ON CONFLICT DO NOTHING"
        ),
        {"r": TEACHER},
    )


def downgrade() -> None:
    conn = op.get_bind()
    # CASCADE na FK czyści role_permissions i user_roles
    conn.execute(sa.text("DELETE FROM roles WHERE name = :r"), {"r": TEACHER})
    conn.execute(sa.text("DELETE FROM permissions WHERE name = ANY(:p)"), {"p": list(PERMISSIONS)})
