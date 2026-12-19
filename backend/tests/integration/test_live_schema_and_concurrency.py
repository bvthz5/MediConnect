"""Live SQL Server integration tests for Phase 3 Step 3.

Covers:
- Phase E: Live SQL Server catalog verification (27 tables, 177 cols, 37 FKs, 17 UQ, 26 CK, 14 idx)
- Phase F: Least-privilege permissions (mediconnect_app DML/no-DDL; mediconnect_migrator DDL)
- Phase G: Appointment double-booking concurrency protection (RowVersion + filtered unique index)
  and duplicate slot protection (UX_AppointmentSlot_Doctor_StartAt), with guaranteed cleanup.
"""

import os
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.core.config import get_settings
from app.database import models as _models  # noqa: F401
from app.database.base import Base
from app.database.connection import create_database_engine
from app.database.health import check_database_health
from app.database.session import get_session_factory

SKIP_REASON = "Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance."
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_INTEGRATION_TESTS") != "1", reason=SKIP_REASON),
]


M1_NEW_TABLES: frozenset[str] = frozenset(
    {
        "Hospital",
        "HospitalMembership",
        "HospitalDoctor",
        "HospitalPatient",
        "HospitalSpecialization",
    }
)

M1_HOSPITAL_ID_TABLES: frozenset[str] = frozenset(
    {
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
    }
)


