"""M2.2D-C: Deterministic HospitalID backfill, NOT NULL, FKs, and composite constraints.

Revision ID: d7e4b2a91c03
Revises: c4a9e2b17f30
Create Date: 2026-12-19 00:15:00.000000+00:00
"""

import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "d7e4b2a91c03"
down_revision: str | Sequence[str] | None = "c4a9e2b17f30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_TEST_HOSPITAL_CODE = "MEDICONNECT_TEST"

STRICT_HOSPITAL_OWNED_TABLES: tuple[str, ...] = (
    "Department",
    "HospitalConfiguration",
    "HospitalHoliday",
    "DoctorWorkingHour",
    "DoctorLeave",
    "AppointmentSlot",
    "WaitingListEntry",
    "DoctorDepartment",
    "Appointment",
    "Consultation",
    "TelehealthSession",
    "Notification",
    "ConsultationNote",
    "Prescription",
    "MedicalDocument",
    "NotificationDelivery",
    "PrescriptionItem",
)

HYBRID_TABLES: tuple[str, ...] = (
    "PatientConsent",
    "PatientRecordAccessLog",
    "AuditEvent",
)

ALL_HOSPITAL_ID_TABLES: tuple[str, ...] = STRICT_HOSPITAL_OWNED_TABLES + HYBRID_TABLES

TIER_0_TABLES: tuple[str, ...] = (
    "Department",
    "HospitalConfiguration",
    "HospitalHoliday",
    "DoctorWorkingHour",
    "DoctorLeave",
    "AppointmentSlot",
    "WaitingListEntry",
)

PARENT_CHILD_RELATIONSHIPS: tuple[tuple[str, str, str, str], ...] = (
    (
        "DoctorDepartment->Department",
        "dbo.DoctorDepartment dd INNER JOIN dbo.Department d ON dd.DepartmentID = d.DepartmentID",
        "dd",
        "d",
    ),
    (
        "Appointment->AppointmentSlot",
        "dbo.Appointment a INNER JOIN dbo.AppointmentSlot s ON a.SlotID = s.SlotID",
        "a",
        "s",
    ),
    (
        "Consultation->Appointment",
        "dbo.Consultation c INNER JOIN dbo.Appointment a ON c.AppointmentID = a.AppointmentID",
        "c",
        "a",
    ),
    (
        "ConsultationNote->Consultation",
        "dbo.ConsultationNote cn "
        "INNER JOIN dbo.Consultation c ON cn.ConsultationID = c.ConsultationID",
        "cn",
        "c",
    ),
    (
        "Prescription->Consultation",
        "dbo.Prescription p INNER JOIN dbo.Consultation c ON p.ConsultationID = c.ConsultationID",
        "p",
        "c",
    ),
    (
        "PrescriptionItem->Prescription",
        "dbo.PrescriptionItem pi "
        "INNER JOIN dbo.Prescription p ON pi.PrescriptionID = p.PrescriptionID",
        "pi",
        "p",
    ),
    (
        "TelehealthSession->Appointment",
        "dbo.TelehealthSession ts "
        "INNER JOIN dbo.Appointment a ON ts.AppointmentID = a.AppointmentID",
        "ts",
        "a",
    ),
    (
        "NotificationDelivery->Notification",
        "dbo.NotificationDelivery nd "
        "INNER JOIN dbo.Notification n ON nd.NotificationID = n.NotificationID",
        "nd",
        "n",
    ),
)

COMPOSITE_CONSTRAINT_SPECS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "HospitalConfiguration",
        "UQ_HospitalConfiguration_ConfigKey",
        "UQ_HospitalConfiguration_HospitalID_ConfigKey",
        ("HospitalID", "ConfigKey"),
    ),
    (
        "Department",
        "UQ_Department_DepartmentName",
        "UQ_Department_HospitalID_DepartmentName",
        ("HospitalID", "DepartmentName"),
    ),
    (
        "HospitalHoliday",
        "UQ_HospitalHoliday_HolidayDate",
        "UQ_HospitalHoliday_HospitalID_HolidayDate",
        ("HospitalID", "HolidayDate"),
    ),
)


