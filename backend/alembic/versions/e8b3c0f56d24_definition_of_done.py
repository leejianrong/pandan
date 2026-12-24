"""board.definition_of_done + dod_strict, card.dod_checked (PAN-269)

Revision ID: e8b3c0f56d24
Revises: d7a2b9e45c13
Create Date: 2026-12-24 12:00:00.000000

Additive: no board has a checklist and none is strict, so nothing changes until one is set.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "e8b3c0f56d24"
down_revision: Union[str, None] = "d7a2b9e45c13"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("board", sa.Column("definition_of_done", sa.JSON(), nullable=True))
    op.add_column(
        "board", sa.Column("dod_strict", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("card", sa.Column("dod_checked", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("card", "dod_checked")
    op.drop_column("board", "dod_strict")
    op.drop_column("board", "definition_of_done")
