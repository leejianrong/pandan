"""board.folder (PAN-299)

Revision ID: e7b9c1d53a46
Revises: d6a8b0c42f35
Create Date: 2026-12-31 09:00:00.000000

Additive and nullable: a board in no folder stays where it is.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "e7b9c1d53a46"
down_revision: Union[str, None] = "d6a8b0c42f35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("board", sa.Column("folder", sa.String(length=60), nullable=True))


def downgrade() -> None:
    op.drop_column("board", "folder")