def _validate_hospital_code_value(raw_value: str, source_name: str) -> str:
    code = raw_value.strip()
    if not code or any(ch.isspace() for ch in code):
        raise RuntimeError(
            f"Invalid {source_name} for M2.2D-C migration: empty or whitespace is not allowed."
        )
    return code


def resolve_target_hospital_code() -> str:
    """Resolve the explicit HospitalCode from Alembic -x and/or environment variable."""
    x_args = context.get_x_argument(as_dictionary=True)
    has_x = "hospital_code" in x_args
    has_env = "MEDICONNECT_BACKFILL_HOSPITAL_CODE" in os.environ

    x_val = (
        _validate_hospital_code_value(str(x_args["hospital_code"]), "Alembic -x hospital_code")
        if has_x
        else None
    )
    env_val = (
        _validate_hospital_code_value(
            os.environ["MEDICONNECT_BACKFILL_HOSPITAL_CODE"],
            "MEDICONNECT_BACKFILL_HOSPITAL_CODE",
        )
        if has_env
        else None
    )

    if x_val is not None and env_val is not None:
        if x_val != env_val:
            raise RuntimeError(
                "Conflicting HospitalCode between Alembic -x and "
                "MEDICONNECT_BACKFILL_HOSPITAL_CODE."
            )
        return x_val
    if x_val is not None:
        return x_val
    if env_val is not None:
        return env_val
    return DEFAULT_TEST_HOSPITAL_CODE


def resolve_active_hospital_id(conn: sa.engine.Connection, hospital_code: str) -> int:
    """Fail-closed lookup of exactly one Active Hospital matching hospital_code."""
    rows = conn.execute(
        sa.text(
            "SELECT HospitalID, HospitalStatus FROM dbo.Hospital "
            "WHERE HospitalCode = :hospital_code"
        ),
        {"hospital_code": hospital_code},
    ).all()
    if len(rows) == 0:
        raise RuntimeError(f"M2.2D-C ABORT: Target HospitalCode {hospital_code!r} does not exist.")
    if len(rows) > 1:
        raise RuntimeError(
            f"M2.2D-C ABORT: Ambiguous duplicate HospitalCode {hospital_code!r} ({len(rows)} rows)."
        )
    hospital_id, status = int(rows[0][0]), str(rows[0][1])
    if status != "Active":
        raise RuntimeError(
            f"M2.2D-C ABORT: Target HospitalCode {hospital_code!r} "
            f"has status {status!r}, expected 'Active'."
        )
    if hospital_id <= 0:
        raise RuntimeError(f"M2.2D-C ABORT: Invalid HospitalID {hospital_id} resolved.")
    return hospital_id


def assert_parent_child_consistency(conn: sa.engine.Connection) -> None:
    """Detect non-NULL mismatches and NULL/non-NULL asymmetry across all 8 relationships."""
    for label, join_clause, c_alias, p_alias in PARENT_CHILD_RELATIONSHIPS:
        sql = (
            f"SELECT COUNT(*) FROM {join_clause} "  # noqa: S608
            f"WHERE ({c_alias}.HospitalID IS NOT NULL "
            f"AND {p_alias}.HospitalID IS NOT NULL "
            f"AND {c_alias}.HospitalID <> {p_alias}.HospitalID) "
            f"OR ({c_alias}.HospitalID IS NOT NULL AND {p_alias}.HospitalID IS NULL) "
            f"OR ({c_alias}.HospitalID IS NULL AND {p_alias}.HospitalID IS NOT NULL)"
        )
        cnt = int(conn.execute(sa.text(sql)).scalar_one() or 0)
        if cnt != 0:
            raise RuntimeError(
                f"M2.2D-C ABORT: Parent/child HospitalID mismatch in {label} ({cnt} rows)."
            )


