"""m1_multi_hospital_additive_schema

Revision ID: c4a9e2b17f30
Revises: 874789f78b30
Create Date: 2026-12-18 01:10:00.000000

M1 Additive Expansion (Zero Data Backfill, Zero Destructive Changes):
- Create dbo.Hospital, dbo.HospitalMembership, dbo.HospitalDoctor,
  dbo.HospitalPatient, and dbo.HospitalSpecialization.
- Update dbo.Role CHECK constraint to support SuperAdmin and HospitalAdmin,
  rename Admin -> HospitalAdmin in place (preserving RoleID), and seed SuperAdmin.
- Add nullable HospitalID INT NULL to the 20 approved hospital-owned / hybrid tables.
- Defer all data backfills to M2 and NOT NULL / composite FKs / RLS to M3.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

# revision identifiers, used by Alembic.
revision: str = "c4a9e2b17f30"
down_revision: str | Sequence[str] | None = "874789f78b30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_M1_TABLES: tuple[str, ...] = (
    "HospitalSpecialization",
    "HospitalPatient",
    "HospitalDoctor",
    "HospitalMembership",
    "Hospital",
)

_HOSPITAL_ID_TABLES: tuple[str, ...] = (
    "Department",
    "HospitalConfiguration",
    "HospitalHoliday",
    "DoctorDepartment",
    "DoctorWorkingHour",
    "DoctorLeave",
    "AppointmentSlot",
    "Appointment",
    "WaitingListEntry",
    "Consultation",
    "ConsultationNote",
    "Prescription",
    "PrescriptionItem",
    "TelehealthSession",
    "MedicalDocument",
    "Notification",
    "NotificationDelivery",
    "PatientConsent",
    "AuditEvent",
    "PatientRecordAccessLog",
)


def upgrade() -> None:
    """Apply M1 additive multi-hospital schema expansion."""
    # 1. New tenant root & relationship tables
    op.create_table(
        "Hospital",
        sa.Column(
            "HospitalID",
            sa.Integer(),
            sa.Identity(always=False, start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalCode", sa.NVARCHAR(length=40), nullable=False),
        sa.Column("HospitalName", sa.NVARCHAR(length=150), nullable=False),
        sa.Column("RegistrationNumber", sa.NVARCHAR(length=80), nullable=False),
        sa.Column(
            "HospitalStatus",
            sa.NVARCHAR(length=20),
            server_default=sa.text("N'Active'"),
            nullable=False,
        ),
        sa.Column(
            "CreatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.Column(
            "UpdatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "HospitalStatus IN (N'Pending', N'Active', N'Suspended', N'Inactive')",
            name=op.f("CK_Hospital_HospitalStatus"),
        ),
        sa.PrimaryKeyConstraint("HospitalID", name=op.f("PK_Hospital")),
        sa.UniqueConstraint("HospitalCode", name=op.f("UQ_Hospital_HospitalCode")),
        sa.UniqueConstraint("RegistrationNumber", name=op.f("UQ_Hospital_RegistrationNumber")),
    )

    op.create_table(
        "HospitalMembership",
        sa.Column(
            "MembershipID",
            sa.BigInteger(),
            sa.Identity(always=False, start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("UserID", sa.BigInteger(), nullable=False),
        sa.Column("RoleID", sa.Integer(), nullable=False),
        sa.Column("IsActive", mssql.BIT(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "CreatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            ["Hospital.HospitalID"],
            name=op.f("FK_HospitalMembership_HospitalID_Hospital"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["UserID"],
            ["UserAccount.UserID"],
            name=op.f("FK_HospitalMembership_UserID_UserAccount"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["RoleID"],
            ["Role.RoleID"],
            name=op.f("FK_HospitalMembership_RoleID_Role"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("MembershipID", name=op.f("PK_HospitalMembership")),
        sa.UniqueConstraint(
            "HospitalID",
            "UserID",
            "RoleID",
            name=op.f("UQ_HospitalMembership_HospitalID_UserID_RoleID"),
        ),
    )
    op.create_index(
        "IX_HospitalMembership_UserID_IsActive",
        "HospitalMembership",
        ["UserID", "IsActive"],
        unique=False,
    )

    op.create_table(
        "HospitalDoctor",
        sa.Column(
            "HospitalDoctorID",
            sa.BigInteger(),
            sa.Identity(always=False, start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("DoctorID", sa.BigInteger(), nullable=False),
        sa.Column(
            "DoctorStatus",
            sa.NVARCHAR(length=20),
            server_default=sa.text("N'Pending'"),
            nullable=False,
        ),
        sa.Column("IsOnlineEnabled", mssql.BIT(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "JoinedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "DoctorStatus IN (N'Pending', N'Active', N'Inactive')",
            name=op.f("CK_HospitalDoctor_DoctorStatus"),
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            ["Hospital.HospitalID"],
            name=op.f("FK_HospitalDoctor_HospitalID_Hospital"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["DoctorID"],
            ["Doctor.DoctorID"],
            name=op.f("FK_HospitalDoctor_DoctorID_Doctor"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("HospitalDoctorID", name=op.f("PK_HospitalDoctor")),
        sa.UniqueConstraint(
            "HospitalID",
            "DoctorID",
            name=op.f("UQ_HospitalDoctor_HospitalID_DoctorID"),
        ),
    )

    op.create_table(
        "HospitalPatient",
        sa.Column(
            "HospitalPatientID",
            sa.BigInteger(),
            sa.Identity(always=False, start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("PatientID", sa.BigInteger(), nullable=False),
        sa.Column("MedicalRecordNumber", sa.NVARCHAR(length=50), nullable=True),
        sa.Column("IsActive", mssql.BIT(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "EnrolledAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            ["Hospital.HospitalID"],
            name=op.f("FK_HospitalPatient_HospitalID_Hospital"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["PatientID"],
            ["Patient.PatientID"],
            name=op.f("FK_HospitalPatient_PatientID_Patient"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("HospitalPatientID", name=op.f("PK_HospitalPatient")),
        sa.UniqueConstraint(
            "HospitalID",
            "PatientID",
            name=op.f("UQ_HospitalPatient_HospitalID_PatientID"),
        ),
    )
    op.create_index(
        "UX_HospitalPatient_HospitalID_MedicalRecordNumber",
        "HospitalPatient",
        ["HospitalID", "MedicalRecordNumber"],
        unique=True,
        mssql_where=sa.text("MedicalRecordNumber IS NOT NULL"),
    )

    op.create_table(
        "HospitalSpecialization",
        sa.Column(
            "HospitalSpecializationID",
            sa.BigInteger(),
            sa.Identity(always=False, start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("SpecializationID", sa.Integer(), nullable=False),
        sa.Column("IsActive", mssql.BIT(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            ["Hospital.HospitalID"],
            name=op.f("FK_HospitalSpecialization_HospitalID_Hospital"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["SpecializationID"],
            ["Specialization.SpecializationID"],
            name=op.f("FK_HospitalSpecialization_SpecializationID_Specialization"),
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("HospitalSpecializationID", name=op.f("PK_HospitalSpecialization")),
        sa.UniqueConstraint(
            "HospitalID",
            "SpecializationID",
            name=op.f("UQ_HospitalSpecialization_HospitalID_SpecializationID"),
        ),
    )

    # 2. Canonical 4-role migration (preserve existing RoleID values)
    op.execute(
        """
        IF EXISTS (SELECT 1 FROM dbo.[Role] WHERE RoleName = N'SuperAdmin')
        BEGIN
            THROW 50000, N'M1 precondition failed: SuperAdmin already exists before M1.', 1;
        END;
        """
    )
    op.drop_constraint(op.f("CK_Role_RoleName"), "Role", type_="check")
    op.execute("UPDATE dbo.[Role] SET RoleName = N'HospitalAdmin' WHERE RoleName = N'Admin';")
    op.execute(
        """
        IF NOT EXISTS (SELECT 1 FROM dbo.[Role] WHERE RoleName = N'SuperAdmin')
        BEGIN
            INSERT INTO dbo.[Role] (RoleName, Description)
            VALUES (N'SuperAdmin', N'Platform-level SaaS super administrator');
        END;
        """
    )
    op.create_check_constraint(
        "RoleName",
        "Role",
        "RoleName IN (N'SuperAdmin', N'HospitalAdmin', N'Doctor', N'Patient')",
    )

    # 3. Additive nullable HospitalID columns (no NOT NULL, no composite FKs yet)
    for table_name in _HOSPITAL_ID_TABLES:
        op.add_column(table_name, sa.Column("HospitalID", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Reverse M1 additive schema expansion only after verifying zero tenant/M1 data exists."""
    # Preflight 1: Protect all 20 HospitalID columns against tenant data loss
    hospital_id_checks = "\n".join(
        f"        IF EXISTS (SELECT 1 FROM dbo.[{tbl}] WHERE HospitalID IS NOT NULL)\n"  # noqa: S608
        f"            SET @dirty_tables = CONCAT(@dirty_tables, N'{tbl}, ');"
        for tbl in _HOSPITAL_ID_TABLES
    )
    op.execute(
        f"""
        DECLARE @dirty_tables NVARCHAR(MAX) = N'';
{hospital_id_checks}
        IF LEN(@dirty_tables) > 0
        BEGIN
            DECLARE @msg_cols NVARCHAR(2048) =
                N'Cannot downgrade M1: non-NULL HospitalID data exists in: '
                + LEFT(@dirty_tables, LEN(@dirty_tables) - 1);
            THROW 50002, @msg_cols, 1;
        END;
        """
    )

    # Preflight 2: Protect all 5 M1-created tables against data loss
    m1_table_checks = "\n".join(
        f"        IF EXISTS (SELECT 1 FROM dbo.[{tbl}])\n"  # noqa: S608
        f"            SET @populated_tables = CONCAT(@populated_tables, N'{tbl}, ');"
        for tbl in _M1_TABLES
    )
    op.execute(
        f"""
        DECLARE @populated_tables NVARCHAR(MAX) = N'';
{m1_table_checks}
        IF LEN(@populated_tables) > 0
        BEGIN
            DECLARE @msg_tbls NVARCHAR(2048) =
                N'Cannot downgrade M1: populated M1 tables exist: '
                + LEFT(@populated_tables, LEN(@populated_tables) - 1);
            THROW 50003, @msg_tbls, 1;
        END;
        """
    )

    # Preflight 3: Protect SuperAdmin against every FK dependency on Role.RoleID
    op.execute(
        """
        IF EXISTS (
            SELECT 1
            FROM dbo.[Role] r
            WHERE r.RoleName = N'SuperAdmin'
              AND (
                  EXISTS (SELECT 1 FROM dbo.[UserRole] ur WHERE ur.RoleID = r.RoleID)
                  OR EXISTS (SELECT 1 FROM dbo.[HospitalMembership] hm WHERE hm.RoleID = r.RoleID)
              )
        )
        BEGIN
            THROW 50001,
                N'Cannot downgrade M1: SuperAdmin role has dependent UserRole or Membership rows.',
                1;
        END;
        """
    )

    # 4. Reverse role changes (preserving existing RoleIDs)
    op.drop_constraint(op.f("CK_Role_RoleName"), "Role", type_="check")
    op.execute("DELETE FROM dbo.[Role] WHERE RoleName = N'SuperAdmin';")
    op.execute("UPDATE dbo.[Role] SET RoleName = N'Admin' WHERE RoleName = N'HospitalAdmin';")
    op.create_check_constraint(
        "RoleName",
        "Role",
        "RoleName IN (N'Admin', N'Doctor', N'Patient')",
    )

    # 5. Drop M1-created tables in dependency order
    op.drop_table("HospitalSpecialization")
    op.drop_index(
        "UX_HospitalPatient_HospitalID_MedicalRecordNumber",
        table_name="HospitalPatient",
    )
    op.drop_table("HospitalPatient")
    op.drop_table("HospitalDoctor")
    op.drop_index("IX_HospitalMembership_UserID_IsActive", table_name="HospitalMembership")
    op.drop_table("HospitalMembership")
    op.drop_table("Hospital")

    # 6. Drop the 20 nullable HospitalID columns
    for table_name in reversed(_HOSPITAL_ID_TABLES):
        op.drop_column(table_name, "HospitalID")
