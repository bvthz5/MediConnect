"""M3.5: Add UserOAuthIdentity table and HospitalAdminActivation token type.

Revision ID: a1b2c3d4e5f6
Revises: f7a8b9c0d1e2
Create Date: 2026-12-24 15:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "f7a8b9c0d1e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create UserOAuthIdentity and extend AuthActionToken token types."""
    if context.is_offline_mode():
        existing_tables: set[str] = set()
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "UserOAuthIdentity" not in existing_tables:
        op.create_table(
            "UserOAuthIdentity",
            sa.Column(
                "OAuthIdentityID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("UserID", sa.BigInteger(), nullable=False),
            sa.Column("Provider", mssql.NVARCHAR(length=30), nullable=False),
            sa.Column("ProviderSubject", mssql.NVARCHAR(length=255), nullable=False),
            sa.Column("VerifiedEmail", mssql.NVARCHAR(length=254), nullable=False),
            sa.Column("EmailVerifiedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column(
                "LinkedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.Column("LastLoginAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.ForeignKeyConstraint(
                ["UserID"],
                ["UserAccount.UserID"],
                ondelete="NO ACTION",
                onupdate="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("OAuthIdentityID"),
            sa.UniqueConstraint(
                "Provider",
                "ProviderSubject",
                name="UQ_UserOAuthIdentity_Provider_Subject",
            ),
            sa.UniqueConstraint(
                "UserID",
                "Provider",
                name="UQ_UserOAuthIdentity_UserID_Provider",
            ),
            sa.CheckConstraint(
                "Provider IN (N'Google')",
                name="CK_UserOAuthIdentity_Provider",
            ),
        )

    if context.is_offline_mode() or "AuthActionToken" in existing_tables:
        op.execute(
            "IF EXISTS (SELECT 1 FROM sys.check_constraints "
            "WHERE name = N'CK_AuthActionToken_TokenType') "
            "ALTER TABLE [dbo].[AuthActionToken] DROP CONSTRAINT [CK_AuthActionToken_TokenType];"
        )
        op.execute(
            "ALTER TABLE [dbo].[AuthActionToken] ADD CONSTRAINT [CK_AuthActionToken_TokenType] "
            "CHECK (TokenType IN (N'DoctorActivation', N'HospitalAdminActivation', "
            "N'PasswordReset', N'LocalAuthEnrollment'));"
        )


def downgrade() -> None:
    """Drop UserOAuthIdentity and restore AuthActionToken token types."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"UserOAuthIdentity", "AuthActionToken"}
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "AuthActionToken" in existing_tables:
        op.execute(
            "IF EXISTS (SELECT 1 FROM sys.check_constraints "
            "WHERE name = N'CK_AuthActionToken_TokenType') "
            "ALTER TABLE [dbo].[AuthActionToken] DROP CONSTRAINT [CK_AuthActionToken_TokenType];"
        )
        op.execute(
            "ALTER TABLE [dbo].[AuthActionToken] ADD CONSTRAINT [CK_AuthActionToken_TokenType] "
            "CHECK (TokenType IN (N'DoctorActivation', N'PasswordReset', N'LocalAuthEnrollment'));"
        )

    if "UserOAuthIdentity" in existing_tables:
        op.drop_table("UserOAuthIdentity")