def assert_no_orphan_hospital_ids(conn: sa.engine.Connection) -> None:
    """Verify zero non-NULL orphan HospitalIDs across all 20 HospitalID tables."""
    for tbl in ALL_HOSPITAL_ID_TABLES:
        orphan_sql = (
            f"SELECT COUNT(*) FROM dbo.[{tbl}] t WHERE t.HospitalID IS NOT NULL "  # noqa: S608
            "AND NOT EXISTS "
            "(SELECT 1 FROM dbo.Hospital h WHERE h.HospitalID = t.HospitalID)"
        )
        orphan_cnt = int(conn.execute(sa.text(orphan_sql)).scalar_one() or 0)
        if orphan_cnt != 0:
            raise RuntimeError(f"M2.2D-C ABORT: {tbl} has {orphan_cnt} orphan HospitalID rows.")


def assert_no_orphans_or_nulls(conn: sa.engine.Connection) -> None:
    """Verify zero NULL HospitalIDs on 17 strict tables and zero orphan HospitalIDs on all 20."""
    for tbl in STRICT_HOSPITAL_OWNED_TABLES:
        null_cnt = int(
            conn.execute(
                sa.text(f"SELECT COUNT(*) FROM dbo.[{tbl}] WHERE HospitalID IS NULL")  # noqa: S608
            ).scalar_one()
            or 0
        )
        if null_cnt != 0:
            raise RuntimeError(
                f"M2.2D-C ABORT: {tbl} still has {null_cnt} NULL HospitalID rows after backfill."
            )

    assert_no_orphan_hospital_ids(conn)


def assert_no_composite_duplicates(conn: sa.engine.Connection) -> None:
    """Verify zero duplicate composite keys before creating unique constraints."""
    for tbl, _old_uq, _new_uq, cols in COMPOSITE_CONSTRAINT_SPECS:
        col_list = ", ".join(cols)
        dup_sql = (
            f"SELECT {col_list}, COUNT(*) AS Cnt FROM dbo.[{tbl}] "  # noqa: S608
            f"GROUP BY {col_list} HAVING COUNT(*) > 1"
        )
        dup_rows = conn.execute(sa.text(dup_sql)).all()
        if dup_rows:
            raise RuntimeError(
                f"M2.2D-C ABORT: Duplicate composite keys found in {tbl} ({col_list})."
            )