def test_live_schema_matches_database_design_v2() -> None:
    """Verify live SQL Server catalog matches Database Design v2.0 + M1 additive schema."""
    settings = get_settings()
    engine = create_database_engine(settings, use_migration_credentials=True)
    try:
        with engine.connect() as conn:
            domain_tables = (
                conn.execute(
                    text(
                        "SELECT name FROM sys.tables WHERE name <> 'alembic_version' ORDER BY name"
                    )
                )
                .scalars()
                .all()
            )
            expected_tables = set(Base.metadata.tables.keys()) | M1_NEW_TABLES
            assert len(domain_tables) == 32
            assert set(domain_tables) == expected_tables
            assert M1_NEW_TABLES.issubset(set(domain_tables))

            alembic_revs = (
                conn.execute(text("SELECT version_num FROM dbo.alembic_version")).scalars().all()
            )
            assert alembic_revs == ["c4a9e2b17f30"]

            col_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM sys.columns c "
                    "JOIN sys.tables t ON c.object_id = t.object_id "
                    "WHERE t.name <> 'alembic_version'"
                )
            ).scalar_one()
            assert col_count == 226

            hosp_id_rows = (
                conn.execute(
                    text(
                        "SELECT TABLE_NAME, DATA_TYPE, IS_NULLABLE "
                        "FROM INFORMATION_SCHEMA.COLUMNS "
                        "WHERE TABLE_SCHEMA = 'dbo' AND COLUMN_NAME = 'HospitalID' "
                        "AND TABLE_NAME NOT IN "
                        "('Hospital','HospitalMembership','HospitalDoctor','HospitalPatient','HospitalSpecialization')"
                    )
                )
                .mappings()
                .all()
            )
            assert {str(r["TABLE_NAME"]) for r in hosp_id_rows} == M1_HOSPITAL_ID_TABLES
            assert all(r["DATA_TYPE"] == "int" and r["IS_NULLABLE"] == "YES" for r in hosp_id_rows)

            fk_rows = (
                conn.execute(
                    text(
                        "SELECT delete_referential_action_desc, update_referential_action_desc "
                        "FROM sys.foreign_keys"
                    )
                )
                .mappings()
                .all()
            )
            assert len(fk_rows) == 46
            assert all(
                r["delete_referential_action_desc"] == "NO_ACTION"
                and r["update_referential_action_desc"] == "NO_ACTION"
                for r in fk_rows
            )

            uq_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM sys.key_constraints "
                    "WHERE type = 'UQ' AND OBJECT_NAME(parent_object_id) <> 'alembic_version'"
                )
            ).scalar_one()
            assert uq_count == 23

            ck_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM sys.check_constraints "
                    "WHERE OBJECT_NAME(parent_object_id) <> 'alembic_version'"
                )
            ).scalar_one()
            assert ck_count == 28

            idx_rows = (
                conn.execute(
                    text(
                        "SELECT i.name, i.is_unique, i.has_filter, i.filter_definition "
                        "FROM sys.indexes i JOIN sys.tables t ON i.object_id = t.object_id "
                        "WHERE t.name <> 'alembic_version' AND i.is_primary_key = 0 "
                        "AND i.is_unique_constraint = 0 AND i.name IS NOT NULL"
                    )
                )
                .mappings()
                .all()
            )
            assert len(idx_rows) == 16
            idx_map = {str(r["name"]): r for r in idx_rows}
            assert idx_map["UX_Appointment_ActiveSlot"]["is_unique"] is True
            assert idx_map["UX_Appointment_ActiveSlot"]["has_filter"] is True
            assert (
                idx_map["UX_Appointment_ActiveSlot"]["filter_definition"]
                == "([AppointmentStatus]=N'Booked')"
            )
            assert idx_map["UX_HospitalPatient_HospitalID_MedicalRecordNumber"]["is_unique"] is True
            assert (
                idx_map["UX_HospitalPatient_HospitalID_MedicalRecordNumber"]["has_filter"] is True
            )
            assert (
                idx_map["UX_HospitalPatient_HospitalID_MedicalRecordNumber"]["filter_definition"]
                == "([MedicalRecordNumber] IS NOT NULL)"
            )

            rv_row = (
                conn.execute(
                    text(
                        "SELECT tp.name AS sql_type, c.max_length, c.is_nullable "
                        "FROM sys.columns c JOIN sys.types tp ON c.user_type_id = tp.user_type_id "
                        "WHERE c.object_id = OBJECT_ID('dbo.AppointmentSlot') "
                        "AND c.name = 'RowVersion'"
                    )
                )
                .mappings()
                .one()
            )
            assert rv_row["sql_type"] == "timestamp"
            assert rv_row["max_length"] == 8
            assert rv_row["is_nullable"] is False

            corr_row = (
                conn.execute(
                    text(
                        "SELECT tp.name AS sql_type, c.is_nullable "
                        "FROM sys.columns c JOIN sys.types tp ON c.user_type_id = tp.user_type_id "
                        "WHERE c.object_id = OBJECT_ID('dbo.AuditEvent') "
                        "AND c.name = 'CorrelationID'"
                    )
                )
                .mappings()
                .one()
            )
            assert corr_row["sql_type"] == "uniqueidentifier"
            assert corr_row["is_nullable"] is True

        inspector = sa_inspect(engine)
        for table_name in Base.metadata.tables:
            live_cols = [c["name"] for c in inspector.get_columns(table_name)]
            sa_cols = [c.name for c in Base.metadata.tables[table_name].columns]
            expected_cols = (
                [*sa_cols, "HospitalID"] if table_name in M1_HOSPITAL_ID_TABLES else sa_cols
            )
            assert live_cols == expected_cols
    finally:
        engine.dispose()


def test_app_and_migrator_least_privilege_and_session_factory() -> None:
    settings = get_settings()
    app_engine = create_database_engine(settings, use_migration_credentials=False)
    mig_engine = create_database_engine(settings, use_migration_credentials=True)
    try:
        with app_engine.connect() as conn:
            perms = (
                conn.execute(
                    text(
                        "SELECT SUSER_SNAME() AS login_name, "
                        "IS_MEMBER('db_datareader') AS r, "
                        "IS_MEMBER('db_datawriter') AS w, "
                        "IS_MEMBER('db_ddladmin') AS ddl"
                    )
                )
                .mappings()
                .one()
            )
            assert perms["login_name"] == "mediconnect_app"
            assert perms["r"] == 1
            assert perms["w"] == 1
            assert perms["ddl"] == 0

        with pytest.raises(ProgrammingError), app_engine.begin() as conn:
            conn.execute(text("CREATE TABLE dbo.__forbidden_app_ddl (id INT)"))

        with mig_engine.connect() as conn:
            mig_perms = (
                conn.execute(
                    text(
                        "SELECT SUSER_SNAME() AS login_name, "
                        "IS_MEMBER('db_datareader') AS r, "
                        "IS_MEMBER('db_datawriter') AS w, "
                        "IS_MEMBER('db_ddladmin') AS ddl"
                    )
                )
                .mappings()
                .one()
            )
            assert mig_perms["login_name"] == "mediconnect_migrator"
            assert mig_perms["r"] == 1
            assert mig_perms["w"] == 1
            assert mig_perms["ddl"] == 1

        health = check_database_health()
        assert health.status == "healthy"
        with get_session_factory()() as session:
            count = session.execute(
                text("SELECT COUNT(*) FROM sys.tables WHERE name <> 'alembic_version'")
            ).scalar_one()
            assert count == 32
    finally:
        app_engine.dispose()
        mig_engine.dispose()


