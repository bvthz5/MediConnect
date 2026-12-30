"""API tests for Doctor Telehealth sessions, lifecycle, isolation, and ACS boundary."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_telehealth_tables(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        for ddl in (
            """
            CREATE TABLE IF NOT EXISTS Consultation (
                ConsultationID INTEGER PRIMARY KEY AUTOINCREMENT,
                AppointmentID INTEGER NOT NULL UNIQUE,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                StartedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CompletedAt DATETIME NULL,
                ConsultationStatus VARCHAR(20) NOT NULL,
                CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS TelehealthSession (
                TelehealthSessionID INTEGER PRIMARY KEY AUTOINCREMENT,
                AppointmentID INTEGER NOT NULL UNIQUE,
                ProviderSessionRef VARCHAR(250) NULL,
                SessionStatus VARCHAR(20) NOT NULL DEFAULT 'Scheduled',
                ScheduledStartAt DATETIME NOT NULL,
                StartedAt DATETIME NULL,
                EndedAt DATETIME NULL,
                CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                HospitalID INTEGER NOT NULL
            )
            """,
        ):
            db.execute(text(ddl))
        db.commit()


def test_doctor_telehealth_session_lifecycle_isolation_and_acs_boundary(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_online = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 3, 10, 9, 0),
            end_at=datetime(2027, 3, 10, 9, 30),
            slot_status="Booked",
        )
        slot_inperson = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 3, 10, 10, 0),
            end_at=datetime(2027, 3, 10, 10, 30),
            slot_status="Booked",
        )
        db.add_all([slot_online, slot_inperson])
        db.flush()

        appt_online = Appointment(
            hospital_id=HOSPITAL_A,
            patient_id=201,
            doctor_id=101,
            slot_id=slot_online.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
        )
        appt_inperson = Appointment(
            hospital_id=HOSPITAL_A,
            patient_id=201,
            doctor_id=101,
            slot_id=slot_inperson.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        db.add_all([appt_online, appt_inperson])
        db.commit()
        online_appt_id = appt_online.appointment_id
        inperson_appt_id = appt_inperson.appointment_id

    doc_a = headers("doctor_a", HOSPITAL_A)
    doc_b = headers("doctor_b", HOSPITAL_B)

    # 1. List only Online appointments
    list_res = world.client.get("/api/v1/telehealth/me/sessions", headers=doc_a)
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["hospital_id"] == HOSPITAL_A
    assert any(item["appointment_id"] == online_appt_id for item in body["items"])
    assert not any(item["appointment_id"] == inperson_appt_id for item in body["items"])

    # 2. Reject InPerson appointment for telehealth session creation
    reject_inperson = world.client.post(
        "/api/v1/telehealth/me/sessions",
        headers=doc_a,
        json={"appointment_id": inperson_appt_id},
    )
    assert reject_inperson.status_code == 422

    # 3. Create session for Online appointment (idempotent)
    create_res = world.client.post(
        "/api/v1/telehealth/me/sessions",
        headers=doc_a,
        json={"appointment_id": online_appt_id},
    )
    assert create_res.status_code == 201
    session_data = create_res.json()
    sid = session_data["telehealth_session_id"]
    assert session_data["session_status"] == "Scheduled"
    assert session_data["recording_enabled"] is False
    assert session_data["provider_session_ref"].startswith(f"mc-h{HOSPITAL_A}-a{online_appt_id}-")

    # 4. Cross-hospital doctor cannot access or mutate session
    cross_status = world.client.patch(
        f"/api/v1/telehealth/me/sessions/{sid}/status",
        headers=doc_b,
        json={"session_status": "Started"},
    )
    assert cross_status.status_code == 404

    # 5. Join-token returns honest 503 when ACS is not configured
    token_res = world.client.post(
        f"/api/v1/telehealth/me/sessions/{sid}/join-token",
        headers=doc_a,
    )
    assert token_res.status_code == 503

    # 6. Transition Scheduled -> Started -> Completed
    start_res = world.client.patch(
        f"/api/v1/telehealth/me/sessions/{sid}/status",
        headers=doc_a,
        json={"session_status": "Started"},
    )
    assert start_res.status_code == 200
    assert start_res.json()["session_status"] == "Started"
    assert start_res.json()["started_at"] is not None

    complete_res = world.client.patch(
        f"/api/v1/telehealth/me/sessions/{sid}/status",
        headers=doc_a,
        json={"session_status": "Completed"},
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["session_status"] == "Completed"
    assert complete_res.json()["ended_at"] is not None

    # 7. Cannot re-start a Completed session
    invalid_res = world.client.patch(
        f"/api/v1/telehealth/me/sessions/{sid}/status",
        headers=doc_a,
        json={"session_status": "Started"},
    )
    assert invalid_res.status_code == 422

    # 8. Audit events logged
    with sf() as db:
        events = db.execute(
            select(AuditEvent).where(AuditEvent.entity_name == "TelehealthSession")
        ).scalars().all()
        event_types = {e.event_type for e in events}
        assert "TelehealthSessionCreated" in event_types
        assert "TelehealthSessionStarted" in event_types
        assert "TelehealthSessionCompleted" in event_types
