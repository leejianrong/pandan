"""activity/comment attribution to the acting token (PAN-225, ADR 0027 step 2)

Revision ID: e7b3c9a41f58
Revises: d4a8e2b19c63
Create Date: 2026-12-23 14:00:00.000000

Additive and nullable. History is not rewritten: rows written before this stay
NULL (``actor_kind`` NULL reads as "unknown", the pre-ADR behaviour). The agent label
is copied onto the row so a revoked token (FK SET NULL) still reads correctly.
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "e7b3c9a41f58"
down_revision: Union[str, None] = "d4a8e2b19c63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("actor_token_id", sa.BigInteger(), nullable=True))
    op.add_column("activity", sa.Column("actor_kind", sa.String(16), nullable=True))
    op.add_column("activity", sa.Column("actor_agent_label", sa.String(40), nullable=True))
    op.create_foreign_key(
        "fk_activity_actor_token_id",
        "activity",
        "personal_access_token",
        ["actor_token_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_activity_actor_kind", "activity", "actor_kind IS NULL OR actor_kind IN ('human', 'agent')"
    )
    op.add_column("card_comment", sa.Column("author_token_id", sa.BigInteger(), nullable=True))
    op.add_column("card_comment", sa.Column("author_agent_label", sa.String(40), nullable=True))
    op.create_foreign_key(
        "fk_card_comment_author_token_id",
        "card_comment",
        "personal_access_token",
        ["author_token_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_card_comment_author_token_id", "card_comment", type_="foreignkey")
    op.drop_column("card_comment", "author_agent_label")
    op.drop_column("card_comment", "author_token_id")
    op.drop_constraint("ck_activity_actor_kind", "activity", type_="check")
    op.drop_constraint("fk_activity_actor_token_id", "activity", type_="foreignkey")
    op.drop_column("activity", "actor_agent_label")
    op.drop_column("activity", "actor_kind")
    op.drop_column("activity", "actor_token_id")
