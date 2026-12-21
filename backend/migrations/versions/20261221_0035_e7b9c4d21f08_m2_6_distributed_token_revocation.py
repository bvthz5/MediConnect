"""M2.6 Add durable TokenRevocation table for multi-worker/multi-instance revocation.

Revision ID: e7b9c4d21f08
Revises: d4a8f1c3e2b7
Create Date: 2026-12-21 00:35:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7b9c4d21f08"
down_revision: str | Sequence[str] | None = "d4a8f1c3e2b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create dbo.TokenRevocation if not already present."""
    op.create_table(
        "TokenRevocation",
        sa.Column("RevocationKey", sa.NVARCHAR(length=260), nullable=False),
        sa.Column("RevokedAtEpoch", sa.Float(), nullable=False),
        sa.Column("ExpiresAtEpoch", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("RevocationKey", name=op.f("PK_TokenRevocation")),
    )
    op.create_index(
        "IX_TokenRevocation_ExpiresAtEpoch",
        "TokenRevocation",
        ["ExpiresAtEpoch"],
        unique=False,
    )


def downgrade() -> None:
    """Drop dbo.TokenRevocation."""
    op.drop_index("IX_TokenRevocation_ExpiresAtEpoch", table_name="TokenRevocation")
    op.drop_table("TokenRevocation")
