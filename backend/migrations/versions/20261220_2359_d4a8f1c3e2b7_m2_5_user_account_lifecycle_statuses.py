"""M2.5 Expand UserAccount AccountStatus constraint for enterprise lifecycle states.

Adds 'Suspended' and 'Deprovisioned' to CK_UserAccount_AccountStatus while preserving
'Pending', 'Active', and legacy 'Disabled'. Zero rows are modified or deleted; all
foreign keys and NO ACTION delete constraints remain intact.

Revision ID: d4a8f1c3e2b7
Revises: c9f1a4b28e11
Create Date: 2026-12-20 23:59:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "d4a8f1c3e2b7"
down_revision: str | Sequence[str] | None = "c9f1a4b28e11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Expand UserAccount.AccountStatus CHECK constraint on SQL Server."""
    op.execute(
        """
        IF EXISTS (
            SELECT 1
            FROM sys.check_constraints
            WHERE name = N'CK_UserAccount_AccountStatus'
              AND parent_object_id = OBJECT_ID(N'dbo.UserAccount')
        )
        BEGIN
            ALTER TABLE dbo.UserAccount
                DROP CONSTRAINT CK_UserAccount_AccountStatus;
        END;

        ALTER TABLE dbo.UserAccount
            ADD CONSTRAINT CK_UserAccount_AccountStatus CHECK (
                AccountStatus IN (
                    N'Pending',
                    N'Active',
                    N'Suspended',
                    N'Deprovisioned',
                    N'Disabled'
                )
            );
        """
    )


def downgrade() -> None:
    """Restore original UserAccount.AccountStatus CHECK constraint (maps new states to Disabled)."""
    op.execute(
        """
        UPDATE dbo.UserAccount
        SET AccountStatus = N'Disabled'
        WHERE AccountStatus IN (N'Suspended', N'Deprovisioned');

        IF EXISTS (
            SELECT 1
            FROM sys.check_constraints
            WHERE name = N'CK_UserAccount_AccountStatus'
              AND parent_object_id = OBJECT_ID(N'dbo.UserAccount')
        )
        BEGIN
            ALTER TABLE dbo.UserAccount
                DROP CONSTRAINT CK_UserAccount_AccountStatus;
        END;

        ALTER TABLE dbo.UserAccount
            ADD CONSTRAINT CK_UserAccount_AccountStatus CHECK (
                AccountStatus IN (N'Active', N'Disabled', N'Pending')
            );
        """
    )
