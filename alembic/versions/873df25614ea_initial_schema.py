"""initial_schema

Revision ID: 873df25614ea
Revises:
Create Date: 2026-11-21 17:44:39.608811

"""

from typing import Sequence, Union

from alembic import op

import app.models  # noqa: F401
from app.models import Base

revision: str = "873df25614ea"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
