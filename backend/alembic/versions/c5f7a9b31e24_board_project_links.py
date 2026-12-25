"""board.cuttlefish_url + board.kaya_url (PAN-264)

Revision ID: c5f7a9b31e24
Revises: b4e6f8a20d13
Create Date: 2026-12-25 12:00:00.000000

Additive and nullable: a board with no links shows no link icons.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "c5f7a9b31e24"
down_revision: Union[str, None] = "b4e6f8a20d13"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("board", sa.Column("cuttlefish_url", sa.String(length=2000), nullable=True))
    op.add_column("board", sa.Column("kaya_url", sa.String(length=2000), nullable=True))


def downgrade() -> None:
    op.drop_column("board", "kaya_url")
    op.drop_column("board", "cuttlefish_url")
