"""verify_existing_users: konta sprzed weryfikacji maila oznaczone jako zweryfikowane

Revision ID: e7a9c3d5b1f4
Revises: 5b8e3d1f0a27
Create Date: 2026-11-23 13:30:00

Gdy włączymy REQUIRE_VERIFIED_EMAIL=1, istniejące konta nie zostaną zablokowane:
zakładano je, zanim API wysyłało maile weryfikacyjne, więc nie miały jak się zweryfikować.
"""
from typing import Sequence, Union

from alembic import op


revision: str = 'e7a9c3d5b1f4'
down_revision: Union[str, Sequence[str], None] = '5b8e3d1f0a27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE users SET is_verified = true WHERE is_verified = false")


def downgrade() -> None:
    # nie wiadomo, które konta były wcześniej niezweryfikowane, więc nic nie cofamy
    pass
