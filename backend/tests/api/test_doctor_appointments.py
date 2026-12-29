"""API security, isolation, and lifecycle tests for /api/v1/appointments/me*."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.hospital.models import HospitalDoctor
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_patient_record_access_log_table(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS PatientRecordAccessLog (
                    AccessLogID INTEGER PRIMARY KEY AUTOINCREMENT,
                    PatientID INTEGER NOT NULL,
                    ActorUserID INTEGER NOT NULL,
                    ActorRole VARCHAR(40) NOT NULL,
                    ResourceType VARCHAR(50) NOT NULL,
                    ResourceID VARCHAR(80) NOT NULL,
                    AccessAction VARCHAR(30) NOT NULL,
                    SourceIPAddress VARCHAR(45) NOT NULL,
                    AccessedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    HospitalID INTEGER NULL
                )
                """
            )
        )
        db.commit()


def test_doctor_can_list_filter_and_inspect_own_appointments_without_sensitive_pii(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_online = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 28, 10, 0),
            end_at=datetime(2026, 12, 28, 10, 30),
            slot_status="Reserved",
        )
        slot_completed = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 27, 11, 0),
            end_at=datetime(2026, 12, 27, 11, 30),
            slot_status="Reserved",
        )
        slot_other_doc = AppointmentSlot(
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime(2026, 12, 28, 14, 0),
            end_at=datetime(2026, 12, 28, 14, 30),
            slot_status="Reserved",
        )
        db.add_all([slot_online, slot_completed, slot_other_doc])
        db.flush()

        appt_online = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_online.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
        )
        appt_completed = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_completed.slot_id,
            appointment_mode="InPerson",
            appointment_status="Completed",
        )
        appt_other_doc = Appointment(
            patient_id=202,
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            slot_id=slot_other_doc.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        db.add_all([appt_online, appt_completed, appt_other_doc])
        db.commit()

        appt_online_id = int(appt_online.appointment_id)
        appt_completed_id = int(appt_completed.appointment_id)
        appt_other_doc_id = int(appt_other_doc.appointment_id)

    # List filtered by Online + Booked
    list_res = world.client.get(
        "/api/v1/appointments/me?appointment_status=Booked&appointment_mode=Online",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert list_res.status_code == 200
    list_body = list_res.json()
    ids = [item["appointment_id"] for item in list_body["items"]]
    assert appt_online_id in ids
    assert appt_completed_id not in ids
    assert appt_other_doc_id not in ids
    assert list_body["status_counts"]["completed"] >= 1
    assert list_body["status_counts"]["booked"] >= 1

    # Search by MRN matches Doctor A's appointments
    search_res = world.client.get(
        "/api/v1/appointments/me?search=MRN-A",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert search_res.status_code == 200
    assert len(search_res.json()["items"]) >= 2

    # Detail view succeeds and logs PatientRecordAccessLog
    detail_res = world.client.get(
        f"/api/v1/appointments/me/{appt_online_id}",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert detail_res.status_code == 200
    detail_body = detail_res.json()
    assert detail_body["appointment_id"] == appt_online_id
    assert detail_body["doctor_id"] == 101
    assert detail_body["hospital_id"] == HOSPITAL_A
    assert detail_body["patient_name"] == "Maya Alpha"
    assert detail_body["medical_record_number"] == "MRN-A-100"
    assert detail_body["appointment_mode"] == "Online"
    assert detail_body["appointment_status"] == "Booked"

    # Never expose phone, national_id, or email
    raw_list = json.dumps(list_body).lower()
    raw_detail = json.dumps(detail_body).lower()
    for sensitive in ("+1-555-secret-a", "ssn-999-88-7777", "pat-a@hosp-a.org"):
        assert sensitive not in raw_list
        assert sensitive not in raw_detail
    for forbidden_key in ("phone", "national_id", "patient_email"):
        assert forbidden_key not in detail_body

    with sf() as db:
        access_logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.resource_type == "Appointment",
                    PatientRecordAccessLog.resource_id == str(appt_online_id),
                    PatientRecordAccessLog.access_action == "View",
                )
            )
            .scalars()
            .all()
        )
        assert len(access_logs) == 1
        assert access_logs[0].actor_user_id == 1
        assert access_logs[0].hospital_id == HOSPITAL_A


def test_doctor_can_complete_or_cancel_own_appointment_and_release_slot(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_cancel = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 30, 9, 0),
            end_at=datetime(2026, 12, 30, 9, 30),
            slot_status="Reserved",
        )
        slot_complete = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 30, 9, 30),
            end_at=datetime(2026, 12, 30, 10, 0),
            slot_status="Reserved",
        )
        db.add_all([slot_cancel, slot_complete])
        db.flush()

        appt_cancel = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_cancel.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        appt_complete = Appointment(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            slot_id=slot_complete.slot_id,
            appointment_mode="Online",
            appointment_status="Booked",
        )
        db.add_all([appt_cancel, appt_complete])
        db.commit()

        slot_cancel_id = int(slot_cancel.slot_id)
        slot_complete_id = int(slot_complete.slot_id)
        appt_cancel_id = int(appt_cancel.appointment_id)
        appt_complete_id = int(appt_complete.appointment_id)

    # Cancel appointment -> releases Reserved slot back to Available
    cancel_res = world.client.patch(
        f"/api/v1/appointments/me/{appt_cancel_id}/status",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_status": "Cancelled", "reason": "Doctor emergency surgery"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["appointment_status"] == "Cancelled"

    # Second transition from Cancelled -> 422
    retransition = world.client.patch(
        f"/api/v1/appointments/me/{appt_cancel_id}/status",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_status": "Completed"},
    )
    assert retransition.status_code == 422

    # Extra unknown field -> 422
    extra_field = world.client.patch(
        f"/api/v1/appointments/me/{appt_complete_id}/status",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_status": "Completed", "doctor_id": 102},
    )
    assert extra_field.status_code == 422

    # Mark Completed -> preserves slot status
    complete_res = world.client.patch(
        f"/api/v1/appointments/me/{appt_complete_id}/status",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_status": "Completed"},
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["appointment_status"] == "Completed"

    with sf() as db:
        s_cancel = db.get(AppointmentSlot, slot_cancel_id)
        s_complete = db.get(AppointmentSlot, slot_complete_id)
        assert s_cancel is not None and s_cancel.slot_status == "Available"
        assert s_complete is not None and s_complete.slot_status == "Reserved"

        audits = (
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.event_type == "DoctorAppointmentStatusUpdated",
                    AuditEvent.entity_id.in_([str(appt_cancel_id), str(appt_complete_id)]),
                )
            )
            .scalars()
            .all()
        )
        assert len(audits) == 2


