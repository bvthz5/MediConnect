"""M3.10: Add DoctorCredentialDocument, HospitalAnnouncement, ConversationThread, ThreadMessage.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-29 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import mssql

revision: str = "f6a7b8c9d0e1"
down_revision: str | Sequence[str] | None = "e5f6a7b8c9d0"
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
"""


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
"""


def upgrade() -> None:
    op.create_table(
        "DoctorCredentialDocument",
        sa.Column(
            "CredentialDocumentID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("DoctorID", sa.BigInteger(), nullable=False),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("DocumentCategory", mssql.NVARCHAR(length=40), nullable=False),
        sa.Column("Title", mssql.NVARCHAR(length=160), nullable=False),
        sa.Column("OriginalFileName", mssql.NVARCHAR(length=260), nullable=False),
        sa.Column("BlobObjectKey", mssql.NVARCHAR(length=512), nullable=False),
        sa.Column("ContentType", mssql.NVARCHAR(length=100), nullable=False),
        sa.Column(
            "VerificationStatus",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Pending'"),
            nullable=False,
        ),
        sa.Column(
            "UploadedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column("ReviewedAt", mssql.DATETIME2(precision=3), nullable=True),
        sa.Column("ReviewerNotes", mssql.NVARCHAR(length=500), nullable=True),
        sa.CheckConstraint(
            "DocumentCategory IN (N'Qualification', N'MedicalRegistration', "
            "N'BoardCertificate', N'Other')",
            name="CK_DoctorCredentialDocument_Category",
        ),
        sa.CheckConstraint(
            "VerificationStatus IN (N'Pending', N'Verified', N'Rejected')",
            name="CK_DoctorCredentialDocument_Status",
        ),
        sa.ForeignKeyConstraint(["DoctorID"], ["dbo.Doctor.DoctorID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.ForeignKeyConstraint(["HospitalID"], ["dbo.Hospital.HospitalID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.PrimaryKeyConstraint("CredentialDocumentID"),
        schema="dbo",
    )
    op.create_index(
        "IX_DoctorCredentialDocument_Doctor_Hospital",
        "DoctorCredentialDocument",
        ["DoctorID", "HospitalID", sa.literal_column("UploadedAt DESC")],
        unique=False,
        schema="dbo",
    )

    op.create_table(
        "HospitalAnnouncement",
        sa.Column(
            "AnnouncementID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("CreatedByUserID", sa.BigInteger(), nullable=False),
        sa.Column("Title", mssql.NVARCHAR(length=160), nullable=False),
        sa.Column("Body", mssql.NVARCHAR(length=2000), nullable=False),
        sa.Column(
            "TargetAudience",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Doctors'"),
            nullable=False,
        ),
        sa.Column(
            "Priority",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Normal'"),
            nullable=False,
        ),
        sa.Column("IsActive", mssql.BIT(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "PublishedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column("ExpiresAt", mssql.DATETIME2(precision=3), nullable=True),
        sa.CheckConstraint(
            "TargetAudience IN (N'All', N'Doctors', N'Admins')",
            name="CK_HospitalAnnouncement_Audience",
        ),
        sa.CheckConstraint(
            "Priority IN (N'Normal', N'Important', N'Urgent')",
            name="CK_HospitalAnnouncement_Priority",
        ),
        sa.ForeignKeyConstraint(["HospitalID"], ["dbo.Hospital.HospitalID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.ForeignKeyConstraint(["CreatedByUserID"], ["dbo.UserAccount.UserID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.PrimaryKeyConstraint("AnnouncementID"),
        schema="dbo",
    )
    op.create_index(
        "IX_HospitalAnnouncement_Hospital_Active",
        "HospitalAnnouncement",
        ["HospitalID", "IsActive", sa.literal_column("PublishedAt DESC")],
        unique=False,
        schema="dbo",
    )

    op.create_table(
        "ConversationThread",
        sa.Column(
            "ThreadID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("DoctorID", sa.BigInteger(), nullable=False),
        sa.Column("PatientID", sa.BigInteger(), nullable=False),
        sa.Column("ConsultationID", sa.BigInteger(), nullable=True),
        sa.Column("Subject", mssql.NVARCHAR(length=200), nullable=False),
        sa.Column(
            "ThreadStatus",
            mssql.NVARCHAR(length=20),
            server_default=sa.text("N'Open'"),
            nullable=False,
        ),
        sa.Column(
            "CreatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column(
            "LastMessageAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "ThreadStatus IN (N'Open', N'Closed')",
            name="CK_ConversationThread_Status",
        ),
        sa.ForeignKeyConstraint(["HospitalID"], ["dbo.Hospital.HospitalID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.ForeignKeyConstraint(["DoctorID"], ["dbo.Doctor.DoctorID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.ForeignKeyConstraint(["PatientID"], ["dbo.Patient.PatientID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.ForeignKeyConstraint(["ConsultationID"], ["dbo.Consultation.ConsultationID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.PrimaryKeyConstraint("ThreadID"),
        schema="dbo",
    )
    op.create_index(
        "IX_ConversationThread_Doctor_Hospital",
        "ConversationThread",
        ["DoctorID", "HospitalID", sa.literal_column("LastMessageAt DESC")],
        unique=False,
        schema="dbo",
    )

    op.create_table(
        "ThreadMessage",
        sa.Column(
            "MessageID",
            sa.BigInteger(),
            sa.Identity(start=1, increment=1),
            nullable=False,
        ),
        sa.Column("ThreadID", sa.BigInteger(), nullable=False),
        sa.Column("SenderUserID", sa.BigInteger(), nullable=False),
        sa.Column("SenderRole", mssql.NVARCHAR(length=30), nullable=False),
        sa.Column("Body", mssql.NVARCHAR(length=2000), nullable=False),
        sa.Column("IsRead", mssql.BIT(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "SentAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "SenderRole IN (N'Doctor', N'Patient')",
            name="CK_ThreadMessage_SenderRole",
        ),
        sa.ForeignKeyConstraint(["ThreadID"], ["dbo.ConversationThread.ThreadID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.ForeignKeyConstraint(["SenderUserID"], ["dbo.UserAccount.UserID"], onupdate="NO ACTION", ondelete="NO ACTION"),
        sa.PrimaryKeyConstraint("MessageID"),
        schema="dbo",
    )
    op.create_index(
        "IX_ThreadMessage_Thread_SentAt",
        "ThreadMessage",
        ["ThreadID", "SentAt"],
        unique=False,
        schema="dbo",
    )

    if context.get_bind().dialect.name == "mssql":
        op.execute(_rls_add_sql("DoctorCredentialDocument"))
        op.execute(_rls_add_sql("HospitalAnnouncement"))
        op.execute(_rls_add_sql("ConversationThread"))


def downgrade() -> None:
    if context.get_bind().dialect.name == "mssql":
        op.execute(_rls_drop_sql("ConversationThread"))
        op.execute(_rls_drop_sql("HospitalAnnouncement"))
        op.execute(_rls_drop_sql("DoctorCredentialDocument"))

    op.drop_index("IX_ThreadMessage_Thread_SentAt", table_name="ThreadMessage", schema="dbo")
    op.drop_table("ThreadMessage", schema="dbo")

    op.drop_index("IX_ConversationThread_Doctor_Hospital", table_name="ConversationThread", schema="dbo")
    op.drop_table("ConversationThread", schema="dbo")

    op.drop_index("IX_HospitalAnnouncement_Hospital_Active", table_name="HospitalAnnouncement", schema="dbo")
    op.drop_table("HospitalAnnouncement", schema="dbo")

    op.drop_index(
        "IX_DoctorCredentialDocument_Doctor_Hospital",
        table_name="DoctorCredentialDocument",
        schema="dbo",
    )
    op.drop_table("DoctorCredentialDocument", schema="dbo")
