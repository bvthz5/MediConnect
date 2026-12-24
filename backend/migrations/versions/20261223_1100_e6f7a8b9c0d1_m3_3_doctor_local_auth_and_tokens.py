"""M3.3: Add UserLocalCredential and AuthActionToken tables for doctor dual auth & lifecycle.

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-23 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "e6f7a8b9c0d1"
down_revision: str | Sequence[str] | None = "d5e6f7a8b9c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create UserLocalCredential and AuthActionToken tables idempotently."""
    if context.is_offline_mode():
        existing_tables: set[str] = set()
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "UserLocalCredential" not in existing_tables:
        op.create_table(
            "UserLocalCredential",
            sa.Column(
                "CredentialID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("UserID", sa.BigInteger(), nullable=False),
            sa.Column("PasswordHash", mssql.NVARCHAR(length=500), nullable=False),
            sa.Column(
                "HashAlgorithm",
                mssql.NVARCHAR(length=40),
                server_default=sa.text("N'argon2id'"),
                nullable=False,
            ),
            sa.Column(
                "IsEnabled",
                mssql.BIT(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.Column(
                "MustChangePassword",
                mssql.BIT(),
                server_default=sa.text("0"),
                nullable=False,
            ),
            sa.Column("EmailVerifiedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("PasswordUpdatedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column(
                "FailedLoginAttempts",
                sa.Integer(),
                server_default=sa.text("0"),
                nullable=False,
            ),
            sa.Column("LockedUntil", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("LastFailedLoginAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("LastLoginAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column(
                "CreatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.Column(
                "UpdatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.CheckConstraint(
                "HashAlgorithm IN (N'argon2id')",
                name="CK_UserLocalCredential_HashAlgorithm",
            ),
            sa.CheckConstraint(
                "FailedLoginAttempts >= 0",
                name="CK_UserLocalCredential_FailedLoginAttempts",
            ),
            sa.ForeignKeyConstraint(
                ["UserID"],
                ["UserAccount.UserID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("CredentialID"),
            sa.UniqueConstraint("UserID", name="UQ_UserLocalCredential_UserID"),
        )

    if "AuthActionToken" not in existing_tables:
        op.create_table(
            "AuthActionToken",
            sa.Column(
                "TokenID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("UserID", sa.BigInteger(), nullable=False),
            sa.Column("HospitalID", sa.Integer(), nullable=True),
            sa.Column("MembershipID", sa.BigInteger(), nullable=True),
            sa.Column("InvitationID", sa.BigInteger(), nullable=True),
            sa.Column("TokenType", mssql.NVARCHAR(length=40), nullable=False),
            sa.Column("TokenHash", mssql.NVARCHAR(length=128), nullable=False),
            sa.Column("TargetEmail", mssql.NVARCHAR(length=254), nullable=False),
            sa.Column(
                "Status",
                mssql.NVARCHAR(length=20),
                server_default=sa.text("N'Pending'"),
                nullable=False,
            ),
            sa.Column("ExpiresAt", mssql.DATETIME2(precision=3), nullable=False),
            sa.Column("ConsumedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("RevokedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("CreatedByUserID", sa.BigInteger(), nullable=True),
            sa.Column(
                "CreatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.CheckConstraint(
                "TokenType IN (N'DoctorActivation', N'PasswordReset', N'LocalAuthEnrollment')",
                name="CK_AuthActionToken_TokenType",
            ),
            sa.CheckConstraint(
                "Status IN (N'Pending', N'Consumed', N'Revoked', N'Expired')",
                name="CK_AuthActionToken_Status",
            ),
            sa.ForeignKeyConstraint(
                ["CreatedByUserID"],
                ["UserAccount.UserID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["HospitalID"],
                ["Hospital.HospitalID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["InvitationID"],
                ["HospitalAdminInvitation.InvitationID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["MembershipID"],
                ["HospitalMembership.MembershipID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["UserID"],
                ["UserAccount.UserID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("TokenID"),
            sa.UniqueConstraint("TokenHash", name="UQ_AuthActionToken_TokenHash"),
        )
        op.create_index(
            "IX_AuthActionToken_UserID_Type_Status",
            "AuthActionToken",
            ["UserID", "TokenType", "Status"],
        )
        op.create_index(
            "IX_AuthActionToken_MembershipID",
            "AuthActionToken",
            ["MembershipID"],
        )
        op.create_index(
            "IX_AuthActionToken_InvitationID",
            "AuthActionToken",
            ["InvitationID"],
        )

    if not context.is_offline_mode():
        op.execute(
            """
            IF EXISTS (
                SELECT 1 FROM sys.check_constraints
                WHERE name = N'CK_HospitalAdminInvitation_DeliveryStatus'
            )
            ALTER TABLE dbo.HospitalAdminInvitation
                DROP CONSTRAINT CK_HospitalAdminInvitation_DeliveryStatus;

            ALTER TABLE dbo.HospitalAdminInvitation
                ADD CONSTRAINT CK_HospitalAdminInvitation_DeliveryStatus CHECK (
                    DeliveryStatus IN (
                        N'not_configured', N'graph_request_accepted', N'invitation_created',
                        N'invitation_redeemed', N'account_provisioned', N'membership_active',
                        N'delivery_failed', N'local_activation_sent', N'local_activation_pending'
                    )
                );
            """
        )


def downgrade() -> None:
    """Drop AuthActionToken and UserLocalCredential tables idempotently."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"AuthActionToken", "UserLocalCredential"}
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if not context.is_offline_mode():
        op.execute(
            """
            IF EXISTS (
                SELECT 1 FROM sys.check_constraints
                WHERE name = N'CK_HospitalAdminInvitation_DeliveryStatus'
            )
            ALTER TABLE dbo.HospitalAdminInvitation
                DROP CONSTRAINT CK_HospitalAdminInvitation_DeliveryStatus;

            ALTER TABLE dbo.HospitalAdminInvitation
                ADD CONSTRAINT CK_HospitalAdminInvitation_DeliveryStatus CHECK (
                    DeliveryStatus IN (
                        N'not_configured', N'graph_request_accepted', N'invitation_created',
                        N'invitation_redeemed', N'account_provisioned', N'membership_active',
                        N'delivery_failed'
                    )
                );
            """
        )

    if "AuthActionToken" in existing_tables:
        op.drop_index("IX_AuthActionToken_InvitationID", table_name="AuthActionToken")
        op.drop_index("IX_AuthActionToken_MembershipID", table_name="AuthActionToken")
        op.drop_index("IX_AuthActionToken_UserID_Type_Status", table_name="AuthActionToken")
        op.drop_table("AuthActionToken")

    if "UserLocalCredential" in existing_tables:
        op.drop_table("UserLocalCredential")
