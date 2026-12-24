"""card_link evidence kind + attribution, card_verdict (PAN-267, PAN-268)

Revision ID: d7a2b9e45c13
Revises: c6f1a8d34e72
Create Date: 2026-12-24 09:00:00.000000

Additive: existing links become ``kind='link'`` with no attribution.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op
from fastapi_users_db_sqlalchemy.generics import GUID

revision: str = "d7a2b9e45c13"
down_revision: Union[str, None] = "c6f1a8d34e72"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "card_link", sa.Column("kind", sa.String(16), nullable=False, server_default="link")
    )
    op.add_column("card_link", sa.Column("added_by", sa.String(320), nullable=True))
    op.add_column("card_link", sa.Column("added_by_agent_label", sa.String(40), nullable=True))
    op.create_check_constraint(
        "ck_card_link_kind",
        "card_link",
        "kind IN ('link', 'pr', 'ci_run', 'screenshot', 'recording', 'note', 'artifact')",
    )
    op.create_table(
        "card_verdict",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "card_id",
            sa.BigInteger(),
            sa.ForeignKey("card.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("evidence_ids", sa.JSON(), nullable=True),
        sa.Column(
            "actor_user_id", GUID(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("actor_label", sa.String(320), nullable=True),
        sa.Column("actor_kind", sa.String(8), nullable=False, server_default="human"),
        sa.Column("actor_agent_label", sa.String(40), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("verdict IN ('pass', 'fail', 'needs_po')", name="ck_card_verdict"),
    )
    op.create_index("ix_card_verdict_card_id", "card_verdict", ["card_id"])


def downgrade() -> None:
    op.drop_index("ix_card_verdict_card_id", table_name="card_verdict")
    op.drop_table("card_verdict")
    op.drop_constraint("ck_card_link_kind", "card_link", type_="check")
    op.drop_column("card_link", "added_by_agent_label")
    op.drop_column("card_link", "added_by")
    op.drop_column("card_link", "kind")
