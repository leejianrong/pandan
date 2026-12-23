"""card.decision + card.needs_human_at (PAN-270)

Revision ID: a1c4e8d27f90
Revises: f2d6a7c93b14
Create Date: 2026-12-23 18:00:00.000000

Additive and nullable. ``decision`` holds the structured ask riding the needs-human
flag (and its answer); ``needs_human_at`` is when the flag went up, which a
cross-board "needs you" list sorts by. Currently-flagged cards get a ``needs_human_at``
backfilled from their latest ``attention`` activity (falling back to ``updated_at``).
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "a1c4e8d27f90"
down_revision: Union[str, None] = "f2d6a7c93b14"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("card", sa.Column("decision", sa.JSON(), nullable=True))
    op.add_column("card", sa.Column("needs_human_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE card SET needs_human_at = COALESCE(
            (SELECT MAX(a.ts) FROM activity a
              WHERE a.entity_type = 'card' AND a.entity_id = card.id
                AND a.action = 'attention'),
            card.updated_at)
        WHERE card.needs_human
        """
    )


def downgrade() -> None:
    op.drop_column("card", "needs_human_at")
    op.drop_column("card", "decision")
