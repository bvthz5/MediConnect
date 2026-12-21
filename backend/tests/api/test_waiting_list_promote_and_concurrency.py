"""API tests for waiting-list promotion to appointment, slot conflict, and tenant isolation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.audit.models import AuditEvent
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


def test_waiting_list_promote_to_appointment_and_slot_conflict(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    h_a = headers("admin_a", HOSPITAL_A)
    h_b = headers("admin_b", HOSPITAL_B)

    # 1. Create an active doctor in Hospital A
    doc_resp = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_a,
        json={
            "first_name": "Kavya",
            "last_name": "Iyer",
            "professional_registration_no": "KMC-WL-1",
            "email": "kavya.iyer@example.com",
            "doctor_status": "Active",
            "department_ids": [10],
            "send_invitation": False,
        },
    )
    assert doc_resp.status_code == 201
    doc_id = doc_resp.json()["doctor_id"]

    # 2. Seed an available slot for that doctor in Hospital A
    t0 = (datetime.now(UTC) + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0, tzinfo=None
    )
    t1 = t0 + timedelta(minutes=30)
    with sf() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS WaitingListEntry (
                    WaitingListID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL,
                    PatientID INTEGER NOT NULL,
                    DoctorID INTEGER NOT NULL,
                    PreferredDate DATE NOT NULL,
                    EntryStatus TEXT NOT NULL DEFAULT 'Waiting',
                    CreatedAt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.commit()
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=doc_id,
            start_at=t0,
            end_at=t1,
            slot_status="Available",
        )
        db.add(slot)
        db.commit()
        slot_id = slot.slot_id

    # 3. Fetch an enrolled patient in Hospital A and add to waiting list
    pats_resp = world.client.get("/api/v1/hospital/patients", headers=h_a)
    assert pats_resp.status_code == 200
    patient_id = pats_resp.json()["items"][0]["patient_id"]

    wl_resp = world.client.post(
        "/api/v1/hospital/waiting-list",
        headers=h_a,
        json={
            "patient_id": patient_id,
            "doctor_id": doc_id,
            "preferred_date": t0.date().isoformat(),
        },
    )
    assert wl_resp.status_code == 201
    wl_id = wl_resp.json()["waiting_list_id"]

    # 4. Cross-hospital promotion attempt rejected -> 404
    cross = world.client.post(
        f"/api/v1/hospital/waiting-list/{wl_id}/promote",
        headers=h_b,
        json={"slot_id": slot_id, "appointment_mode": "InPerson"},
    )
    assert cross.status_code == 404

    # 5. Promote waiting list entry -> creates Booked appointment & marks entry Fulfilled
    promoted = world.client.post(
        f"/api/v1/hospital/waiting-list/{wl_id}/promote",
        headers=h_a,
        json={"slot_id": slot_id, "appointment_mode": "Online"},
    )
    assert promoted.status_code == 201
    appt = promoted.json()
    assert appt["appointment_status"] == "Booked"
    assert appt["appointment_mode"] == "Online"
    assert appt["slot_id"] == slot_id

    # 6. Double-promotion of already-fulfilled entry rejected -> 422
    re_promote = world.client.post(
        f"/api/v1/hospital/waiting-list/{wl_id}/promote",
        headers=h_a,
        json={"slot_id": slot_id, "appointment_mode": "InPerson"},
    )
    assert re_promote.status_code == 422

    # 6b. Concurrent / second waiting-list entry promoting into already-Reserved slot -> 409
    wl2_resp = world.client.post(
        "/api/v1/hospital/waiting-list",
        headers=h_a,
        json={
            "patient_id": patient_id,
            "doctor_id": doc_id,
            "preferred_date": (t0.date() + timedelta(days=1)).isoformat(),
        },
    )
    assert wl2_resp.status_code == 201
    wl2_id = wl2_resp.json()["waiting_list_id"]
    conflict_promote = world.client.post(
        f"/api/v1/hospital/waiting-list/{wl2_id}/promote",
        headers=h_a,
        json={"slot_id": slot_id, "appointment_mode": "InPerson"},
    )
    assert conflict_promote.status_code == 409

    # 7. Audit log recorded
    with sf() as db:
        events = [
            e.event_type
            for e in db.query(AuditEvent)
            .filter(AuditEvent.hospital_id == HOSPITAL_A)
            .all()
        ]
        assert "HospitalWaitingListPromoted" in events
