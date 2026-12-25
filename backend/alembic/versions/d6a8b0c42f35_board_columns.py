"""board_column table; seed the default three per board; drop ck_card_column (PAN-250, ADR 0029)

Revision ID: d6a8b0c42f35
Revises: c5f7a9b31e24
Create Date: 2026-12-25 15:00:00.000000

Existing boards behave identically: their columns carry the keys cards already hold
(todo, in_progress, done), so no card row changes.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "d6a8b0c42f35"
down_revision: Union[str, None] = "c5f7a9b31e24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DEFAULTS = (("todo", "Todo", "todo", 0), ("in_progress", "In Progress", "active", 1),
             ("done", "Done", "done", 2))


def upgrade() -> None:
    op.create_table(
        "board_column",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("board_id", sa.BigInteger(), sa.ForeignKey("board.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("color", sa.String(32), nullable=True),
        sa.Column("wip_limit", sa.Integer(), nullable=True),
        sa.Column("wip_strict", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("board_id", "key", name="uq_board_column_key"),
        sa.CheckConstraint("category IN ('todo', 'active', 'done')",
                           name="ck_board_column_category"),
    )
    op.create_index("ix_board_column_board_id", "board_column", ["board_id"])
    for key, name, category, position in _DEFAULTS:
        op.execute(
            sa.text(
                "INSERT INTO board_column (board_id, key, name, category, position) "
                "SELECT id, :key, :name, :category, :position FROM board"
            ).bindparams(key=key, name=name, category=category, position=position)
        )
    op.drop_constraint("ck_card_column", "card", type_="check")


def downgrade() -> None:
    bad = op.get_bind().execute(
        sa.text("SELECT count(*) FROM card WHERE \"column\" NOT IN ('todo','in_progress','done')")
    ).scalar()
    if bad:
        raise RuntimeError(
            f"{bad} card(s) sit in a custom column; move them to todo, in_progress or done first"
        )
    op.create_check_constraint(
        "ck_card_column", "card", "\"column\" IN ('todo', 'in_progress', 'done')"
    )
    op.drop_index("ix_board_column_board_id", table_name="board_column")
    op.drop_table("board_column")
