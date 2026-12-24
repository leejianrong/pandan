"""card_comment.edited_at (PAN-228)

Revision ID: f9c4d1a07e35
Revises: e8b3c0f56d24
Create Date: 2026-12-24 15:00:00.000000

Additive and nullable: every existing comment reads as never edited.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "f9c4d1a07e35"
down_revision: Union[str, None] = "e8b3c0f56d24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("card_comment", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("card_comment", "edited_at")
