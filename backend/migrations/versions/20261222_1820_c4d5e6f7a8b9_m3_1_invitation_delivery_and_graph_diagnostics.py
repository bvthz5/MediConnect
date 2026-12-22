"""M3.1: Add Graph diagnostic IDs, protected redeem URL, and branded email delivery tracking.

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-12-22 18:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4d5e6f7a8b9"
down_revision: str | Sequence[str] | None = "b3c4d5e6f7a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_COLUMNS: tuple[tuple[str, sa.types.TypeEngine[object]], ...] = (
    ("GraphRequestID", sa.NVARCHAR(length=120)),
    ("GraphCorrelationID", sa.NVARCHAR(length=120)),
    ("GraphErrorCode", sa.NVARCHAR(length=100)),
    ("InviteRedeemUrlProtected", sa.NVARCHAR(length=1500)),
    ("EmailDeliveryStatus", sa.NVARCHAR(length=40)),
    ("EmailProvider", sa.NVARCHAR(length=40)),
    ("EmailProviderMessageID", sa.NVARCHAR(length=160)),
    ("EmailDeliveryDetail", sa.NVARCHAR(length=500)),
    ("EmailLastAttemptAt", sa.DateTime()),
)


def upgrade() -> None:
    """Add nullable Graph diagnostic & branded email delivery columns idempotently."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns("HospitalAdminInvitation")}

    for col_name, col_type in _NEW_COLUMNS:
        if col_name not in existing:
            op.add_column(
                "HospitalAdminInvitation",
                sa.Column(col_name, col_type, nullable=True),
            )


def downgrade() -> None:
    """Remove additive Graph diagnostic & branded email delivery columns."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns("HospitalAdminInvitation")}

    for col_name, _ in reversed(_NEW_COLUMNS):
        if col_name in existing:
            op.drop_column("HospitalAdminInvitation", col_name)
