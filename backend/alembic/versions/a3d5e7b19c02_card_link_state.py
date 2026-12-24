"""card_link.state (PAN-242)

Revision ID: a3d5e7b19c02
Revises: f9c4d1a07e35
Create Date: 2026-12-24 17:00:00.000000

Additive and nullable: existing links have no known state.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "a3d5e7b19c02"
down_revision: Union[str, None] = "f9c4d1a07e35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("card_link", sa.Column("state", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("card_link", "state")
