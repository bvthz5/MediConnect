"""API security, isolation, and functional tests for GET /api/v1/scheduling/me."""

from __future__ import annotations

import json
from datetime import date, datetime, time

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.hospital.models import HospitalDoctor
from app.modules.hospital.registry import (
    KEY_APPT_DEFAULT_SLOT_MINUTES,
    KEY_REGIONAL_TIMEZONE,
    KEY_SCHED_BUFFER_MINUTES,
)
from app.modules.scheduling.models import (
    AppointmentSlot,
    DoctorLeave,
    DoctorWorkingHour,
    HospitalHoliday,
)
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


def test_doctor_schedule_returns_working_hours_breaks_holidays_leaves_and_non_phi_slots(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        # Configure Hospital A schedule settings using existing HospitalConfiguration schema
        for key, value in (
            (KEY_REGIONAL_TIMEZONE, "Asia/Kolkata"),
            (KEY_APPT_DEFAULT_SLOT_MINUTES, "20"),
            (KEY_SCHED_BUFFER_MINUTES, "5"),
        ):
            db.execute(
                text(
                    "INSERT INTO HospitalConfiguration (HospitalID, ConfigKey, ConfigValue) "
                    "VALUES (:hid, :k, :v)"
                ),
                {"hid": HOSPITAL_A, "k": key, "v": value},
            )
        db.add_all(
            [
                # Doctor A (doctor_id=101) Monday split shift + inactive Wednesday + Doctor B data
                DoctorWorkingHour(
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    day_of_week=1,
                    start_time=time(9, 0),
                    end_time=time(12, 0),
                    is_active=True,
                ),
                DoctorWorkingHour(
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    day_of_week=1,
                    start_time=time(13, 0),
                    end_time=time(17, 0),
                    is_active=True,
                ),
                DoctorWorkingHour(
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    day_of_week=3,
                    start_time=time(10, 0),
                    end_time=time(14, 0),
                    is_active=False,
                ),
                DoctorWorkingHour(
                    doctor_id=102,
                    hospital_id=HOSPITAL_B,
                    day_of_week=2,
                    start_time=time(8, 0),
                    end_time=time(16, 0),
                    is_active=True,
                ),
                # Holidays: Hospital A active holiday vs Hospital B holiday
                HospitalHoliday(
                    hospital_id=HOSPITAL_A,
                    holiday_date=date(2026, 12, 25),
                    holiday_name="Winter Holiday",
                    is_active=True,
                ),
                HospitalHoliday(
                    hospital_id=HOSPITAL_B,
                    holiday_date=date(2026, 12, 24),
                    holiday_name="Hospital B Holiday",
                    is_active=True,
                ),
                # Leaves: Doctor A active leave vs inactive leave vs Doctor B leave
                DoctorLeave(
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    start_date=date(2026, 12, 29),
                    end_date=date(2026, 12, 30),
                    leave_reason="CME Conference",
                    is_active=True,
                ),
                DoctorLeave(
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    start_date=date(2026, 12, 10),
                    end_date=date(2026, 12, 11),
                    leave_reason="Inactive Leave",
                    is_active=False,
                ),
                DoctorLeave(
                    doctor_id=102,
                    hospital_id=HOSPITAL_B,
                    start_date=date(2026, 12, 22),
                    end_date=date(2026, 12, 23),
                    leave_reason="Doctor B Leave",
                    is_active=True,
                ),
            ]
        )

        slot_available = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 21, 9, 0),
            end_at=datetime(2026, 12, 21, 9, 20),
            slot_status="Available",
        )
        slot_booked_online = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 21, 9, 20),
            end_at=datetime(2026, 12, 21, 9, 40),
            slot_status="Reserved",
        )
        slot_blocked = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2026, 12, 21, 9, 40),
            end_at=datetime(2026, 12, 21, 10, 0),
            slot_status="Blocked",
        )
        slot_doc_b = AppointmentSlot(
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime(2026, 12, 21, 11, 0),
            end_at=datetime(2026, 12, 21, 11, 30),
            slot_status="Available",
        )
        db.add_all([slot_available, slot_booked_online, slot_blocked, slot_doc_b])
        db.flush()

        # Attach a Cancelled historical appointment on slot_available + active Booked on slot_booked
        db.add_all(
            [
                Appointment(
                    patient_id=1001,
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    slot_id=slot_available.slot_id,
                    appointment_mode="InPerson",
                    appointment_status="Cancelled",
                ),
                Appointment(
                    patient_id=1001,
                    doctor_id=101,
                    hospital_id=HOSPITAL_A,
                    slot_id=slot_booked_online.slot_id,
                    appointment_mode="Online",
                    appointment_status="Booked",
                ),
            ]
        )
        db.commit()
        slot_available_id = int(slot_available.slot_id)
        slot_booked_online_id = int(slot_booked_online.slot_id)
        slot_blocked_id = int(slot_blocked.slot_id)
        slot_doc_b_id = int(slot_doc_b.slot_id)

    res = world.client.get(
        "/api/v1/scheduling/me?date_from=2026-12-20&date_to=2026-12-31",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert res.status_code == 200
    body = res.json()

    assert body["doctor_id"] == 101
    assert body["hospital_id"] == HOSPITAL_A
    assert body["hospital_name"] == "MediConnect Test Hospital A"
    assert body["settings"] == {
        "timezone": "Asia/Kolkata",
        "slot_duration_minutes": 20,
        "buffer_minutes": 5,
    }

    assert len(body["working_hours"]) == 3
    assert body["breaks"] == [
        {"day_of_week": 1, "start_time": "12:00:00", "end_time": "13:00:00"}
    ]
    assert [h["holiday_name"] for h in body["holidays"]] == ["Winter Holiday"]
    assert len(body["leaves"]) == 1
    assert body["leaves"][0]["leave_reason"] == "CME Conference"
    assert body["leaves"][0]["approval_status"] == "Approved"

    by_slot_id = {s["slot_id"]: s for s in body["slots"]}
    assert {slot_available_id, slot_booked_online_id, slot_blocked_id}.issubset(
        set(by_slot_id)
    )
    assert slot_doc_b_id not in by_slot_id

    assert (
        by_slot_id[slot_available_id]["slot_status"],
        by_slot_id[slot_available_id]["appointment_mode"],
    ) == ("Available", None)
    assert (
        by_slot_id[slot_booked_online_id]["slot_status"],
        by_slot_id[slot_booked_online_id]["appointment_mode"],
    ) == ("Booked", "Online")
    assert (
        by_slot_id[slot_blocked_id]["slot_status"],
        by_slot_id[slot_blocked_id]["appointment_mode"],
    ) == ("Blocked", None)

    assert body["summary"] == {
        "available_slots": sum(1 for s in body["slots"] if s["slot_status"] == "Available"),
        "booked_slots": sum(1 for s in body["slots"] if s["slot_status"] == "Booked"),
        "reserved_slots": sum(1 for s in body["slots"] if s["slot_status"] == "Reserved"),
        "blocked_slots": sum(1 for s in body["slots"] if s["slot_status"] == "Blocked"),
        "holiday_days": 1,
        "leave_periods": 1,
    }
    assert body["request_workflow_supported"] is True
    assert "availability" in body["request_workflow_message"].lower()

    # Ensure zero patient identity or PHI appears in the response
    raw_json = json.dumps(body).lower()
    assert "patient" not in raw_json
    assert "1001" not in raw_json
    assert "pat-a" not in raw_json


def test_doctor_schedule_validates_date_range_and_enforces_hospital_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Invalid date ranges -> 422
    assert (
        world.client.get(
            "/api/v1/scheduling/me?date_from=2026-12-25&date_to=2026-12-20",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 422
    )
    assert (
        world.client.get(
            "/api/v1/scheduling/me?date_from=2026-12-01&date_to=2027-02-15",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 422
    )

    # Auth, header, cross-hospital, and non-doctor roles
    assert world.client.get("/api/v1/scheduling/me").status_code == 401
    assert (
        world.client.get("/api/v1/scheduling/me", headers=headers("doctor_a")).status_code == 422
    )
    assert (
        world.client.get(
            "/api/v1/scheduling/me", headers=headers("doctor_a", HOSPITAL_B)
        ).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/scheduling/me", headers=headers("admin_a", HOSPITAL_A)
        ).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/scheduling/me", headers=headers("patient_a", HOSPITAL_A)
        ).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/scheduling/me", headers=headers("superadmin", HOSPITAL_A)
        ).status_code
        == 403
    )

    # Multi-hospital isolation: Doctor A linked to Hospital B never leaks Doctor B's schedule
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))
    assert (
        world.client.get(
            "/api/v1/scheduling/me", headers=headers("doctor_a", HOSPITAL_B)
        ).status_code
        == 404
    )

    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.add(
            DoctorWorkingHour(
                doctor_id=102,
                hospital_id=HOSPITAL_B,
                day_of_week=4,
                start_time=time(9, 0),
                end_time=time(12, 0),
                is_active=True,
            )
        )
        db.commit()

    res_b = world.client.get(
        "/api/v1/scheduling/me", headers=headers("doctor_a", HOSPITAL_B)
    )
    assert res_b.status_code == 200
    body_b = res_b.json()
    assert body_b["doctor_id"] == 101
    assert body_b["hospital_id"] == HOSPITAL_B
    assert body_b["working_hours"] == []
    assert body_b["slots"] == []


