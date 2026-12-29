"""M3.9: Add InvestigationRequest table and tenant isolation predicates.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-29 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "e5f6a7b8c9d0"
down_revision: str | Sequence[str] | None = "d4e5f6a7b8c9"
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
      AND pred.target_object_id = OBJECT_ID(N'dbo.InvestigationRequest')
)
BEGIN
    ALTER SECURITY POLICY sec.HospitalTenantIsolationPolicy
        ADD FILTER PREDICATE sec.fn_rls_strict_hospital(HospitalID) ON dbo.InvestigationRequest,
        ADD BLOCK PREDICATE sec.fn_rls_strict_hospital(HospitalID) ON dbo.InvestigationRequest;
END
"""

_DROP_RLS_SQL = """
IF EXISTS (
    SELECT 1
    FROM sys.security_predicates pred
    JOIN sys.security_policies sp ON pred.object_id = sp.object_id
    WHERE sp.name = N'HospitalTenantIsolationPolicy'
      AND pred.target_object_id = OBJECT_ID(N'dbo.InvestigationRequest')
)
BEGIN
    ALTER SECURITY POLICY sec.HospitalTenantIsolationPolicy
        DROP FILTER PREDICATE ON dbo.InvestigationRequest,
        DROP BLOCK PREDICATE ON dbo.InvestigationRequest;
END
"""


def upgrade() -> None:
    is_mssql = context.get_bind().dialect.name == "mssql"
    schema = "dbo" if is_mssql else None
    fk_prefix = "dbo." if is_mssql else ""

    op.create_table(
        "InvestigationRequest",
        sa.Column(
            "InvestigationRequestID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("PatientID", sa.BigInteger(), nullable=False),
        sa.Column("DoctorID", sa.BigInteger(), nullable=False),
        sa.Column("ConsultationID", sa.BigInteger(), nullable=True),
        sa.Column("MedicalDocumentID", sa.BigInteger(), nullable=True),
        sa.Column("InvestigationCategory", mssql.NVARCHAR(length=20), nullable=False),
        sa.Column("TestName", mssql.NVARCHAR(length=160), nullable=False),
        sa.Column("ClinicalIndication", mssql.NVARCHAR(length=1000), nullable=True),
        sa.Column(
            "Priority",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Routine'"),
            nullable=False,
        ),
        sa.Column(
            "InvestigationStatus",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Requested'"),
            nullable=False,
        ),
        sa.Column("FindingsSummary", mssql.NVARCHAR(length=2000), nullable=True),
        sa.Column("ClinicalInterpretation", mssql.NVARCHAR(length=2000), nullable=True),
        sa.Column(
            "RequestedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column("CompletedAt", mssql.DATETIME2(precision=3), nullable=True),
        sa.Column(
            "UpdatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "InvestigationCategory IN (N'Lab', N'Imaging')",
            name="CK_InvestigationRequest_Category",
        ),
        sa.CheckConstraint(
            "Priority IN (N'Routine', N'Urgent', N'Stat')",
            name="CK_InvestigationRequest_Priority",
        ),
        sa.CheckConstraint(
            "InvestigationStatus IN (N'Requested', N'InProgress', N'Completed', N'Cancelled')",
            name="CK_InvestigationRequest_Status",
        ),
        sa.ForeignKeyConstraint(
            ["ConsultationID"],
            [f"{fk_prefix}Consultation.ConsultationID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["DoctorID"],
            [f"{fk_prefix}Doctor.DoctorID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            [f"{fk_prefix}Hospital.HospitalID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["MedicalDocumentID"],
            [f"{fk_prefix}MedicalDocument.MedicalDocumentID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["PatientID"],
            [f"{fk_prefix}Patient.PatientID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("InvestigationRequestID"),
        schema=schema,
    )
    op.create_index(
        "IX_InvestigationRequest_Hospital_Doctor",
        "InvestigationRequest",
        ["HospitalID", "DoctorID", sa.literal_column("RequestedAt DESC")],
        unique=False,
        schema=schema,
    )
    op.create_index(
        "IX_InvestigationRequest_Patient",
        "InvestigationRequest",
        ["PatientID", sa.literal_column("RequestedAt DESC")],
        unique=False,
        schema=schema,
    )
    if is_mssql:
        op.execute(_ADD_RLS_SQL)


def downgrade() -> None:
    is_mssql = context.get_bind().dialect.name == "mssql"
    schema = "dbo" if is_mssql else None
    if is_mssql:
        op.execute(_DROP_RLS_SQL)
    op.drop_index("IX_InvestigationRequest_Patient", table_name="InvestigationRequest", schema=schema)
    op.drop_index(
        "IX_InvestigationRequest_Hospital_Doctor", table_name="InvestigationRequest", schema=schema
    )
    op.drop_table("InvestigationRequest", schema=schema)