def test_doctor_appointments_enforce_cross_doctor_and_cross_hospital_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        slot_b = AppointmentSlot(
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime(2026, 12, 31, 10, 0),
            end_at=datetime(2026, 12, 31, 10, 30),
            slot_status="Reserved",
        )
        db.add(slot_b)
        db.flush()
        appt_b = Appointment(
            patient_id=202,
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            slot_id=slot_b.slot_id,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        db.add(appt_b)
        db.commit()
        appt_b_id = int(appt_b.appointment_id)

    # Unauthenticated, missing hospital header, cross-hospital, and non-doctor roles
    assert world.client.get("/api/v1/appointments/me").status_code == 401
    assert (
        world.client.get("/api/v1/appointments/me", headers=headers("doctor_a")).status_code
        == 422
    )
    assert (
        world.client.get(
            "/api/v1/appointments/me", headers=headers("doctor_a", HOSPITAL_B)
        ).status_code
        == 403
    )
    for role in ("admin_a", "patient_a", "superadmin"):
        assert (
            world.client.get(
                "/api/v1/appointments/me", headers=headers(role, HOSPITAL_A)
            ).status_code
            == 403
        )

    # Invalid date range -> 422
    assert (
        world.client.get(
            "/api/v1/appointments/me?date_from=2026-12-30&date_to=2026-12-20",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 422
    )

    # Doctor A added to Hospital B cannot read or mutate Doctor B's appointment -> 404
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))
    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.commit()

    assert (
        world.client.get(
            f"/api/v1/appointments/me/{appt_b_id}",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 404
    )
    assert (
        world.client.patch(
            f"/api/v1/appointments/me/{appt_b_id}/status",
            headers=headers("doctor_a", HOSPITAL_B),
            json={"appointment_status": "Cancelled"},
        ).status_code
        == 404
    )