def run_online_backfill(conn: sa.engine.Connection, default_hospital_id: int) -> dict[str, int]:
    """Execute deterministic Tier 0-4 + selective AuditEvent backfill (WHERE HospitalID IS NULL)."""
    affected: dict[str, int] = {}

    # Tier 0
    for tbl in TIER_0_TABLES:
        res = conn.execute(
            sa.text(f"UPDATE dbo.[{tbl}] SET HospitalID = :hid WHERE HospitalID IS NULL"),  # noqa: S608
            {"hid": default_hospital_id},
        )
        affected[tbl] = int(res.rowcount or 0)

    # Tier 1
    res_dd = conn.execute(
        sa.text(
            "UPDATE dd SET dd.HospitalID = d.HospitalID "
            "FROM dbo.DoctorDepartment dd "
            "INNER JOIN dbo.Department d ON dd.DepartmentID = d.DepartmentID "
            "WHERE dd.HospitalID IS NULL"
        )
    )
    affected["DoctorDepartment"] = int(res_dd.rowcount or 0)

    res_appt = conn.execute(
        sa.text(
            "UPDATE a SET a.HospitalID = s.HospitalID "
            "FROM dbo.Appointment a "
            "INNER JOIN dbo.AppointmentSlot s ON a.SlotID = s.SlotID "
            "WHERE a.HospitalID IS NULL"
        )
    )
    affected["Appointment"] = int(res_appt.rowcount or 0)

    # Tier 2
    res_cons = conn.execute(
        sa.text(
            "UPDATE c SET c.HospitalID = a.HospitalID "
            "FROM dbo.Consultation c "
            "INNER JOIN dbo.Appointment a ON c.AppointmentID = a.AppointmentID "
            "WHERE c.HospitalID IS NULL"
        )
    )
    affected["Consultation"] = int(res_cons.rowcount or 0)

    res_th = conn.execute(
        sa.text(
            "UPDATE ts SET ts.HospitalID = a.HospitalID "
            "FROM dbo.TelehealthSession ts "
            "INNER JOIN dbo.Appointment a ON ts.AppointmentID = a.AppointmentID "
            "WHERE ts.HospitalID IS NULL"
        )
    )
    affected["TelehealthSession"] = int(res_th.rowcount or 0)

    res_notif_appt = conn.execute(
        sa.text(
            "UPDATE n SET n.HospitalID = a.HospitalID "
            "FROM dbo.Notification n "
            "INNER JOIN dbo.Appointment a ON n.AppointmentID = a.AppointmentID "
            "WHERE n.HospitalID IS NULL AND n.AppointmentID IS NOT NULL"
        )
    )
    res_notif_def = conn.execute(
        sa.text(
            "UPDATE dbo.Notification SET HospitalID = :hid "
            "WHERE HospitalID IS NULL AND AppointmentID IS NULL"
        ),
        {"hid": default_hospital_id},
    )
    affected["Notification"] = int(res_notif_appt.rowcount or 0) + int(res_notif_def.rowcount or 0)

    # Tier 3
    res_cn = conn.execute(
        sa.text(
            "UPDATE cn SET cn.HospitalID = c.HospitalID "
            "FROM dbo.ConsultationNote cn "
            "INNER JOIN dbo.Consultation c ON cn.ConsultationID = c.ConsultationID "
            "WHERE cn.HospitalID IS NULL"
        )
    )
    affected["ConsultationNote"] = int(res_cn.rowcount or 0)

    res_rx = conn.execute(
        sa.text(
            "UPDATE p SET p.HospitalID = c.HospitalID "
            "FROM dbo.Prescription p "
            "INNER JOIN dbo.Consultation c ON p.ConsultationID = c.ConsultationID "
            "WHERE p.HospitalID IS NULL"
        )
    )
    affected["Prescription"] = int(res_rx.rowcount or 0)

    res_doc_cons = conn.execute(
        sa.text(
            "UPDATE md SET md.HospitalID = c.HospitalID "
            "FROM dbo.MedicalDocument md "
            "INNER JOIN dbo.Consultation c ON md.ConsultationID = c.ConsultationID "
            "WHERE md.HospitalID IS NULL AND md.ConsultationID IS NOT NULL"
        )
    )
    res_doc_def = conn.execute(
        sa.text(
            "UPDATE dbo.MedicalDocument SET HospitalID = :hid "
            "WHERE HospitalID IS NULL AND ConsultationID IS NULL"
        ),
        {"hid": default_hospital_id},
    )
    affected["MedicalDocument"] = int(res_doc_cons.rowcount or 0) + int(res_doc_def.rowcount or 0)

    res_nd = conn.execute(
        sa.text(
            "UPDATE nd SET nd.HospitalID = n.HospitalID "
            "FROM dbo.NotificationDelivery nd "
            "INNER JOIN dbo.Notification n ON nd.NotificationID = n.NotificationID "
            "WHERE nd.HospitalID IS NULL"
        )
    )
    affected["NotificationDelivery"] = int(res_nd.rowcount or 0)

    # Tier 4
    res_rxi = conn.execute(
        sa.text(
            "UPDATE pi SET pi.HospitalID = p.HospitalID "
            "FROM dbo.PrescriptionItem pi "
            "INNER JOIN dbo.Prescription p ON pi.PrescriptionID = p.PrescriptionID "
            "WHERE pi.HospitalID IS NULL"
        )
    )
    affected["PrescriptionItem"] = int(res_rxi.rowcount or 0)

    # AuditEvent.EntityID for HospitalConfiguration is the literal string
    # "hospital.configuration" (no FK to ConfigID), so legacy NULL AuditEvent rows
    # cannot be deterministically attributed and remain NULL.
    return affected


