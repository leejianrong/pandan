"""personal_access_token.kind/label + device_authorization.requested_label (PAN-224)

Revision ID: d4a8e2b19c63
Revises: c3d91a7e5b20
Create Date: 2026-12-23 12:00:00.000000

ADR 0027 step 1. Additive: ``kind`` defaults to ``personal`` so every existing PAT
keeps authenticating exactly as before; ``label`` is NULL for those. A CHECK ties
the two together (an ``agent`` token always carries a label).
"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "d4a8e2b19c63"
down_revision: Union[str, None] = "c3d91a7e5b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "personal_access_token",
        sa.Column("kind", sa.String(16), nullable=False, server_default="personal"),
    )
    op.add_column("personal_access_token", sa.Column("label", sa.String(40), nullable=True))
    op.create_check_constraint(
        "ck_personal_access_token_kind",
        "personal_access_token",
        "kind IN ('personal', 'agent')",
    )
    op.create_check_constraint(
        "ck_personal_access_token_agent_label",
        "personal_access_token",
        "kind = 'personal' OR label IS NOT NULL",
    )
    op.add_column(
        "device_authorization", sa.Column("requested_label", sa.String(40), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("device_authorization", "requested_label")
    op.drop_constraint("ck_personal_access_token_agent_label", "personal_access_token")
    op.drop_constraint("ck_personal_access_token_kind", "personal_access_token")
    op.drop_column("personal_access_token", "label")
    op.drop_column("personal_access_token", "kind")
