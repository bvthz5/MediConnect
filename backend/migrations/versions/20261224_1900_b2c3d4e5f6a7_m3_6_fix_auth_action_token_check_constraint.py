"""M3.6: Drop stale doubled CK_AuthActionToken_CK_AuthActionToken_TokenType constraint.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-24 19:00:00.000000

Root cause:
- M3.3 created AuthActionToken via ``op.create_table`` with
  ``sa.CheckConstraint(..., name="CK_AuthActionToken_TokenType")``.
- SQLAlchemy's naming convention (``CK_%(table_name)s_%(constraint_name)s``) expanded the constraint
  name in Azure SQL to ``CK_AuthActionToken_CK_AuthActionToken_TokenType`` (without
  ``HospitalAdminActivation``).
- M3.5 attempted to drop ``CK_AuthActionToken_TokenType`` by name, leaving the doubled
  constraint active and causing SQL Server error 547 (converted to HTTP 409 Conflict)
  whenever a HospitalAdminActivation token was inserted.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "b2c3d4e5f6a7"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop legacy doubled constraint and ensure CK_AuthActionToken_TokenType is valid."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"AuthActionToken"}
        dialect_name = "mssql"
    else:
        bind = op.get_bind()
        dialect_name = bind.dialect.name
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if dialect_name == "mssql" and "AuthActionToken" in existing_tables:
        op.execute(
            "IF EXISTS (SELECT 1 FROM sys.check_constraints "
            "WHERE name = N'CK_AuthActionToken_CK_AuthActionToken_TokenType') "
            "ALTER TABLE [dbo].[AuthActionToken] "
            "DROP CONSTRAINT [CK_AuthActionToken_CK_AuthActionToken_TokenType];"
        )
        op.execute(
            "IF EXISTS (SELECT 1 FROM sys.check_constraints "
            "WHERE name = N'CK_AuthActionToken_TokenType') "
            "ALTER TABLE [dbo].[AuthActionToken] "
            "DROP CONSTRAINT [CK_AuthActionToken_TokenType];"
        )
        op.execute(
            "ALTER TABLE [dbo].[AuthActionToken] "
            "ADD CONSTRAINT [CK_AuthActionToken_TokenType] "
            "CHECK (TokenType IN (N'DoctorActivation', N'HospitalAdminActivation', "
            "N'PasswordReset', N'LocalAuthEnrollment'));"
        )


def downgrade() -> None:
    """Restore CK_AuthActionToken_TokenType without HospitalAdminActivation."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"AuthActionToken"}
        dialect_name = "mssql"
    else:
        bind = op.get_bind()
        dialect_name = bind.dialect.name
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if dialect_name == "mssql" and "AuthActionToken" in existing_tables:
        op.execute(
            "IF EXISTS (SELECT 1 FROM sys.check_constraints "
            "WHERE name = N'CK_AuthActionToken_TokenType') "
            "ALTER TABLE [dbo].[AuthActionToken] "
            "DROP CONSTRAINT [CK_AuthActionToken_TokenType];"
        )
        op.execute(
            "ALTER TABLE [dbo].[AuthActionToken] "
            "ADD CONSTRAINT [CK_AuthActionToken_TokenType] "
            "CHECK (TokenType IN (N'DoctorActivation', N'PasswordReset', N'LocalAuthEnrollment'));"
        )
