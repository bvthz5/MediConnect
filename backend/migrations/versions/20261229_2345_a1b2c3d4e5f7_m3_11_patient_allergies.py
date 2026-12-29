"""M3.11: Add PatientAllergyAssessment and PatientAllergy tables with RLS.

Revision ID: a1b2c3d4e5f7
Revises: f6a7b8c9d0e1
Create Date: 2026-12-29 23:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "a1b2c3d4e5f7"
down_revision: str | Sequence[str] | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rls_add_sql(table_name: str) -> str:
    return f"""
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
      AND pred.target_object_id = OBJECT_ID(N'dbo.{table_name}')
)
BEGIN
    ALTER SECURITY POLICY sec.HospitalTenantIsolationPolicy
        ADD FILTER PREDICATE sec.fn_rls_strict_hospital(HospitalID) ON dbo.{table_name},
        ADD BLOCK PREDICATE sec.fn_rls_strict_hospital(HospitalID) ON dbo.{table_name};
END
"""  # noqa: S608


def _rls_drop_sql(table_name: str) -> str:
    return f"""
IF EXISTS (
    SELECT 1
    FROM sys.security_predicates pred
    JOIN sys.security_policies sp ON pred.object_id = sp.object_id
    WHERE sp.name = N'HospitalTenantIsolationPolicy'
      AND pred.target_object_id = OBJECT_ID(N'dbo.{table_name}')
)
BEGIN
    ALTER SECURITY POLICY sec.HospitalTenantIsolationPolicy
        DROP FILTER PREDICATE ON dbo.{table_name},
        DROP BLOCK PREDICATE ON dbo.{table_name};
END
"""  # noqa: S608


def upgrade() -> None:
    op.create_table(
        "PatientAllergyAssessment",
        sa.Column(
            "AssessmentID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("PatientID", sa.BigInteger(), nullable=False),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column(
            "AllergyStatus",
            mssql.NVARCHAR(length=30),
            server_default=sa.text("N'NotAssessed'"),
            nullable=False,
        ),
        sa.Column("ClinicalNotes", mssql.NVARCHAR(length=500), nullable=True),
        sa.Column("AssessedByDoctorID", sa.BigInteger(), nullable=True),
        sa.Column("AssessedAt", mssql.DATETIME2(precision=3), nullable=True),
        sa.Column(
            "UpdatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "AllergyStatus IN (N'NotAssessed', N'KnownAllergies', N'NoKnownAllergies', N'Unknown')",
            name="CK_PatientAllergyAssessment_Status",
        ),
        sa.ForeignKeyConstraint(
            ["PatientID"], ["dbo.Patient.PatientID"], onupdate="NO ACTION", ondelete="NO ACTION"
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"], ["dbo.Hospital.HospitalID"], onupdate="NO ACTION", ondelete="NO ACTION"
        ),
        sa.ForeignKeyConstraint(
            ["AssessedByDoctorID"],
            ["dbo.Doctor.DoctorID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("AssessmentID"),
        sa.UniqueConstraint(
            "HospitalID", "PatientID", name="UQ_PatientAllergyAssessment_Hospital_Patient"
        ),
        schema="dbo",
    )

    op.create_table(
        "PatientAllergy",
        sa.Column(
            "AllergyID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("PatientID", sa.BigInteger(), nullable=False),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("AllergenName", mssql.NVARCHAR(length=200), nullable=False),
        sa.Column("NormalizedAllergenCode", mssql.NVARCHAR(length=100), nullable=True),
        sa.Column("AllergyCategory", mssql.NVARCHAR(length=30), nullable=False),
        sa.Column("Reaction", mssql.NVARCHAR(length=300), nullable=True),
        sa.Column("Severity", mssql.NVARCHAR(length=20), nullable=False),
        sa.Column(
            "VerificationStatus",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Unconfirmed'"),
            nullable=False,
        ),
        sa.Column("ClinicalNotes", mssql.NVARCHAR(length=1000), nullable=True),
        sa.Column(
            "RecordedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column("CreatedByDoctorID", sa.BigInteger(), nullable=False),
        sa.Column(
            "UpdatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column("IsActive", mssql.BIT(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "AllergyCategory IN (N'Medication', N'Food', N'Environmental', N'Biologic', N'Other')",
            name="CK_PatientAllergy_Category",
        ),
        sa.CheckConstraint(
            "Severity IN (N'Mild', N'Moderate', N'Severe', N'LifeThreatening', N'Unknown')",
            name="CK_PatientAllergy_Severity",
        ),
        sa.CheckConstraint(
            "VerificationStatus IN (N'Unconfirmed', N'Confirmed', N'Refuted')",
            name="CK_PatientAllergy_VerificationStatus",
        ),
        sa.ForeignKeyConstraint(
            ["PatientID"], ["dbo.Patient.PatientID"], onupdate="NO ACTION", ondelete="NO ACTION"
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"], ["dbo.Hospital.HospitalID"], onupdate="NO ACTION", ondelete="NO ACTION"
        ),
        sa.ForeignKeyConstraint(
            ["CreatedByDoctorID"],
            ["dbo.Doctor.DoctorID"],
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("AllergyID"),
        schema="dbo",
    )
    op.create_index(
        "IX_PatientAllergy_Patient_Hospital",
        "PatientAllergy",
        ["PatientID", "HospitalID", sa.literal_column("RecordedAt DESC")],
        unique=False,
        schema="dbo",
    )

    if context.get_bind().dialect.name == "mssql":
        op.execute(_rls_add_sql("PatientAllergyAssessment"))
        op.execute(_rls_add_sql("PatientAllergy"))


def downgrade() -> None:
    if context.get_bind().dialect.name == "mssql":
        op.execute(_rls_drop_sql("PatientAllergy"))
        op.execute(_rls_drop_sql("PatientAllergyAssessment"))

    op.drop_index("IX_PatientAllergy_Patient_Hospital", table_name="PatientAllergy", schema="dbo")
    op.drop_table("PatientAllergy", schema="dbo")
    op.drop_table("PatientAllergyAssessment", schema="dbo")
