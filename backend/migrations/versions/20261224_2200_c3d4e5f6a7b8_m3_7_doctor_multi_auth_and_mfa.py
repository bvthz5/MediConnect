"""M3.7: Add MFAFactor, MFARecoveryCode, and DoctorInvitationAuthMethod tables.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-24 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "c3d4e5f6a7b8"
down_revision: str | Sequence[str] | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create DoctorInvitationAuthMethod, MFAFactor, and MFARecoveryCode tables."""
    if context.is_offline_mode():
        existing_tables: set[str] = set()
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "DoctorInvitationAuthMethod" not in existing_tables:
        op.create_table(
            "DoctorInvitationAuthMethod",
            sa.Column(
                "InvitationAuthMethodID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("InvitationID", sa.BigInteger(), nullable=False),
            sa.Column("AuthMethod", mssql.NVARCHAR(length=30), nullable=False),
            sa.Column(
                "IsEnabled",
                sa.Boolean(),
                server_default=sa.text("1"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["InvitationID"],
                ["HospitalAdminInvitation.InvitationID"],
                ondelete="NO ACTION",
                onupdate="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("InvitationAuthMethodID"),
            sa.UniqueConstraint(
                "InvitationID",
                "AuthMethod",
                name="UQ_DoctorInvitationAuthMethod_Inv_Method",
            ),
            sa.CheckConstraint(
                "AuthMethod IN (N'local_password', N'google_oauth', N'entra_b2b')",
                name="CK_DoctorInvitationAuthMethod_Method",
            ),
        )

    if "MFAFactor" not in existing_tables:
        op.create_table(
            "MFAFactor",
            sa.Column(
                "MFAFactorID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("UserID", sa.BigInteger(), nullable=False),
            sa.Column(
                "FactorType",
                mssql.NVARCHAR(length=20),
                server_default=sa.text("N'TOTP'"),
                nullable=False,
            ),
            sa.Column("EncryptedSecret", mssql.NVARCHAR(length=512), nullable=False),
            sa.Column(
                "Status",
                mssql.NVARCHAR(length=20),
                server_default=sa.text("N'Pending'"),
                nullable=False,
            ),
            sa.Column("VerifiedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column(
                "CreatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["UserID"],
                ["UserAccount.UserID"],
                ondelete="NO ACTION",
                onupdate="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("MFAFactorID"),
            sa.UniqueConstraint("UserID", "FactorType", name="UQ_MFAFactor_UserID_FactorType"),
            sa.CheckConstraint("FactorType IN (N'TOTP')", name="CK_MFAFactor_FactorType"),
            sa.CheckConstraint(
                "Status IN (N'Pending', N'Active', N'Disabled')",
                name="CK_MFAFactor_Status",
            ),
        )

    if "MFARecoveryCode" not in existing_tables:
        op.create_table(
            "MFARecoveryCode",
            sa.Column(
                "RecoveryCodeID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("UserID", sa.BigInteger(), nullable=False),
            sa.Column("CodeHash", mssql.NVARCHAR(length=128), nullable=False),
            sa.Column("UsedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column(
                "CreatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["UserID"],
                ["UserAccount.UserID"],
                ondelete="NO ACTION",
                onupdate="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("RecoveryCodeID"),
            sa.UniqueConstraint(
                "UserID", "CodeHash", name="UQ_MFARecoveryCode_UserID_CodeHash"
            ),
        )
        op.create_index("IX_MFARecoveryCode_UserID", "MFARecoveryCode", ["UserID"])


def downgrade() -> None:
    """Drop MFARecoveryCode, MFAFactor, and DoctorInvitationAuthMethod."""
    if context.is_offline_mode():
        existing_tables: set[str] = {
            "MFARecoveryCode",
            "MFAFactor",
            "DoctorInvitationAuthMethod",
        }
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "MFARecoveryCode" in existing_tables:
        op.drop_index("IX_MFARecoveryCode_UserID", table_name="MFARecoveryCode")
        op.drop_table("MFARecoveryCode")

    if "MFAFactor" in existing_tables:
        op.drop_table("MFAFactor")

    if "DoctorInvitationAuthMethod" in existing_tables:
        op.drop_table("DoctorInvitationAuthMethod")