def _emit_offline_backfill_sql(hospital_code: str) -> None:
    """Emit deterministic, fail-closed T-SQL backfill statements for offline --sql review."""
    escaped_code = hospital_code.replace("'", "''")
    offline_sql = f"""
DECLARE @DefaultHospitalID INT;
SELECT @DefaultHospitalID = HospitalID
FROM dbo.Hospital
WHERE HospitalCode = N'{escaped_code}' AND HospitalStatus = N'Active';

IF @DefaultHospitalID IS NULL
    OR (SELECT COUNT(*) FROM dbo.Hospital WHERE HospitalCode = N'{escaped_code}') <> 1
    THROW 50001, N'M2.2D-C ABORT: Expected single Active default Hospital not found.', 1;

UPDATE dbo.Department SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;
UPDATE dbo.HospitalConfiguration SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;
UPDATE dbo.HospitalHoliday SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;
UPDATE dbo.DoctorWorkingHour SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;
UPDATE dbo.DoctorLeave SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;
UPDATE dbo.AppointmentSlot SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;
UPDATE dbo.WaitingListEntry SET HospitalID = @DefaultHospitalID WHERE HospitalID IS NULL;

UPDATE dd SET dd.HospitalID = d.HospitalID
FROM dbo.DoctorDepartment dd INNER JOIN dbo.Department d ON dd.DepartmentID = d.DepartmentID
WHERE dd.HospitalID IS NULL;

UPDATE a SET a.HospitalID = s.HospitalID
FROM dbo.Appointment a INNER JOIN dbo.AppointmentSlot s ON a.SlotID = s.SlotID
WHERE a.HospitalID IS NULL;

UPDATE c SET c.HospitalID = a.HospitalID
FROM dbo.Consultation c INNER JOIN dbo.Appointment a ON c.AppointmentID = a.AppointmentID
WHERE c.HospitalID IS NULL;

UPDATE ts SET ts.HospitalID = a.HospitalID
FROM dbo.TelehealthSession ts INNER JOIN dbo.Appointment a ON ts.AppointmentID = a.AppointmentID
WHERE ts.HospitalID IS NULL;

UPDATE n SET n.HospitalID = a.HospitalID
FROM dbo.Notification n INNER JOIN dbo.Appointment a ON n.AppointmentID = a.AppointmentID
WHERE n.HospitalID IS NULL AND n.AppointmentID IS NOT NULL;

UPDATE dbo.Notification SET HospitalID = @DefaultHospitalID
WHERE HospitalID IS NULL AND AppointmentID IS NULL;

UPDATE cn SET cn.HospitalID = c.HospitalID
FROM dbo.ConsultationNote cn INNER JOIN dbo.Consultation c ON cn.ConsultationID = c.ConsultationID
WHERE cn.HospitalID IS NULL;

UPDATE p SET p.HospitalID = c.HospitalID
FROM dbo.Prescription p INNER JOIN dbo.Consultation c ON p.ConsultationID = c.ConsultationID
WHERE p.HospitalID IS NULL;

UPDATE md SET md.HospitalID = c.HospitalID
FROM dbo.MedicalDocument md INNER JOIN dbo.Consultation c ON md.ConsultationID = c.ConsultationID
WHERE md.HospitalID IS NULL AND md.ConsultationID IS NOT NULL;

UPDATE dbo.MedicalDocument SET HospitalID = @DefaultHospitalID
WHERE HospitalID IS NULL AND ConsultationID IS NULL;

UPDATE nd SET nd.HospitalID = n.HospitalID
FROM dbo.NotificationDelivery nd
INNER JOIN dbo.Notification n ON nd.NotificationID = n.NotificationID
WHERE nd.HospitalID IS NULL;

UPDATE pi SET pi.HospitalID = p.HospitalID
FROM dbo.PrescriptionItem pi INNER JOIN dbo.Prescription p ON pi.PrescriptionID = p.PrescriptionID
WHERE pi.HospitalID IS NULL;
"""  # noqa: S608
    op.execute(sa.text(offline_sql))


