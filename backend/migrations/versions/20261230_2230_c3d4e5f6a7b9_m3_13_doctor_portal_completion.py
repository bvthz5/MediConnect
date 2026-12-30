"""M3.13: Doctor Portal completion schema extensions.

Adds consultation note drafts/amendments, doctor profile persistence,
credential reviewer attribution, notification read receipts, and preferences.

Revision ID: c3d4e5f6a7b9
Revises: b2c3d4e5f6a8
Create Date: 2026-12-30 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR

revision: str = "c3d4e5f6a7b9"
down_revision: str | Sequence[str] | None = "b2c3d4e5f6a8"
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
    """Apply additive, backward-compatible Doctor Portal schema extensions."""
    if context.is_offline_mode():
        dialect_name = "mssql"
        schema_name: str | None = "dbo"
        existing_tables: set[str] = {
            "ConsultationNote",
            "Doctor",
            "DoctorCredentialDocument",
        }
        existing_note_cols: set[str] = set()
        existing_doctor_cols: set[str] = set()
        existing_cred_cols: set[str] = set()
    else:
        bind = op.get_bind()
        dialect_name = bind.dialect.name
        schema_name = "dbo" if dialect_name == "mssql" else None
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names(schema=schema_name))
        existing_note_cols = (
            {col["name"] for col in inspector.get_columns("ConsultationNote", schema=schema_name)}
            if "ConsultationNote" in existing_tables
            else set()
        )
        existing_doctor_cols = (
            {col["name"] for col in inspector.get_columns("Doctor", schema=schema_name)}
            if "Doctor" in existing_tables
            else set()
        )
        existing_cred_cols = (
            {
                col["name"]
                for col in inspector.get_columns("DoctorCredentialDocument", schema=schema_name)
            }
            if "DoctorCredentialDocument" in existing_tables
            else set()
        )

    fk_prefix = f"{schema_name}." if schema_name else ""

    # 1. ConsultationNote: NoteStatus, AmendedFromNoteID, AmendmentReason, UpdatedAt
    if "ConsultationNote" in existing_tables:
        if "NoteStatus" not in existing_note_cols:
            op.add_column(
                "ConsultationNote",
                sa.Column(
                    "NoteStatus",
                    NVARCHAR(20),
                    nullable=False,
                    server_default=sa.text("N'Finalized'"),
                ),
                schema=schema_name,
            )
            op.create_check_constraint(
                "CK_ConsultationNote_NoteStatus",
                "ConsultationNote",
                "NoteStatus IN (N'Draft', N'Finalized', N'Amended')",
                schema=schema_name,
            )
        if "AmendedFromNoteID" not in existing_note_cols:
            op.add_column(
                "ConsultationNote",
                sa.Column(
                    "AmendedFromNoteID",
                    sa.BigInteger(),
                    sa.ForeignKey(
                        f"{fk_prefix}ConsultationNote.NoteID",
                        ondelete="NO ACTION",
                        onupdate="NO ACTION",
                    ),
                    nullable=True,
                ),
                schema=schema_name,
            )
        if "AmendmentReason" not in existing_note_cols:
            op.add_column(
                "ConsultationNote",
                sa.Column("AmendmentReason", NVARCHAR(500), nullable=True),
                schema=schema_name,
            )
        if "UpdatedAt" not in existing_note_cols:
            op.add_column(
                "ConsultationNote",
                sa.Column("UpdatedAt", DATETIME2(precision=3), nullable=True),
                schema=schema_name,
            )

    # 2. Doctor: Qualifications, ExperienceYears, LanguagesSpoken, and profile photo columns
    if "Doctor" in existing_tables:
        if "Qualifications" not in existing_doctor_cols:
            op.add_column(
                "Doctor",
                sa.Column("Qualifications", NVARCHAR(500), nullable=True),
                schema=schema_name,
            )
        if "ExperienceYears" not in existing_doctor_cols:
            op.add_column(
                "Doctor",
                sa.Column("ExperienceYears", sa.Integer(), nullable=True),
                schema=schema_name,
            )
        if "LanguagesSpoken" not in existing_doctor_cols:
            op.add_column(
                "Doctor",
                sa.Column("LanguagesSpoken", NVARCHAR(300), nullable=True),
                schema=schema_name,
            )
        if "ProfilePhotoBlobKey" not in existing_doctor_cols:
            op.add_column(
                "Doctor",
                sa.Column("ProfilePhotoBlobKey", NVARCHAR(512), nullable=True),
                schema=schema_name,
            )
        if "ProfilePhotoContentType" not in existing_doctor_cols:
            op.add_column(
                "Doctor",
                sa.Column("ProfilePhotoContentType", NVARCHAR(100), nullable=True),
                schema=schema_name,
            )

    # 3. DoctorCredentialDocument: ReviewedByUserID
    if (
        "DoctorCredentialDocument" in existing_tables
        and "ReviewedByUserID" not in existing_cred_cols
    ):
        op.add_column(
            "DoctorCredentialDocument",
            sa.Column(
                "ReviewedByUserID",
                sa.BigInteger(),
                sa.ForeignKey(
                    f"{fk_prefix}UserAccount.UserID",
                    ondelete="NO ACTION",
                    onupdate="NO ACTION",
                ),
                nullable=True,
            ),
            schema=schema_name,
        )

    # 4. DoctorNotificationReceipt
    if "DoctorNotificationReceipt" not in existing_tables:
        op.create_table(
            "DoctorNotificationReceipt",
            sa.Column(
                "ReceiptID", sa.BigInteger(), sa.Identity(start=1, increment=1), primary_key=True
            ),
            sa.Column(
                "DoctorID",
                sa.BigInteger(),
                sa.ForeignKey(
                    f"{fk_prefix}Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"
                ),
                nullable=False,
            ),
            sa.Column(
                "HospitalID",
                sa.Integer(),
                sa.ForeignKey(
                    f"{fk_prefix}Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"
                ),
                nullable=False,
            ),
            sa.Column("NotificationKey", NVARCHAR(120), nullable=False),
            sa.Column(
                "ReadAt",
                DATETIME2(precision=3),
                nullable=False,
                server_default=sa.text("SYSUTCDATETIME()"),
            ),
            sa.UniqueConstraint(
                "DoctorID",
                "HospitalID",
                "NotificationKey",
                name="UQ_DoctorNotificationReceipt_Doctor_Hospital_Key",
            ),
            schema=schema_name,
        )
        op.create_index(
            "IX_DoctorNotificationReceipt_Doctor_Hospital",
            "DoctorNotificationReceipt",
            ["DoctorID", "HospitalID"],
            schema=schema_name,
        )

    # 5. DoctorPreference
    if "DoctorPreference" not in existing_tables:
        op.create_table(
            "DoctorPreference",
            sa.Column(
                "PreferenceID",
                sa.BigInteger(),
                sa.Identity(start=1, increment=1),
                primary_key=True,
            ),
            sa.Column(
                "DoctorID",
                sa.BigInteger(),
                sa.ForeignKey(
                    f"{fk_prefix}Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"
                ),
                nullable=False,
            ),
            sa.Column(
                "HospitalID",
                sa.Integer(),
                sa.ForeignKey(
                    f"{fk_prefix}Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"
                ),
                nullable=False,
            ),
            sa.Column("NotifyAppointments", BIT(), nullable=False, server_default=sa.text("1")),
            sa.Column("NotifyInvestigations", BIT(), nullable=False, server_default=sa.text("1")),
            sa.Column("NotifyLeaveDecisions", BIT(), nullable=False, server_default=sa.text("1")),
            sa.Column("NotifyCredentials", BIT(), nullable=False, server_default=sa.text("1")),
            sa.Column("CompactScheduleView", BIT(), nullable=False, server_default=sa.text("0")),
            sa.Column(
                "PreferredLanguage", NVARCHAR(20), nullable=False, server_default=sa.text("N'en'")
            ),
            sa.Column(
                "DateFormat", NVARCHAR(20), nullable=False, server_default=sa.text("N'DD/MM/YYYY'")
            ),
            sa.Column("TimeFormat", NVARCHAR(10), nullable=False, server_default=sa.text("N'12h'")),
            sa.Column(
                "ThemePreference", NVARCHAR(20), nullable=False, server_default=sa.text("N'light'")
            ),
            sa.Column(
                "UpdatedAt",
                DATETIME2(precision=3),
                nullable=False,
                server_default=sa.text("SYSUTCDATETIME()"),
            ),
            sa.UniqueConstraint(
                "DoctorID", "HospitalID", name="UQ_DoctorPreference_Doctor_Hospital"
            ),
            sa.CheckConstraint(
                "TimeFormat IN (N'12h', N'24h')", name="CK_DoctorPreference_TimeFormat"
            ),
            sa.CheckConstraint(
                "ThemePreference IN (N'light', N'dark', N'system')",
                name="CK_DoctorPreference_ThemePreference",
            ),
            schema=schema_name,
        )

    if dialect_name == "mssql":
        op.execute(_rls_add_sql("DoctorNotificationReceipt"))
        op.execute(_rls_add_sql("DoctorPreference"))


def downgrade() -> None:
    """Revert M3.13 additive Doctor Portal schema extensions."""
    if context.is_offline_mode():
        dialect_name = "mssql"
        schema_name: str | None = "dbo"
        existing_tables: set[str] = {
            "DoctorPreference",
            "DoctorNotificationReceipt",
            "DoctorCredentialDocument",
            "Doctor",
            "ConsultationNote",
        }
        existing_note_cols = {"NoteStatus", "AmendedFromNoteID", "AmendmentReason", "UpdatedAt"}
        existing_doctor_cols = {
            "Qualifications",
            "ExperienceYears",
            "LanguagesSpoken",
            "ProfilePhotoBlobKey",
            "ProfilePhotoContentType",
        }
        existing_cred_cols = {"ReviewedByUserID"}
    else:
        bind = op.get_bind()
        dialect_name = bind.dialect.name
        schema_name = "dbo" if dialect_name == "mssql" else None
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names(schema=schema_name))
        existing_note_cols = (
            {col["name"] for col in inspector.get_columns("ConsultationNote", schema=schema_name)}
            if "ConsultationNote" in existing_tables
            else set()
        )
        existing_doctor_cols = (
            {col["name"] for col in inspector.get_columns("Doctor", schema=schema_name)}
            if "Doctor" in existing_tables
            else set()
        )
        existing_cred_cols = (
            {
                col["name"]
                for col in inspector.get_columns("DoctorCredentialDocument", schema=schema_name)
            }
            if "DoctorCredentialDocument" in existing_tables
            else set()
        )

    if dialect_name == "mssql":
        op.execute(_rls_drop_sql("DoctorPreference"))
        op.execute(_rls_drop_sql("DoctorNotificationReceipt"))

    if "DoctorPreference" in existing_tables:
        op.drop_table("DoctorPreference", schema=schema_name)

    if "DoctorNotificationReceipt" in existing_tables:
        op.drop_table("DoctorNotificationReceipt", schema=schema_name)

    if "DoctorCredentialDocument" in existing_tables and "ReviewedByUserID" in existing_cred_cols:
        op.drop_column("DoctorCredentialDocument", "ReviewedByUserID", schema=schema_name)

    if "Doctor" in existing_tables:
        for col in (
            "ProfilePhotoContentType",
            "ProfilePhotoBlobKey",
            "LanguagesSpoken",
            "ExperienceYears",
            "Qualifications",
        ):
            if col in existing_doctor_cols:
                op.drop_column("Doctor", col, schema=schema_name)

    if "ConsultationNote" in existing_tables:
        for col in ("UpdatedAt", "AmendmentReason", "AmendedFromNoteID", "NoteStatus"):
            if col in existing_note_cols:
                op.drop_column("ConsultationNote", col, schema=schema_name)
