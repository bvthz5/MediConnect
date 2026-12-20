"""M2.2H-C3.6: SQL Server RLS predicate functions and security policy (STATE = OFF).

Revision ID: a3c9e1b72f04
Revises: f4a2b8c91d12
Create Date: 2026-12-19 15:45:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3c9e1b72f04"
down_revision: str | Sequence[str] | None = "f4a2b8c91d12"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STRICT_TABLES: tuple[str, ...] = (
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
)

_FN_STRICT = """
CREATE FUNCTION sec.fn_rls_strict_hospital(@HospitalID INT)
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN (
    SELECT 1 AS fn_access_result
    WHERE
        IS_MEMBER(N'db_owner') = 1
        OR (
            IS_MEMBER(N'sec_migration_bypass') = 1
            AND TRY_CAST(SESSION_CONTEXT(N'rls_bypass') AS BIT) = 1
        )
        OR (
            @HospitalID IS NOT NULL
            AND @HospitalID = TRY_CAST(SESSION_CONTEXT(N'hospital_id') AS INT)
        )
);
"""

_FN_PATIENT_HYBRID = """
CREATE FUNCTION sec.fn_rls_patient_hybrid(@HospitalID INT, @PatientID BIGINT)
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN (
    SELECT 1 AS fn_access_result
    WHERE
        IS_MEMBER(N'db_owner') = 1
        OR (
            IS_MEMBER(N'sec_migration_bypass') = 1
            AND TRY_CAST(SESSION_CONTEXT(N'rls_bypass') AS BIT) = 1
        )
        OR (
            @HospitalID IS NOT NULL
            AND @HospitalID = TRY_CAST(SESSION_CONTEXT(N'hospital_id') AS INT)
        )
        OR (
            @HospitalID IS NULL
            AND TRY_CAST(SESSION_CONTEXT(N'is_global_patient_self') AS BIT) = 1
            AND @PatientID = TRY_CAST(SESSION_CONTEXT(N'patient_id') AS BIGINT)
        )
);
"""

_FN_AUDIT_TENANT = """
CREATE FUNCTION sec.fn_rls_audit_tenant(@HospitalID INT)
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN (
    SELECT 1 AS fn_access_result
    WHERE
        IS_MEMBER(N'db_owner') = 1
        OR (
            IS_MEMBER(N'sec_migration_bypass') = 1
            AND TRY_CAST(SESSION_CONTEXT(N'rls_bypass') AS BIT) = 1
        )
        OR (
            @HospitalID IS NOT NULL
            AND @HospitalID = TRY_CAST(SESSION_CONTEXT(N'hospital_id') AS INT)
        )
        OR (
            @HospitalID IS NULL
            AND USER_NAME() = N'sec_audit_executor'
        )
);
"""

_FN_AUDIT_IMMUTABLE = """
CREATE FUNCTION sec.fn_rls_audit_immutable()
RETURNS TABLE
WITH SCHEMABINDING
AS
RETURN (
    SELECT 1 AS fn_access_result
    WHERE
        IS_MEMBER(N'db_owner') = 1
        OR (
            IS_MEMBER(N'sec_migration_bypass') = 1
            AND TRY_CAST(SESSION_CONTEXT(N'rls_bypass') AS BIT) = 1
        )
);
"""


def _table_predicates(fn_expr: str, table: str) -> list[str]:
    return [
        f"    ADD FILTER PREDICATE {fn_expr} ON dbo.{table}",
        f"    ADD BLOCK PREDICATE {fn_expr} ON dbo.{table} AFTER INSERT",
        f"    ADD BLOCK PREDICATE {fn_expr} ON dbo.{table} BEFORE UPDATE",
        f"    ADD BLOCK PREDICATE {fn_expr} ON dbo.{table} AFTER UPDATE",
        f"    ADD BLOCK PREDICATE {fn_expr} ON dbo.{table} BEFORE DELETE",
    ]


def _build_create_policy_sql() -> str:
    clauses: list[str] = []
    for tbl in _STRICT_TABLES:
        clauses.extend(_table_predicates("sec.fn_rls_strict_hospital(HospitalID)", tbl))

    for tbl in ("PatientConsent", "PatientRecordAccessLog"):
        clauses.extend(_table_predicates("sec.fn_rls_patient_hybrid(HospitalID, PatientID)", tbl))

    clauses.extend(
        [
            "    ADD FILTER PREDICATE sec.fn_rls_audit_tenant(HospitalID) ON dbo.AuditEvent",
            (
                "    ADD BLOCK PREDICATE sec.fn_rls_audit_tenant(HospitalID)"
                " ON dbo.AuditEvent AFTER INSERT"
            ),
            "    ADD BLOCK PREDICATE sec.fn_rls_audit_immutable() ON dbo.AuditEvent BEFORE UPDATE",
            "    ADD BLOCK PREDICATE sec.fn_rls_audit_immutable() ON dbo.AuditEvent AFTER UPDATE",
            "    ADD BLOCK PREDICATE sec.fn_rls_audit_immutable() ON dbo.AuditEvent BEFORE DELETE",
        ]
    )

    body = ",\n".join(clauses)
    return (
        "CREATE SECURITY POLICY sec.HospitalTenantIsolationPolicy\n"
        f"{body}\n"
        "WITH (STATE = OFF, SCHEMABINDING = ON);"
    )


def upgrade() -> None:
    """Create sec schema (if absent), 4 RLS predicate functions, and policy (STATE = OFF)."""
    op.execute("IF SCHEMA_ID(N'sec') IS NULL EXEC(N'CREATE SCHEMA [sec] AUTHORIZATION [dbo]');")
    op.execute(_FN_STRICT)
    op.execute(_FN_PATIENT_HYBRID)
    op.execute(_FN_AUDIT_TENANT)
    op.execute(_FN_AUDIT_IMMUTABLE)
    op.execute(_build_create_policy_sql())


def downgrade() -> None:
    """Drop the RLS security policy and the 4 RLS predicate functions."""
    op.execute("DROP SECURITY POLICY IF EXISTS sec.HospitalTenantIsolationPolicy;")
    op.execute("DROP FUNCTION IF EXISTS sec.fn_rls_audit_immutable;")
    op.execute("DROP FUNCTION IF EXISTS sec.fn_rls_audit_tenant;")
    op.execute("DROP FUNCTION IF EXISTS sec.fn_rls_patient_hybrid;")
    op.execute("DROP FUNCTION IF EXISTS sec.fn_rls_strict_hospital;")
