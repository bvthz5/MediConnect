"""M3.2: Add filtered unique indexes for active invitations and normalized identity emails.

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-22 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d5e6f7a8b9c0"
down_revision: str | Sequence[str] | None = "c4d5e6f7a8b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create filtered unique indexes for active invitations and non-null identity emails."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    inv_indexes = {idx["name"] for idx in inspector.get_indexes("HospitalAdminInvitation")}
    if "UX_HospitalAdminInvitation_ActivePerMembership" not in inv_indexes:
        op.create_index(
            "UX_HospitalAdminInvitation_ActivePerMembership",
            "HospitalAdminInvitation",
            ["MembershipID"],
            unique=True,
            mssql_where=sa.text(
                "InvitationStatus IN (N'Pending', N'Failed') AND RedeemedAt IS NULL"
            ),
            sqlite_where=sa.text(
                "InvitationStatus IN ('Pending', 'Failed') AND RedeemedAt IS NULL"
            ),
        )

    user_indexes = {idx["name"] for idx in inspector.get_indexes("UserAccount")}
    if "UX_UserAccount_IdentityProvider_Email" not in user_indexes:
        op.create_index(
            "UX_UserAccount_IdentityProvider_Email",
            "UserAccount",
            ["IdentityProvider", "Email"],
            unique=True,
            mssql_where=sa.text("Email IS NOT NULL"),
            sqlite_where=sa.text("Email IS NOT NULL"),
        )


def downgrade() -> None:
    """Drop M3.2 filtered unique indexes idempotently."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    user_indexes = {idx["name"] for idx in inspector.get_indexes("UserAccount")}
    if "UX_UserAccount_IdentityProvider_Email" in user_indexes:
        op.drop_index("UX_UserAccount_IdentityProvider_Email", table_name="UserAccount")

    inv_indexes = {idx["name"] for idx in inspector.get_indexes("HospitalAdminInvitation")}
    if "UX_HospitalAdminInvitation_ActivePerMembership" in inv_indexes:
        op.drop_index(
            "UX_HospitalAdminInvitation_ActivePerMembership",
            table_name="HospitalAdminInvitation",
        )