def test_doctor_working_hours_and_individual_slot_conflict_management(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Overlapping working hours on same day -> 422
    overlap_wh = world.client.put(
        "/api/v1/scheduling/me/working-hours",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "working_hours": [
                {"day_of_week": 1, "start_time": "09:00:00", "end_time": "12:00:00"},
                {"day_of_week": 1, "start_time": "11:30:00", "end_time": "14:00:00"},
            ]
        },
    )
    assert overlap_wh.status_code == 422

    # Valid split intervals (representing a 12:00-13:00 break) -> 200
    valid_wh = world.client.put(
        "/api/v1/scheduling/me/working-hours",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "working_hours": [
                {"day_of_week": 1, "start_time": "09:00:00", "end_time": "12:00:00"},
                {"day_of_week": 1, "start_time": "13:00:00", "end_time": "17:00:00"},
            ]
        },
    )
    assert valid_wh.status_code == 200
    assert len(valid_wh.json()) == 2

    # Create individual slot -> 201
    create_slot = world.client.post(
        "/api/v1/scheduling/me/slots",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "slot_date": "2027-03-10",
            "start_time": "09:00:00",
            "end_time": "09:30:00",
        },
    )
    assert create_slot.status_code == 201
    slot_id = create_slot.json()["slot_id"]
    assert create_slot.json()["slot_status"] == "Available"

    # Overlapping slot in same hospital -> 409
    overlap_same = world.client.post(
        "/api/v1/scheduling/me/slots",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "slot_date": "2027-03-10",
            "start_time": "09:15:00",
            "end_time": "09:45:00",
        },
    )
    assert overlap_same.status_code == 409

    # Multi-hospital overlap detection -> 409
    world.tenant_repo.memberships.add((HOSPITAL_B, 1, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_B, 101))
    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_B, doctor_id=101, doctor_status="Active"))
        db.commit()

    overlap_other_hosp = world.client.post(
        "/api/v1/scheduling/me/slots",
        headers=headers("doctor_a", HOSPITAL_B),
        json={
            "slot_date": "2027-03-10",
            "start_time": "09:15:00",
            "end_time": "09:45:00",
        },
    )
    assert overlap_other_hosp.status_code == 409
    assert "another affiliated hospital" in json.dumps(overlap_other_hosp.json()).lower()

    # Toggle slot status Available -> Blocked -> Available
    block_res = world.client.patch(
        f"/api/v1/scheduling/me/slots/{slot_id}",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"slot_status": "Blocked"},
    )
    assert block_res.status_code == 200
    assert block_res.json()["slot_status"] == "Blocked"
