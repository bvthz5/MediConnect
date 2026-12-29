"""M3.8: Add DoctorAvailabilityRequest table and tenant isolation predicates.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-29 09:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "d4e5f6a7b8c9"
down_revision: str | Sequence[str] | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADD_RLS_SQL = """
IF EXISTS (
    SELECT 1
    FROM sys.security_policies sp
    JOIN sys.schemas s ON sp.schema_id = s.schema_id
    WHERE s.name = N'sec' AND sp.name = N'HospitalTenantIsolationPolicy'
)
AND OBJECT_ID(N'sec.fn_rls_strict_hospital') IS NOT NULL
AND NOT EXISTS (
    SELECT 1
    FROM sys.security_predicates pred
    JOIN sys.security_policies sp ON pred.object_id = sp.object_id
    WHERE sp.name = N'HospitalTenantIsolationPolicy'
      AND pred.target_object_id = OBJECT_ID(N'dbo.DoctorAvailabilityRequest')
)
BEGIN
    ALTER SECURITY POLICY sec.HospitalTenantIsolationPolicy
        ADD FILTER PREDICATE sec.fn_rls_strict_hospital(HospitalID)
            ON dbo.DoctorAvailabilityRequest,
        ADD BLOCK PREDICATE sec.fn_rls_strict_hospital(HospitalID)
            ON dbo.DoctorAvailabilityRequest AFTER INSERT,
        ADD BLOCK PREDICATE sec.fn_rls_strict_hospital(HospitalID)
            ON dbo.DoctorAvailabilityRequest BEFORE UPDATE,
        ADD BLOCK PREDICATE sec.fn_rls_strict_hospital(HospitalID)
            ON dbo.DoctorAvailabilityRequest AFTER UPDATE,
        ADD BLOCK PREDICATE sec.fn_rls_strict_hospital(HospitalID)
            ON dbo.DoctorAvailabilityRequest BEFORE DELETE;
END
"""

_DROP_RLS_SQL = """
IF EXISTS (
    SELECT 1
    FROM sys.security_policies sp
    JOIN sys.schemas s ON sp.schema_id = s.schema_id
    WHERE s.name = N'sec' AND sp.name = N'HospitalTenantIsolationPolicy'
)
AND EXISTS (
    SELECT 1
    FROM sys.security_predicates pred
    JOIN sys.security_policies sp ON pred.object_id = sp.object_id
    WHERE sp.name = N'HospitalTenantIsolationPolicy'
      AND pred.target_object_id = OBJECT_ID(N'dbo.DoctorAvailabilityRequest')
)
BEGIN
    ALTER SECURITY POLICY sec.HospitalTenantIsolationPolicy
        DROP FILTER PREDICATE ON dbo.DoctorAvailabilityRequest,
        DROP BLOCK PREDICATE ON dbo.DoctorAvailabilityRequest AFTER INSERT,
        DROP BLOCK PREDICATE ON dbo.DoctorAvailabilityRequest BEFORE UPDATE,
        DROP BLOCK PREDICATE ON dbo.DoctorAvailabilityRequest AFTER UPDATE,
        DROP BLOCK PREDICATE ON dbo.DoctorAvailabilityRequest BEFORE DELETE;
END
"""


def upgrade() -> None:
    """Create dbo.DoctorAvailabilityRequest table, indexes, and RLS predicates."""
    if context.is_offline_mode():
        existing_tables: set[str] = set()
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names(schema="dbo"))

    if "DoctorAvailabilityRequest" not in existing_tables:
        op.create_table(
            "DoctorAvailabilityRequest",
            sa.Column(
                "RequestID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                nullable=False,
            ),
            sa.Column("DoctorID", sa.BigInteger(), nullable=False),
            sa.Column("HospitalID", sa.Integer(), nullable=False),
            sa.Column("RequestType", mssql.NVARCHAR(length=30), nullable=False),
            sa.Column("RequestDate", mssql.DATE(), nullable=False),
            sa.Column("StartAt", mssql.DATETIME2(precision=3), nullable=False),
            sa.Column("EndAt", mssql.DATETIME2(precision=3), nullable=False),
            sa.Column(
                "IsFullDay",
                mssql.BIT(),
                server_default=sa.text("0"),
                nullable=False,
            ),
            sa.Column("Reason", mssql.NVARCHAR(length=500), nullable=False),
            sa.Column(
                "RequestStatus",
                mssql.NVARCHAR(length=30),
                server_default=sa.text("N'Pending'"),
                nullable=False,
            ),
            sa.Column("SubmittedByUserID", sa.BigInteger(), nullable=False),
            sa.Column(
                "SubmittedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.Column("ReviewedByUserID", sa.BigInteger(), nullable=True),
            sa.Column("ReviewedAt", mssql.DATETIME2(precision=3), nullable=True),
            sa.Column("AdminComment", mssql.NVARCHAR(length=500), nullable=True),
            sa.Column(
                "UpdatedAt",
                mssql.DATETIME2(precision=3),
                server_default=sa.text("SYSUTCDATETIME()"),
                nullable=False,
            ),
            sa.CheckConstraint(
                "EndAt > StartAt",
                name="TimeRange",
            ),
            sa.CheckConstraint(
                "RequestType IN ("
                "N'PlannedUnavailability', "
                "N'EmergencyUnavailability', "
                "N'TemporaryScheduleChange'"
                ")",
                name="RequestType",
            ),
            sa.CheckConstraint(
                "RequestStatus IN ("
                "N'Pending', "
                "N'Approved', "
                "N'Rejected', "
                "N'EmergencyReported', "
                "N'Resolved', "
                "N'Withdrawn'"
                ")",
                name="RequestStatus",
            ),
            sa.ForeignKeyConstraint(
                ["DoctorID"],
                ["dbo.Doctor.DoctorID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["HospitalID"],
                ["dbo.Hospital.HospitalID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["SubmittedByUserID"],
                ["dbo.UserAccount.UserID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.ForeignKeyConstraint(
                ["ReviewedByUserID"],
                ["dbo.UserAccount.UserID"],
                onupdate="NO ACTION",
                ondelete="NO ACTION",
            ),
            sa.PrimaryKeyConstraint("RequestID"),
            schema="dbo",
        )
        op.create_index(
            "IX_DoctorAvailabilityRequest_Hospital_Status_StartAt",
            "DoctorAvailabilityRequest",
            ["HospitalID", "RequestStatus", "StartAt"],
            unique=False,
            schema="dbo",
        )
        op.create_index(
            "IX_DoctorAvailabilityRequest_Doctor_StartAt",
            "DoctorAvailabilityRequest",
            ["DoctorID", "StartAt"],
            unique=False,
            schema="dbo",
        )

    op.execute(_ADD_RLS_SQL)


def downgrade() -> None:
    """Drop RLS predicates and dbo.DoctorAvailabilityRequest table."""
    op.execute(_DROP_RLS_SQL)
    op.drop_index(
        "IX_DoctorAvailabilityRequest_Doctor_StartAt",
        table_name="DoctorAvailabilityRequest",
        schema="dbo",
    )
    op.drop_index(
        "IX_DoctorAvailabilityRequest_Hospital_Status_StartAt",
        table_name="DoctorAvailabilityRequest",
        schema="dbo",
    )
    op.drop_table("DoctorAvailabilityRequest", schema="dbo")
