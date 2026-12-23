"""token scope presets, move_into, approve (PAN-226, ADR 0027 steps 3-5)

Revision ID: f2d6a7c93b14
Revises: e7b3c9a41f58
Create Date: 2026-12-23 16:00:00.000000

Additive: ``scope`` gains the ``write-no-delete`` preset (CHECK widened on both the
token and the device authorization), ``move_into`` (NULL = unrestricted) and
``can_approve`` (default false). ``approve`` is held to personal tokens by a CHECK.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY

from alembic import op

revision: str = "f2d6a7c93b14"
down_revision: Union[str, None] = "e7b3c9a41f58"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_personal_access_token_scope", "personal_access_token", type_="check")
    op.create_check_constraint(
        "ck_personal_access_token_scope",
        "personal_access_token",
        "scope IN ('read', 'write', 'write-no-delete')",
    )
    op.drop_constraint(
        "ck_device_authorization_requested_scope", "device_authorization", type_="check"
    )
    op.create_check_constraint(
        "ck_device_authorization_requested_scope",
        "device_authorization",
        "requested_scope IN ('read', 'write', 'write-no-delete')",
    )
    op.add_column(
        "personal_access_token", sa.Column("move_into", ARRAY(sa.String(16)), nullable=True)
    )
    op.add_column(
        "personal_access_token",
        sa.Column("can_approve", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_check_constraint(
        "ck_personal_access_token_approve_personal_only",
        "personal_access_token",
        "NOT can_approve OR kind = 'personal'",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_personal_access_token_approve_personal_only", "personal_access_token", type_="check"
    )
    op.drop_column("personal_access_token", "can_approve")
    op.drop_column("personal_access_token", "move_into")
    op.execute("UPDATE personal_access_token SET scope = 'write' WHERE scope = 'write-no-delete'")
    op.execute(
        "UPDATE device_authorization SET requested_scope = 'write' "
        "WHERE requested_scope = 'write-no-delete'"
    )
    op.drop_constraint(
        "ck_device_authorization_requested_scope", "device_authorization", type_="check"
    )
    op.create_check_constraint(
        "ck_device_authorization_requested_scope",
        "device_authorization",
        "requested_scope IN ('read', 'write')",
    )
    op.drop_constraint("ck_personal_access_token_scope", "personal_access_token", type_="check")
    op.create_check_constraint(
        "ck_personal_access_token_scope", "personal_access_token", "scope IN ('read', 'write')"
    )
