"""Concurrency, SQL Server locking compilation, and rollback tests for availability requests."""

from __future__ import annotations

import threading
from datetime import date, time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError
from app.modules.audit.models import AuditEvent
from app.modules.hospital.context import HospitalContext
from app.modules.scheduling.availability_helpers import (
    acquire_doctor_availability_write_lock,
    build_doctor_availability_lock_resource,
    find_overlapping_active_request,
)
from app.modules.scheduling.models import DoctorAvailabilityRequest
from app.modules.scheduling.repository import SqlSchedulingRepository
from app.modules.scheduling.schemas import DoctorAvailabilityRequestCreate
from app.modules.scheduling.service import DoctorSchedulingService
from app.shared.constants.roles import RoleName


def _bootstrap_file_sqlite_db(db_file: Path) -> tuple[Any, Any]:
    """Create a multi-connection file-backed SQLite DB with tables required for scheduling."""
    db_url = f"sqlite:///{db_file}"
    engine_1 = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )
    engine_2 = create_engine(
        db_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    with engine_1.begin() as conn:
        for ddl in (
            """
            CREATE TABLE Hospital (
                HospitalID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalCode TEXT NOT NULL UNIQUE,
                HospitalName TEXT NOT NULL,
                RegistrationNumber TEXT NOT NULL UNIQUE,
                HospitalStatus TEXT NOT NULL DEFAULT 'Active',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE HospitalConfiguration (
                ConfigID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                ConfigKey TEXT NOT NULL,
                ConfigValue TEXT NULL,
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (HospitalID, ConfigKey)
            )
            """,
            """
            CREATE TABLE UserAccount (
                UserID INTEGER PRIMARY KEY AUTOINCREMENT,
                IdentityProvider TEXT NOT NULL,
                ExternalSubjectID TEXT NOT NULL,
                Email TEXT NULL,
                DisplayName TEXT NOT NULL,
                AccountStatus TEXT NOT NULL DEFAULT 'Active',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE Doctor (
                DoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL UNIQUE,
                FirstName TEXT NOT NULL,
                LastName TEXT NOT NULL,
                ProfessionalRegistrationNo TEXT NOT NULL UNIQUE,
                ProfileSummary TEXT NULL,
                Qualifications TEXT NULL,
                ExperienceYears INTEGER NULL,
                LanguagesSpoken TEXT NULL,
                ProfilePhotoBlobKey TEXT NULL,
                ProfilePhotoContentType TEXT NULL,
                IsOnlineEnabled INTEGER NOT NULL DEFAULT 1,
                DoctorStatus TEXT NOT NULL DEFAULT 'Active',
                ActivatedAt TEXT NULL,
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE HospitalDoctor (
                HospitalDoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                DoctorStatus TEXT NOT NULL DEFAULT 'Active',
                IsOnlineEnabled INTEGER NOT NULL DEFAULT 1,
                JoinedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (HospitalID, DoctorID)
            )
            """,
            """
            CREATE TABLE Patient (
                PatientID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL UNIQUE,
                FirstName TEXT NOT NULL,
                LastName TEXT NOT NULL,
                DateOfBirth TEXT NULL,
                Phone TEXT NULL,
                NationalID TEXT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE HospitalPatient (
                HospitalPatientID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                MedicalRecordNumber TEXT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                EnrolledAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE AppointmentSlot (
                SlotID INTEGER PRIMARY KEY AUTOINCREMENT,
                DoctorID INTEGER NOT NULL,
                StartAt TEXT NOT NULL,
                EndAt TEXT NOT NULL,
                SlotStatus TEXT NOT NULL DEFAULT 'Available',
                RowVersion BLOB NOT NULL DEFAULT (zeroblob(8)),
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE Appointment (
                AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                SlotID INTEGER NOT NULL,
                AppointmentMode TEXT NOT NULL DEFAULT 'InPerson',
                AppointmentStatus TEXT NOT NULL DEFAULT 'Booked',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE AuditEvent (
                AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
                ActorUserID INTEGER NULL,
                EventType TEXT NOT NULL,
                EntityName TEXT NOT NULL,
                EntityID TEXT NULL,
                EventSummary TEXT NOT NULL,
                CorrelationID TEXT NULL,
                OccurredAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NULL
            )
            """,
            """
            CREATE TABLE DoctorAvailabilityRequest (
                RequestID INTEGER PRIMARY KEY AUTOINCREMENT,
                DoctorID INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL,
                RequestType TEXT NOT NULL,
                RequestDate TEXT NOT NULL,
                StartAt TEXT NOT NULL,
                EndAt TEXT NOT NULL,
                IsFullDay INTEGER NOT NULL DEFAULT 0,
                Reason TEXT NOT NULL,
                RequestStatus TEXT NOT NULL DEFAULT 'Pending',
                SubmittedByUserID INTEGER NOT NULL,
                SubmittedAt TEXT NOT NULL DEFAULT (datetime('now')),
                ReviewedByUserID INTEGER NULL,
                ReviewedAt TEXT NULL,
                AdminComment TEXT NULL,
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
        ):
            conn.execute(text(ddl))

        conn.execute(
            text(
                "INSERT INTO Hospital (HospitalID, HospitalCode, HospitalName, RegistrationNumber) "
                "VALUES "
                "(1, 'HOSP_A', 'Hospital Alpha', 'REG-1'), "
                "(2, 'HOSP_B', 'Hospital Beta', 'REG-2')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, IdentityProvider, ExternalSubjectID, Email, DisplayName) VALUES "
                "(1, 'EntraID', 'doc-101', 'doc101@h1.local', 'Dr. One'), "
                "(2, 'EntraID', 'doc-102', 'doc102@h1.local', 'Dr. Two'), "
                "(3, 'EntraID', 'doc-201', 'doc201@h2.local', 'Dr. Three')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO Doctor "
                "(DoctorID, UserID, FirstName, LastName, ProfessionalRegistrationNo) VALUES "
                "(101, 1, 'One', 'Alpha', 'REG-D101'), "
                "(102, 2, 'Two', 'Alpha', 'REG-D102'), "
                "(201, 3, 'Three', 'Beta', 'REG-D201')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO HospitalDoctor (HospitalID, DoctorID, DoctorStatus) VALUES "
                "(1, 101, 'Active'), (1, 102, 'Active'), (2, 201, 'Active')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO AppointmentSlot "
                "(DoctorID, HospitalID, StartAt, EndAt, SlotStatus) VALUES "
                "(101, 1, '2027-01-12 10:00:00', '2027-01-12 10:30:00', 'Available')"
            )
        )

    return engine_1, engine_2


def _make_doctor_ctx(hospital_id: int, user_id: int, doctor_id: int) -> HospitalContext:
    return HospitalContext(
        hospital_id=hospital_id,
        hospital_code=f"HOSP_{hospital_id}",
        hospital_name=f"Hospital {hospital_id}",
        user_id=user_id,
        effective_role=RoleName.DOCTOR,
        doctor_id=doctor_id,
    )


def test_mssql_locking_sql_compilation_and_applock_resource_isolation() -> None:
    """Verify MSSQL actually compiles WITH (UPDLOCK, HOLDLOCK/ROWLOCK) hints and distinct keys."""
    assert build_doctor_availability_lock_resource(1, 101) == "mc_avail:h1:d101"
    assert build_doctor_availability_lock_resource(1, 102) == "mc_avail:h1:d102"
    assert build_doctor_availability_lock_resource(2, 101) == "mc_avail:h2:d101"

    captured_sql: list[str] = []

    fake_session = MagicMock(spec=Session)
    fake_bind = MagicMock()
    fake_bind.dialect.name = "mssql"
    fake_session.get_bind.return_value = fake_bind
    fake_session.in_transaction.return_value = True

    def _capture_execute(stmt: Any, *_args: Any, **_kwargs: Any) -> Any:
        compiled = str(stmt.compile(dialect=mssql.dialect()))
        captured_sql.append(compiled)
        res = MagicMock()
        res.scalars.return_value.first.return_value = None
        return res

    fake_session.execute.side_effect = _capture_execute

    find_overlapping_active_request(
        fake_session,
        hospital_id=1,
        doctor_id=101,
        start_at=date(2027, 1, 12) and __import__("datetime").datetime(2027, 1, 12, 10, 0),
        end_at=__import__("datetime").datetime(2027, 1, 12, 12, 0),
        lock_for_update=True,
    )
    repo = SqlSchedulingRepository(fake_session)
    repo._verify_doctor_membership(
        user_id=1,
        hospital_id=1,
        expected_doctor_id=101,
        lock_for_update=True,
    )
    assert len(captured_sql) == 2
    assert "WITH (UPDLOCK, HOLDLOCK)" in captured_sql[0]
    assert "JOIN [HospitalDoctor] WITH (UPDLOCK, ROWLOCK)" in captured_sql[1]

    # Verify sp_getapplock negative rc triggers rollback and 409 ConflictError
    lock_session = MagicMock(spec=Session)
    lock_session.get_bind.return_value = fake_bind
    lock_session.in_transaction.return_value = True
    lock_session.execute.return_value.scalar_one.return_value = -1

    with pytest.raises(ConflictError):
        acquire_doctor_availability_write_lock(lock_session, hospital_id=1, doctor_id=101)
    lock_session.rollback.assert_called_once()


def test_concurrent_same_doctor_overlapping_requests_serialize_and_reject_duplicate_with_rollback(
    tmp_path: Path,
) -> None:
    """Two concurrent overlapping requests for same doctor: 1 commits, 1 rolls back (409)."""
    eng1, eng2 = _bootstrap_file_sqlite_db(tmp_path / "same_doc_overlap.db")
    ctx = _make_doctor_ctx(hospital_id=1, user_id=1, doctor_id=101)
    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, str]] = []
    lock = threading.Lock()

    def _submit(engine: Any, label: str, req_type: str) -> None:
        with Session(engine, future=True) as session:
            svc = DoctorSchedulingService(SqlSchedulingRepository(session))
            payload = DoctorAvailabilityRequestCreate(
                request_type=req_type,  # type: ignore[arg-type]
                request_date=date(2027, 1, 12),
                is_full_day=False,
                start_time=time(10, 0),
                end_time=time(12, 0),
                reason=f"Concurrent overlapping submission {label}",
            )
            barrier.wait(timeout=5)
            try:
                res = svc.create_my_availability_request(
                    context=ctx, payload=payload, correlation_id=None
                )
                with lock:
                    outcomes.append(("ok", f"{label}:{res.request.request_id}"))
            except ConflictError:
                with lock:
                    outcomes.append(("conflict", label))

    t1 = threading.Thread(target=_submit, args=(eng1, "w1", "PlannedUnavailability"))
    t2 = threading.Thread(target=_submit, args=(eng2, "w2", "PlannedUnavailability"))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    statuses = sorted(kind for kind, _ in outcomes)
    assert statuses == ["conflict", "ok"], f"Unexpected outcomes: {outcomes}"

    with Session(eng1, future=True) as check:
        req_count = check.execute(select(func.count(DoctorAvailabilityRequest.request_id))).scalar()
        audit_count = check.execute(select(func.count(AuditEvent.audit_event_id))).scalar()
        assert req_count == 1
        assert audit_count == 1

    eng1.dispose()
    eng2.dispose()


def test_concurrent_non_overlapping_and_cross_doctor_cross_hospital_requests_all_commit(
    tmp_path: Path,
) -> None:
    """Concurrent non-overlapping, different-doctor, and different-hospital submits succeed."""
    eng1, eng2 = _bootstrap_file_sqlite_db(tmp_path / "non_overlap_multi.db")
    barrier = threading.Barrier(2)

    # 1. Same doctor, non-overlapping windows -> both succeed
    outcomes_same: list[str] = []

    def _run_same(engine: Any, start_h: int, end_h: int) -> None:
        with Session(engine, future=True) as session:
            svc = DoctorSchedulingService(SqlSchedulingRepository(session))
            barrier.wait(timeout=5)
            svc.create_my_availability_request(
                context=_make_doctor_ctx(hospital_id=1, user_id=1, doctor_id=101),
                payload=DoctorAvailabilityRequestCreate(
                    request_type="PlannedUnavailability",
                    request_date=date(2027, 1, 12),
                    is_full_day=False,
                    start_time=time(start_h, 0),
                    end_time=time(end_h, 0),
                    reason=f"Non-overlapping window {start_h}-{end_h}",
                ),
                correlation_id=None,
            )
            outcomes_same.append("ok")

    t1 = threading.Thread(target=_run_same, args=(eng1, 9, 10))
    t2 = threading.Thread(target=_run_same, args=(eng2, 11, 12))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert outcomes_same == ["ok", "ok"]

    # 2. Different doctors (102 in H1 vs 201 in H2) on identical overlapping hours both succeed
    barrier2 = threading.Barrier(2)
    outcomes_diff: list[str] = []

    def _run_diff(engine: Any, hid: int, uid: int, did: int) -> None:
        with Session(engine, future=True) as session:
            svc = DoctorSchedulingService(SqlSchedulingRepository(session))
            barrier2.wait(timeout=5)
            svc.create_my_availability_request(
                context=_make_doctor_ctx(hospital_id=hid, user_id=uid, doctor_id=did),
                payload=DoctorAvailabilityRequestCreate(
                    request_type="EmergencyUnavailability",
                    request_date=date(2027, 1, 12),
                    is_full_day=False,
                    start_time=time(10, 0),
                    end_time=time(12, 0),
                    reason=f"Concurrent different doctor/hospital h{hid}-d{did}",
                ),
                correlation_id=None,
            )
            outcomes_diff.append("ok")

    t3 = threading.Thread(target=_run_diff, args=(eng1, 1, 2, 102))
    t4 = threading.Thread(target=_run_diff, args=(eng2, 2, 3, 201))
    t3.start()
    t4.start()
    t3.join(timeout=10)
    t4.join(timeout=10)
    assert outcomes_diff == ["ok", "ok"]

    with Session(eng1, future=True) as check:
        total = check.execute(select(func.count(DoctorAvailabilityRequest.request_id))).scalar()
        assert total == 4

    eng1.dispose()
    eng2.dispose()


def test_rollback_clears_session_state_after_overlap_conflict(tmp_path: Path) -> None:
    """Verify explicit rollback clears session state and next non-overlapping write commits."""
    eng1, _eng2 = _bootstrap_file_sqlite_db(tmp_path / "rollback_check.db")
    ctx = _make_doctor_ctx(hospital_id=1, user_id=1, doctor_id=101)

    with Session(eng1, future=True) as session:
        svc = DoctorSchedulingService(SqlSchedulingRepository(session))
        svc.create_my_availability_request(
            context=ctx,
            payload=DoctorAvailabilityRequestCreate(
                request_type="PlannedUnavailability",
                request_date=date(2027, 1, 12),
                is_full_day=False,
                start_time=time(10, 0),
                end_time=time(12, 0),
                reason="Initial approved-to-be planned request",
            ),
            correlation_id=None,
        )

        # Overlapping submit triggers ConflictError + rollback; session remains healthy afterwards
        with pytest.raises(ConflictError):
            svc.create_my_availability_request(
                context=ctx,
                payload=DoctorAvailabilityRequestCreate(
                    request_type="EmergencyUnavailability",
                    request_date=date(2027, 1, 12),
                    is_full_day=False,
                    start_time=time(10, 15),
                    end_time=time(11, 0),
                    reason="Should rollback and leave slot Available",
                ),
                correlation_id=None,
            )

        assert not session.new
        assert not session.dirty
        # Verify the slot was NOT blocked by the failed emergency conflict
        slot_status = session.execute(
            text("SELECT SlotStatus FROM AppointmentSlot WHERE DoctorID = 101")
        ).scalar_one()
        assert slot_status == "Available"

        # Subsequent non-overlapping request on the same session succeeds cleanly
        ok_res = svc.create_my_availability_request(
            context=ctx,
            payload=DoctorAvailabilityRequestCreate(
                request_type="PlannedUnavailability",
                request_date=date(2027, 1, 12),
                is_full_day=False,
                start_time=time(13, 0),
                end_time=time(14, 0),
                reason="Valid afternoon window after conflict rollback",
            ),
            correlation_id=None,
        )
        assert ok_res.request.request_id == 2

    eng1.dispose()
