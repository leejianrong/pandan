"""board.logo + board.background (PAN-232)

Revision ID: b4e6f8a20d13
Revises: a3d5e7b19c02
Create Date: 2026-12-25 10:00:00.000000

Additive and nullable: an unstyled board stays unstyled.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "b4e6f8a20d13"
down_revision: Union[str, None] = "a3d5e7b19c02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("board", sa.Column("logo", sa.String(length=500), nullable=True))
    op.add_column("board", sa.Column("background", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("board", "background")
    op.drop_column("board", "logo")