def test_appointment_concurrency_and_unique_indexes() -> None:
    """Verify RowVersion optimistic lock, UX_Appointment_ActiveSlot, and slot uniqueness."""
    settings = get_settings()
    engine = create_database_engine(settings, use_migration_credentials=False)
    tag = uuid.uuid4().hex[:12]

    doc_user_id: int | None = None
    pat_user_id: int | None = None
    doctor_id: int | None = None
    patient_id: int | None = None
    slot_id: int | None = None

    try:
        with engine.begin() as conn:
            doc_user_id = conn.execute(
                text(
                    "INSERT INTO dbo.UserAccount "
                    "(IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                    "OUTPUT INSERTED.UserID "
                    "VALUES (N'EntraID', :sub, :email, N'__TEST_DOC__', N'Active')"
                ),
                {"sub": f"test-doc-{tag}", "email": f"doc-{tag}@test.local"},
            ).scalar_one()

            pat_user_id = conn.execute(
                text(
                    "INSERT INTO dbo.UserAccount "
                    "(IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                    "OUTPUT INSERTED.UserID "
                    "VALUES (N'EntraExternalID', :sub, :email, N'__TEST_PAT__', N'Active')"
                ),
                {"sub": f"test-pat-{tag}", "email": f"pat-{tag}@test.local"},
            ).scalar_one()

            doctor_id = conn.execute(
                text(
                    "INSERT INTO dbo.Doctor "
                    "(UserID, FirstName, LastName, ProfessionalRegistrationNo, "
                    "IsOnlineEnabled, DoctorStatus) "
                    "OUTPUT INSERTED.DoctorID "
                    "VALUES (:uid, N'Test', N'Doctor', :reg, 1, N'Active')"
                ),
                {"uid": doc_user_id, "reg": f"TEST-REG-{tag}"},
            ).scalar_one()

            patient_id = conn.execute(
                text(
                    "INSERT INTO dbo.Patient "
                    "(UserID, FirstName, LastName, IsActive) "
                    "OUTPUT INSERTED.PatientID "
                    "VALUES (:uid, N'Test', N'Patient', 1)"
                ),
                {"uid": pat_user_id},
            ).scalar_one()

            start_at = datetime(2027, 1, 15, 9, 0, 0, tzinfo=UTC).replace(tzinfo=None)
            end_at = start_at + timedelta(minutes=30)

            slot_row = (
                conn.execute(
                    text(
                        "INSERT INTO dbo.AppointmentSlot (DoctorID, StartAt, EndAt, SlotStatus) "
                        "OUTPUT INSERTED.SlotID, INSERTED.RowVersion "
                        "VALUES (:did, :start_at, :end_at, N'Available')"
                    ),
                    {"did": doctor_id, "start_at": start_at, "end_at": end_at},
                )
                .mappings()
                .one()
            )
            slot_id = int(slot_row["SlotID"])
            initial_rv = bytes(slot_row["RowVersion"])
            assert len(initial_rv) == 8

        # 1. Verify UX_AppointmentSlot_Doctor_StartAt blocks duplicate (DoctorID, StartAt)
        with (
            pytest.raises(IntegrityError, match="UX_AppointmentSlot_Doctor_StartAt"),
            engine.begin() as conn,
        ):
            conn.execute(
                text(
                    "INSERT INTO dbo.AppointmentSlot (DoctorID, StartAt, EndAt, SlotStatus) "
                    "VALUES (:did, :start_at, :end_at, N'Available')"
                ),
                {"did": doctor_id, "start_at": start_at, "end_at": end_at},
            )

        # 2. Concurrent booking race using two independent threads & transactions
        barrier = threading.Barrier(2)
        outcomes: list[str] = []
        outcomes_lock = threading.Lock()

        def attempt_booking() -> None:
            barrier.wait(timeout=5)
            with engine.begin() as tx:
                upd = tx.execute(
                    text(
                        "UPDATE dbo.AppointmentSlot SET SlotStatus = N'Reserved' "
                        "WHERE SlotID = :sid AND SlotStatus = N'Available' AND RowVersion = :rv"
                    ),
                    {"sid": slot_id, "rv": initial_rv},
                )
                if upd.rowcount == 0:
                    with outcomes_lock:
                        outcomes.append("conflict_rowversion")
                    return
                tx.execute(
                    text(
                        "INSERT INTO dbo.Appointment "
                        "(PatientID, DoctorID, SlotID, AppointmentMode, AppointmentStatus) "
                        "VALUES (:pid, :did, :sid, N'InPerson', N'Booked')"
                    ),
                    {"pid": patient_id, "did": doctor_id, "sid": slot_id},
                )
                with outcomes_lock:
                    outcomes.append("booked")

        t1 = threading.Thread(target=attempt_booking)
        t2 = threading.Thread(target=attempt_booking)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        assert sorted(outcomes) == ["booked", "conflict_rowversion"]

        # 3. Verify RowVersion changed on update and UX_Appointment_ActiveSlot rejects 2nd booking
        with engine.connect() as conn:
            new_rv = bytes(
                conn.execute(
                    text("SELECT RowVersion FROM dbo.AppointmentSlot WHERE SlotID = :sid"),
                    {"sid": slot_id},
                ).scalar_one()
            )
            assert new_rv != initial_rv
            active_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM dbo.Appointment "
                    "WHERE SlotID = :sid AND AppointmentStatus = N'Booked'"
                ),
                {"sid": slot_id},
            ).scalar_one()
            assert active_count == 1

        with (
            pytest.raises(IntegrityError, match="UX_Appointment_ActiveSlot"),
            engine.begin() as conn,
        ):
            conn.execute(
                text(
                    "INSERT INTO dbo.Appointment "
                    "(PatientID, DoctorID, SlotID, AppointmentMode, AppointmentStatus) "
                    "VALUES (:pid, :did, :sid, N'Online', N'Booked')"
                ),
                {"pid": patient_id, "did": doctor_id, "sid": slot_id},
            )
    finally:
        # Clean up all synthetic records in reverse FK order even if assertions fail
        with engine.begin() as conn:
            if slot_id is not None:
                conn.execute(
                    text("DELETE FROM dbo.Appointment WHERE SlotID = :sid"), {"sid": slot_id}
                )
                conn.execute(
                    text("DELETE FROM dbo.AppointmentSlot WHERE SlotID = :sid"), {"sid": slot_id}
                )
            if patient_id is not None:
                conn.execute(
                    text("DELETE FROM dbo.Patient WHERE PatientID = :pid"), {"pid": patient_id}
                )
            if doctor_id is not None:
                conn.execute(
                    text("DELETE FROM dbo.Doctor WHERE DoctorID = :did"), {"did": doctor_id}
                )
            if pat_user_id is not None:
                conn.execute(
                    text("DELETE FROM dbo.UserAccount WHERE UserID = :uid"), {"uid": pat_user_id}
                )
            if doc_user_id is not None:
                conn.execute(
                    text("DELETE FROM dbo.UserAccount WHERE UserID = :uid"), {"uid": doc_user_id}
                )

            leftover = conn.execute(
                text("SELECT COUNT(*) FROM dbo.UserAccount WHERE ExternalSubjectID LIKE :pfx"),
                {"pfx": f"test-%-{tag}"},
            ).scalar_one()
            assert leftover == 0
        engine.dispose()
