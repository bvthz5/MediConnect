"""Static & offline-SQL safety tests for M1 multi-hospital additive migration (c4a9e2b17f30)."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[2]
MIGRATION_PATH = (
    BACKEND_DIR
    / "migrations"
    / "versions"
    / "20261218_0110_c4a9e2b17f30_m1_multi_hospital_additive_schema.py"
)

EXPECTED_HOSPITAL_ID_TABLES: tuple[str, ...] = (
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

EXPECTED_M1_TABLES: tuple[str, ...] = (
    "HospitalSpecialization",
    "HospitalPatient",
    "HospitalDoctor",
    "HospitalMembership",
    "Hospital",
)


def _render_offline_sql(direction: str) -> str:
    buffer = StringIO()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    with redirect_stdout(buffer):
        if direction == "upgrade":
            command.upgrade(cfg, "874789f78b30:c4a9e2b17f30", sql=True)
        else:
            command.downgrade(cfg, "c4a9e2b17f30:874789f78b30", sql=True)
    return buffer.getvalue()


def test_m1_upgrade_preserves_role_constraint_ordering_and_precondition() -> None:
    """Verify M1 upgrade enforces SuperAdmin absence and orders Role DDL safely."""
    sql = _render_offline_sql("upgrade")

    precond_idx = sql.index("THROW 50000")
    drop_ck_idx = sql.index("ALTER TABLE [Role] DROP CONSTRAINT [CK_Role_RoleName]")
    rename_idx = sql.index("UPDATE dbo.[Role] SET RoleName = N'HospitalAdmin'")
    insert_idx = sql.index("INSERT INTO dbo.[Role] (RoleName, Description)")
    add_ck_idx = sql.index(
        "ALTER TABLE [Role] ADD CONSTRAINT [CK_Role_RoleName] "
        "CHECK (RoleName IN (N'SuperAdmin', N'HospitalAdmin', N'Doctor', N'Patient'))"
    )

    assert precond_idx < drop_ck_idx < rename_idx < insert_idx < add_ck_idx


def test_m1_downgrade_protects_all_20_hospital_id_columns_before_ddl() -> None:
    """Verify downgrade rejects non-NULL HospitalID tenant data across all 20 tables."""
    sql = _render_offline_sql("downgrade")

    first_ddl_idx = sql.index("ALTER TABLE [Role] DROP CONSTRAINT [CK_Role_RoleName]")
    guard_idx = sql.index("THROW 50002")
    assert guard_idx < first_ddl_idx

    for table_name in EXPECTED_HOSPITAL_ID_TABLES:
        check_snippet = f"IF EXISTS (SELECT 1 FROM dbo.[{table_name}] WHERE HospitalID IS NOT NULL)"  # noqa: S608
        assert check_snippet in sql
        assert sql.index(check_snippet) < first_ddl_idx


def test_m1_downgrade_protects_all_5_m1_tables_before_ddl() -> None:
    """Verify downgrade rejects populated M1 tables before any destructive DDL."""
    sql = _render_offline_sql("downgrade")

    first_ddl_idx = sql.index("ALTER TABLE [Role] DROP CONSTRAINT [CK_Role_RoleName]")
    guard_idx = sql.index("THROW 50003")
    assert guard_idx < first_ddl_idx

    for table_name in EXPECTED_M1_TABLES:
        check_snippet = f"IF EXISTS (SELECT 1 FROM dbo.[{table_name}])"  # noqa: S608
        assert check_snippet in sql
        assert sql.index(check_snippet) < first_ddl_idx


def test_m1_downgrade_protects_superadmin_dependencies_before_role_reversal() -> None:
    """Verify downgrade checks UserRole & HospitalMembership FKs before deleting SuperAdmin."""
    sql = _render_offline_sql("downgrade")

    guard_idx = sql.index("THROW 50001")
    drop_ck_idx = sql.index("ALTER TABLE [Role] DROP CONSTRAINT [CK_Role_RoleName]")
    delete_idx = sql.index("DELETE FROM dbo.[Role] WHERE RoleName = N'SuperAdmin'")
    rename_idx = sql.index("UPDATE dbo.[Role] SET RoleName = N'Admin'")
    add_ck_idx = sql.index(
        "ALTER TABLE [Role] ADD CONSTRAINT [CK_Role_RoleName] "
        "CHECK (RoleName IN (N'Admin', N'Doctor', N'Patient'))"
    )

    assert "dbo.[UserRole]" in sql
    assert "dbo.[HospitalMembership]" in sql
    assert guard_idx < drop_ck_idx < delete_idx < rename_idx < add_ck_idx


def test_m1_migration_file_targets_exact_parent_revision() -> None:
    """Confirm M1 remains a single revision on parent 874789f78b30."""
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    assert 'revision: str = "c4a9e2b17f30"' in content
    assert 'down_revision: str | Sequence[str] | None = "874789f78b30"' in content
