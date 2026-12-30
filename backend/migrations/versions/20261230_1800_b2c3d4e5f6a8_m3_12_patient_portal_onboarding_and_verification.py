"""M3.12: Patient Portal onboarding columns, ReadAt on Notification, and verification token.

Revision ID: b2c3d4e5f6a8
Revises: a1b2c3d4e5f7
Create Date: 2026-12-30 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR

revision: str = "b2c3d4e5f6a8"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PATIENT_NEW_COLUMNS: tuple[tuple[str, sa.types.TypeEngine[object]], ...] = (
    ("Gender", NVARCHAR(30)),
    ("PreferredLanguage", NVARCHAR(40)),
    ("AddressLine1", NVARCHAR(250)),
    ("AddressLine2", NVARCHAR(250)),
    ("City", NVARCHAR(100)),
    ("District", NVARCHAR(100)),
    ("State", NVARCHAR(100)),
    ("PostalCode", NVARCHAR(20)),
    ("Country", NVARCHAR(100)),
    ("EmergencyContactName", NVARCHAR(150)),
    ("EmergencyContactRelationship", NVARCHAR(60)),
    ("EmergencyContactPhone", NVARCHAR(20)),
    ("BloodGroup", NVARCHAR(10)),
    ("KnownAllergiesNote", NVARCHAR(1000)),
    ("ChronicConditionsNote", NVARCHAR(1000)),
    ("CurrentMedicationsNote", NVARCHAR(1000)),
    ("OnboardingCompletedAt", DATETIME2(precision=3)),
)


def upgrade() -> None:
    """Add additive Patient onboarding columns, Notification.ReadAt, and verification token."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"AuthActionToken", "Patient", "Notification"}
        dialect_name = "mssql"
        existing_patient_cols: set[str] = set()
        existing_notif_cols: set[str] = set()
    else:
        bind = op.get_bind()
        dialect_name = bind.dialect.name
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())
        existing_patient_cols = (
            {col["name"] for col in inspector.get_columns("Patient")}
            if "Patient" in existing_tables
            else set()
        )
        existing_notif_cols = (
            {col["name"] for col in inspector.get_columns("Notification")}
            if "Notification" in existing_tables
            else set()
        )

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
            "CHECK (TokenType IN (N'DoctorActivation', N'HospitalAdminActivation', "
            "N'PatientEmailVerification', N'PasswordReset', N'LocalAuthEnrollment'));"
        )

    if "Patient" in existing_tables:
        for col_name, col_type in _PATIENT_NEW_COLUMNS:
            if col_name not in existing_patient_cols:
                op.add_column("Patient", sa.Column(col_name, col_type, nullable=True))

    if "Notification" in existing_tables and "ReadAt" not in existing_notif_cols:
        op.add_column("Notification", sa.Column("ReadAt", DATETIME2(precision=3), nullable=True))


def downgrade() -> None:
    """Revert additive Patient onboarding columns, Notification.ReadAt, and TokenType constraint."""
    if context.is_offline_mode():
        existing_tables: set[str] = {"AuthActionToken", "Patient", "Notification"}
        dialect_name = "mssql"
        existing_patient_cols = {name for name, _ in _PATIENT_NEW_COLUMNS}
        existing_notif_cols = {"ReadAt"}
    else:
        bind = op.get_bind()
        dialect_name = bind.dialect.name
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())
        existing_patient_cols = (
            {col["name"] for col in inspector.get_columns("Patient")}
            if "Patient" in existing_tables
            else set()
        )
        existing_notif_cols = (
            {col["name"] for col in inspector.get_columns("Notification")}
            if "Notification" in existing_tables
            else set()
        )

    if "Notification" in existing_tables and "ReadAt" in existing_notif_cols:
        op.drop_column("Notification", "ReadAt")

    if "Patient" in existing_tables:
        for col_name, _ in reversed(_PATIENT_NEW_COLUMNS):
            if col_name in existing_patient_cols:
                op.drop_column("Patient", col_name)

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
            "CHECK (TokenType IN (N'DoctorActivation', N'HospitalAdminActivation', "
            "N'PasswordReset', N'LocalAuthEnrollment'));"
        )