def _has_any_null_hospital_id_rows(conn: sa.engine.Connection) -> bool:
    """Return True if any of the 20 hospital-scoped tables contain rows needing backfill."""
    for tbl in ALL_HOSPITAL_ID_TABLES:
        count = conn.execute(
            sa.text(f"SELECT COUNT(*) FROM dbo.[{tbl}] WHERE HospitalID IS NULL")  # noqa: S608
        ).scalar_one()
        if int(count) > 0:
            return True
    return False


def upgrade() -> None:
    hospital_code = resolve_target_hospital_code()

    if context.is_offline_mode():
        _emit_offline_backfill_sql(hospital_code)
    else:
        conn = op.get_bind()
        assert_no_orphan_hospital_ids(conn)
        assert_parent_child_consistency(conn)
        if _has_any_null_hospital_id_rows(conn):
            default_hospital_id = resolve_active_hospital_id(conn, hospital_code)
            run_online_backfill(conn, default_hospital_id)
        assert_no_orphans_or_nulls(conn)
        assert_parent_child_consistency(conn)
        assert_no_composite_duplicates(conn)

    # Drop obsolete global unique constraints
    for tbl, old_uq, _new_uq, _cols in COMPOSITE_CONSTRAINT_SPECS:
        op.drop_constraint(old_uq, tbl, type_="unique")

    # Enforce NOT NULL on the 17 strictly hospital-owned tables (hybrid tables remain nullable)
    for tbl in STRICT_HOSPITAL_OWNED_TABLES:
        op.alter_column(tbl, "HospitalID", existing_type=sa.Integer(), nullable=False)

    # Add HospitalID foreign keys on all 20 tables (NO ACTION)
    for tbl in ALL_HOSPITAL_ID_TABLES:
        op.create_foreign_key(
            f"FK_{tbl}_HospitalID_Hospital",
            tbl,
            "Hospital",
            ["HospitalID"],
            ["HospitalID"],
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        )

    # Add composite unique constraints
    for tbl, _old_uq, new_uq, cols in COMPOSITE_CONSTRAINT_SPECS:
        op.create_unique_constraint(new_uq, tbl, list(cols))


def downgrade() -> None:
    # Drop composite unique constraints
    for tbl, _old_uq, new_uq, _cols in reversed(COMPOSITE_CONSTRAINT_SPECS):
        op.drop_constraint(new_uq, tbl, type_="unique")

    # Drop HospitalID foreign keys on all 20 tables
    for tbl in reversed(ALL_HOSPITAL_ID_TABLES):
        op.drop_constraint(f"FK_{tbl}_HospitalID_Hospital", tbl, type_="foreignkey")

    # Revert NOT NULL on the 17 strictly hospital-owned tables (preserve existing HospitalID values)
    for tbl in reversed(STRICT_HOSPITAL_OWNED_TABLES):
        op.alter_column(tbl, "HospitalID", existing_type=sa.Integer(), nullable=True)

    # Fail closed if multi-hospital duplicate business keys exist before restoring global UQs
    if not context.is_offline_mode():
        conn = op.get_bind()
        for tbl, _old_uq, _new_uq, cols in COMPOSITE_CONSTRAINT_SPECS:
            biz_col = cols[1]
            dup_sql = (
                f"SELECT {biz_col}, COUNT(*) FROM dbo.[{tbl}] "  # noqa: S608
                f"GROUP BY {biz_col} HAVING COUNT(*) > 1"
            )
            dups = conn.execute(sa.text(dup_sql)).all()
            if dups:
                raise RuntimeError(
                    f"M2.2D-C DOWNGRADE ABORT: Cross-hospital duplicate {biz_col} in {tbl}."
                )

    for tbl, old_uq, _new_uq, cols in reversed(COMPOSITE_CONSTRAINT_SPECS):
        op.create_unique_constraint(old_uq, tbl, [cols[1]])
