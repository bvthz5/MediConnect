"""M3.4: Add GraphCircuitBreakerState table for multi-worker Entra B2B circuit breaker.

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-12-24 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "f7a8b9c0d1e2"
down_revision: str | Sequence[str] | None = "e6f7a8b9c0d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create GraphCircuitBreakerState table idempotently."""
    if context.is_offline_mode():
        existing_tables: set[str] = set()
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "GraphCircuitBreakerState" not in existing_tables:
        op.create_table(
            "GraphCircuitBreakerState",
            sa.Column(
                "CircuitID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("Provider", mssql.NVARCHAR(length=40), nullable=False),
            sa.Column("TenantFingerprint", mssql.NVARCHAR(length=64), nullable=False),
            sa.Column("Operation", mssql.NVARCHAR(length=60), nullable=False),
            sa.Column(
                "State",
                mssql.NVARCHAR(length=20),
                server_default=sa.text("N'CLOSED'"),
                nullable=False,
            ),
            sa.Column("OpenedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("NextProbeAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("LastFailureCategory", mssql.NVARCHAR(length=60), nullable=True),
            sa.Column("LastHTTPStatus", sa.Integer(), nullable=True),
            sa.Column("LastGraphRequestID", mssql.NVARCHAR(length=120), nullable=True),
            sa.Column(
                "ConsecutiveFailures",
                sa.Integer(),
                server_default=sa.text("0"),
                nullable=False,
            ),
            sa.Column("ProbeLeaseOwner", mssql.NVARCHAR(length=120), nullable=True),
            sa.Column("ProbeLeaseExpiresAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("ResetByUserID", sa.BigInteger(), nullable=True),
            sa.Column("ResetAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column(
                "UpdatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.CheckConstraint(
                "State IN (N'CLOSED', N'OPEN', N'HALF_OPEN')",
                name="CK_GraphCircuitBreakerState_State",
            ),
            sa.CheckConstraint(
                "ConsecutiveFailures >= 0",
                name="CK_GraphCircuitBreakerState_ConsecutiveFailures",
            ),
            sa.ForeignKeyConstraint(
                ["ResetByUserID"],
                ["UserAccount.UserID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("CircuitID"),
            sa.UniqueConstraint(
                "Provider",
                "TenantFingerprint",
                "Operation",
                name="UQ_GraphCircuitBreakerState_Key",
            ),
        )


def downgrade() -> None:
    """Drop GraphCircuitBreakerState table idempotently."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"GraphCircuitBreakerState"}
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

    if "GraphCircuitBreakerState" in existing_tables:
        op.drop_table("GraphCircuitBreakerState")
