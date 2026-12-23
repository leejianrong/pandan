"""board.lifecycle (PAN-257)

Revision ID: b5e9d3f18a26
Revises: a1c4e8d27f90
Create Date: 2026-12-23 20:00:00.000000

Additive. Every existing board is ``active`` (the server default), so nothing changes
until someone sets another state.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "b5e9d3f18a26"
down_revision: Union[str, None] = "a1c4e8d27f90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "board",
        sa.Column("lifecycle", sa.String(16), nullable=False, server_default="active"),
    )
    op.create_check_constraint(
        "ck_board_lifecycle",
        "board",
        "lifecycle IN ('active', 'maintenance', 'incubating', 'paused', 'archived')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_board_lifecycle", "board", type_="check")
    op.drop_column("board", "lifecycle")
