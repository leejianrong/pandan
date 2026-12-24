"""card.risk, card.acceptance, board.default_risk (PAN-265, PAN-266)

Revision ID: c6f1a8d34e72
Revises: b5e9d3f18a26
Create Date: 2026-12-23 22:00:00.000000

Additive. Every existing card is ``normal`` risk with no criteria; every board defaults
new cards to ``normal``.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "c6f1a8d34e72"
down_revision: Union[str, None] = "b5e9d3f18a26"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "card", sa.Column("risk", sa.String(16), nullable=False, server_default="normal")
    )
    op.create_check_constraint("ck_card_risk", "card", "risk IN ('low', 'normal', 'high')")
    op.add_column("card", sa.Column("acceptance", sa.JSON(), nullable=True))
    op.add_column(
        "board",
        sa.Column("default_risk", sa.String(16), nullable=False, server_default="normal"),
    )
    op.create_check_constraint(
        "ck_board_default_risk", "board", "default_risk IN ('low', 'normal', 'high')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_board_default_risk", "board", type_="check")
    op.drop_column("board", "default_risk")
    op.drop_column("card", "acceptance")
    op.drop_constraint("ck_card_risk", "card", type_="check")
    op.drop_column("card", "risk")
