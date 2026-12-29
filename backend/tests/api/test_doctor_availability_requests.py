"""API security, concurrency, impact, and workflow tests for Doctor Availability Management."""

from __future__ import annotations

import json
from datetime import date, datetime, time

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment, WaitingListEntry
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import HospitalDoctor, HospitalMembership, HospitalPatient
from app.modules.hospital.registry import KEY_REGIONAL_TIMEZONE
from app.modules.identity.models import UserAccount
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot, DoctorWorkingHour
from app.shared.constants.roles import RoleName
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def ensure_availability_request_sqlite_table(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    """Create DoctorAvailabilityRequest in the isolated SQLite fixture DB (mirrors M3.8 DDL)."""
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS DoctorAvailabilityRequest (
                    RequestID INTEGER PRIMARY KEY AUTOINCREMENT,
                    DoctorID INTEGER NOT NULL,
                    HospitalID INTEGER NOT NULL,
                    RequestType TEXT NOT NULL CHECK (
                        RequestType IN (
                            'PlannedUnavailability',
                            'EmergencyUnavailability',
                            'TemporaryScheduleChange'
                        )
                    ),
                    RequestDate TEXT NOT NULL,
                    StartAt TEXT NOT NULL,
                    EndAt TEXT NOT NULL,
                    IsFullDay INTEGER NOT NULL DEFAULT 0,
                    Reason TEXT NOT NULL,
                    RequestStatus TEXT NOT NULL DEFAULT 'Pending' CHECK (
                        RequestStatus IN (
                            'Pending',
                            'Approved',
                            'Rejected',
                            'EmergencyReported',
                            'Resolved',
                            'Withdrawn'
                        )
                    ),
                    SubmittedByUserID INTEGER NOT NULL,
                    SubmittedAt TEXT NOT NULL DEFAULT (datetime('now')),
                    ReviewedByUserID INTEGER NULL,
                    ReviewedAt TEXT NULL,
                    AdminComment TEXT NULL,
                    UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                    CHECK (EndAt > StartAt)
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS WaitingListEntry (
                    WaitingListID INTEGER PRIMARY KEY AUTOINCREMENT,
                    PatientID INTEGER NOT NULL,
                    DoctorID INTEGER NOT NULL,
                    PreferredDate TEXT NOT NULL,
                    EntryStatus TEXT NOT NULL DEFAULT 'Waiting',
                    CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                    HospitalID INTEGER NOT NULL
                )
                """
            )
        )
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


def _seed_peer_doctor_and_slots(
    sf: sessionmaker[Session],
) -> dict[str, int]:
    """Seed slots on 2027-01-06 for Doctor A (101) + peer Doctor 103 in Hospital A."""
    target_date = date(2027, 1, 6)
    with sf() as db:
        db.execute(
            text(
                "INSERT INTO HospitalConfiguration (HospitalID, ConfigKey, ConfigValue) "
                "VALUES (:hid, :k, :v)"
            ),
            {"hid": HOSPITAL_A, "k": KEY_REGIONAL_TIMEZONE, "v": "Asia/Kolkata"},
        )
        # Peer doctor 103 in Hospital A to verify cross-doctor isolation & alternative rescheduling
        peer_user = UserAccount(
            user_id=203,
            identity_provider="EntraID",
            external_subject_id="entra-doc-103",
            email="doc103@hospa.local",
            display_name="Dr. Peer Rao",
            account_status="Active",
        )
        peer_doc = Doctor(
            doctor_id=103,
            user_id=203,
            first_name="Peer",
            last_name="Rao",
            professional_registration_no="MED-A-103",
            doctor_status="Active",
        )
        peer_hd = HospitalDoctor(
            hospital_id=HOSPITAL_A,
            doctor_id=103,
            doctor_status="Active",
        )
        # Give peer doctor a HospitalMembership too (role_id=3 Doctor in world fixture)
        peer_hm = HospitalMembership(
            hospital_id=HOSPITAL_A,
            user_id=203,
            role_id=3,
            is_active=True,
        )
        db.add_all([peer_user, peer_doc, peer_hd, peer_hm])

        # Working hour for Doctor A on Wednesday (isoweekday=3 for 2027-01-06)
        db.add(
            DoctorWorkingHour(
                doctor_id=101,
                hospital_id=HOSPITAL_A,
                day_of_week=3,
                start_time=time(9, 0),
                end_time=time(13, 0),
                is_active=True,
            )
        )

        # Doctor A slots on 2027-01-06
        slot_avail_10 = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 6, 10, 0),
            end_at=datetime(2027, 1, 6, 10, 30),
            slot_status="Available",
        )
        slot_booked_1030 = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 6, 10, 30),
            end_at=datetime(2027, 1, 6, 11, 0),
            slot_status="Reserved",
        )
        slot_reserved_no_appt = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 6, 11, 0),
            end_at=datetime(2027, 1, 6, 11, 30),
            slot_status="Reserved",
        )
        slot_avail_afternoon = AppointmentSlot(
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 6, 15, 0),
            end_at=datetime(2027, 1, 6, 15, 30),
            slot_status="Available",
        )
        # Peer doctor available slot in Hospital A + Hospital B slot (must never appear)
        slot_peer_alt = AppointmentSlot(
            doctor_id=103,
            hospital_id=HOSPITAL_A,
            start_at=datetime(2027, 1, 6, 11, 0),
            end_at=datetime(2027, 1, 6, 11, 30),
            slot_status="Available",
        )
        slot_hosp_b = AppointmentSlot(
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime(2027, 1, 6, 11, 0),
            end_at=datetime(2027, 1, 6, 11, 30),
            slot_status="Available",
        )
        db.add_all(
            [
                slot_avail_10,
                slot_booked_1030,
                slot_reserved_no_appt,
                slot_avail_afternoon,
                slot_peer_alt,
                slot_hosp_b,
            ]
        )
        db.flush()

        if db.get(Patient, 201) is None:
            db.add(
                Patient(
                    patient_id=201,
                    user_id=2,
                    first_name="Maya",
                    last_name="Alpha",
                    date_of_birth=date(1990, 5, 10),
                    phone="+1-555-SECRET-A",
                    national_id="SSN-999-88-7777",
                )
            )
            db.add(
                HospitalPatient(
                    hospital_id=HOSPITAL_A,
                    patient_id=201,
                    medical_record_number="MRN-A-100",
                    is_active=True,
                )
            )
            db.flush()

        booked_appt = Appointment(
            patient_id=201,
            doctor_id=101,
            slot_id=slot_booked_1030.slot_id,
            hospital_id=HOSPITAL_A,
            appointment_mode="InPerson",
            appointment_status="Booked",
        )
        wait_1 = WaitingListEntry(
            patient_id=201,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            preferred_date=target_date,
            entry_status="Waiting",
        )
        db.add_all([booked_appt, wait_1])
        db.commit()
        return {
            "slot_avail_10": slot_avail_10.slot_id,
            "slot_booked_1030": slot_booked_1030.slot_id,
            "slot_reserved_no_appt": slot_reserved_no_appt.slot_id,
            "slot_avail_afternoon": slot_avail_afternoon.slot_id,
            "slot_peer_alt": slot_peer_alt.slot_id,
            "booked_appt_id": booked_appt.appointment_id,
            "wait_1_id": wait_1.waiting_list_id,
        }


def test_planned_unavailability_submit_withdraw_reject_and_approve_blocks_slots(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    ids = _seed_peer_doctor_and_slots(sf)

    # 1. Doctor A submits PlannedUnavailability (10:00 - 12:00) -> Pending, slots NOT blocked yet
    create_resp = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "PlannedUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "10:00:00",
            "end_time": "12:00:00",
            "reason": "Scheduled surgical procedure at OT-2.",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    req_id = created["request"]["request_id"]
    assert created["request"]["request_status"] == "Pending"
    assert created["blocked_slots_created"] == 0
    assert created["request"]["affected_booked_appointments_count"] == 1

    # Verify zero PII leaked to doctor response
    raw_doc_json = json.dumps(created).lower()
    for sensitive in ("maya", "secret", "ssn-999", "mrn-a-100", "phone", "national", "email"):
        assert sensitive not in raw_doc_json

    with sf() as db:
        slot_10 = db.get(AppointmentSlot, ids["slot_avail_10"])
        assert slot_10 is not None
        assert slot_10.slot_status == "Available"

    # 2. Overlapping Pending/Active request -> 409 Conflict
    overlap_resp = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "TemporaryScheduleChange",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "11:00:00",
            "end_time": "13:00:00",
            "reason": "Overlapping shift change test.",
        },
    )
    assert overlap_resp.status_code == 409

    # 3. Withdraw Pending request -> Withdrawn, freeing the window for re-submission
    withdraw_resp = world.client.patch(
        f"/api/v1/scheduling/me/availability-requests/{req_id}/withdraw",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert withdraw_resp.status_code == 200
    assert withdraw_resp.json()["request_status"] == "Withdrawn"

    # Withdrawing non-Pending again -> 409 Conflict
    withdraw_again = world.client.patch(
        f"/api/v1/scheduling/me/availability-requests/{req_id}/withdraw",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert withdraw_again.status_code == 409

    # 4. Submit again, Admin rejects without comment -> 422; with comment -> Rejected
    r2 = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "PlannedUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "10:00:00",
            "end_time": "12:00:00",
            "reason": "Morning department tumor board.",
        },
    )
    assert r2.status_code == 201
    req2_id = r2.json()["request"]["request_id"]

    bad_reject = world.client.patch(
        f"/api/v1/hospital/schedules/availability-requests/{req2_id}/review",
        headers=headers("admin_a", HOSPITAL_A),
        json={"decision": "reject"},
    )
    assert bad_reject.status_code == 422

    reject_ok = world.client.patch(
        f"/api/v1/hospital/schedules/availability-requests/{req2_id}/review",
        headers=headers("admin_a", HOSPITAL_A),
        json={"decision": "reject", "admin_comment": "Clinic coverage insufficient on Dec 30."},
    )
    assert reject_ok.status_code == 200
    assert reject_ok.json()["request"]["request_status"] == "Rejected"

    # 5. Submit third Planned request, verify Admin Overview + Notification surface it, then Approve
    r3 = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "PlannedUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "10:00:00",
            "end_time": "12:00:00",
            "reason": "Mandatory continuing surgical workshop.",
        },
    )
    assert r3.status_code == 201
    req3_id = r3.json()["request"]["request_id"]

    notif_resp = world.client.get(
        "/api/v1/hospital/notifications",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert notif_resp.status_code == 200
    assert any(
        n["notification_id"] == "task-availability-requests-pending"
        for n in notif_resp.json()["items"]
    )

    approve_resp = world.client.patch(
        f"/api/v1/hospital/schedules/availability-requests/{req3_id}/review",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "decision": "approve",
            "admin_comment": "Approved with backup doctor assignment.",
        },
    )
    assert approve_resp.status_code == 200, approve_resp.text
    app_data = approve_resp.json()
    assert app_data["request"]["request_status"] == "Approved"
    assert app_data["blocked_slots_created"] == 1  # 10:00 Available slot blocked
    assert app_data["preserved_slots_count"] == 2  # 10:30 Booked + 11:00 Reserved untouched!
    assert app_data["affected_booked_appointments_count"] == 1
    assert app_data["affected_waiting_list_count"] == 1

    # Doctor cannot withdraw an Approved request -> 409
    assert (
        world.client.patch(
            f"/api/v1/scheduling/me/availability-requests/{req3_id}/withdraw",
            headers=headers("doctor_a", HOSPITAL_A),
        ).status_code
        == 409
    )

    with sf() as db:
        s10 = db.get(AppointmentSlot, ids["slot_avail_10"])
        s1030 = db.get(AppointmentSlot, ids["slot_booked_1030"])
        s11 = db.get(AppointmentSlot, ids["slot_reserved_no_appt"])
        s15 = db.get(AppointmentSlot, ids["slot_avail_afternoon"])
        appt = db.get(Appointment, ids["booked_appt_id"])
        assert s10 is not None and s10.slot_status == "Blocked"
        assert s1030 is not None and s1030.slot_status == "Reserved"
        assert s11 is not None and s11.slot_status == "Reserved"
        assert s15 is not None and s15.slot_status == "Available"  # outside 10:00-12:00 window
        assert appt is not None and appt.appointment_status == "Booked"

        # Rescheduling onto the Blocked slot must fail with 409 Conflict
        events = list(
            db.execute(
                select(AuditEvent.event_type).where(
                    AuditEvent.entity_name == "DoctorAvailabilityRequest",
                    AuditEvent.hospital_id == HOSPITAL_A,
                )
            ).scalars()
        )
        assert "DoctorAvailabilityRequestSubmitted" in events
        assert "DoctorAvailabilityRequestWithdrawn" in events
        assert "HospitalAvailabilityRequestRejected" in events
        assert "HospitalAvailabilityRequestApproved" in events

    blocked_resched = world.client.post(
        f"/api/v1/hospital/appointments/{ids['booked_appt_id']}/reschedule",
        headers=headers("admin_a", HOSPITAL_A),
        json={"new_slot_id": ids["slot_avail_10"], "reason": "Test blocked guard"},
    )
    assert blocked_resched.status_code == 409

    # Future slot generation over 2027-01-06 must skip the 10:00-12:00 approved unavailability
    gen_resp = world.client.post(
        "/api/v1/hospital/schedules/slots/generate",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "doctor_id": 101,
            "start_date": "2027-01-06",
            "end_date": "2027-01-06",
            "slot_duration_minutes": 30,
        },
    )
    assert gen_resp.status_code == 201
    with sf() as db:
        slot_1130 = db.execute(
            select(AppointmentSlot).where(
                AppointmentSlot.hospital_id == HOSPITAL_A,
                AppointmentSlot.doctor_id == 101,
                AppointmentSlot.start_at == datetime(2027, 1, 6, 11, 30),
            )
        ).scalar_one_or_none()
        assert slot_1130 is None


def test_emergency_unavailability_immediately_blocks_slots_surfaces_impact_and_resolves(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    ids = _seed_peer_doctor_and_slots(sf)

    # Doctor reports full-day EmergencyUnavailability on 2026-12-30
    em_resp = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "EmergencyUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": True,
            "reason": "Family medical emergency requiring immediate departure.",
        },
    )
    assert em_resp.status_code == 201, em_resp.text
    em_data = em_resp.json()
    req_id = em_data["request"]["request_id"]
    assert em_data["request"]["request_status"] == "EmergencyReported"
    assert em_data["blocked_slots_created"] == 2  # both 10:00 and 15:00 Available slots blocked
    assert em_data["preserved_slots_count"] == 2  # 10:30 Booked and 11:00 Reserved untouched

    # Critical alert appears in HospitalNotificationCenter
    notif_resp = world.client.get(
        "/api/v1/hospital/notifications",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert notif_resp.status_code == 200
    em_notifs = [
        n
        for n in notif_resp.json()["items"]
        if n["notification_id"] == "task-emergency-unavailability"
    ]
    assert len(em_notifs) == 1
    assert em_notifs[0]["severity"] == "critical"

    # Admin inspects impact (affected booked appointments, waiting list order, alternative slots)
    impact_resp = world.client.get(
        f"/api/v1/hospital/schedules/availability-requests/{req_id}/impact",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert impact_resp.status_code == 200, impact_resp.text
    impact = impact_resp.json()
    assert len(impact["affected_appointments"]) == 1
    assert impact["affected_appointments"][0]["appointment_id"] == ids["booked_appt_id"]
    assert len(impact["affected_waiting_list"]) == 1
    assert impact["affected_waiting_list"][0]["waiting_list_id"] == ids["wait_1_id"]
    assert impact["affected_waiting_list"][0]["queue_position"] == 1
    alt_slot_ids = {s["slot_id"] for s in impact["alternative_slots"]}
    assert ids["slot_peer_alt"] in alt_slot_ids
    # Ensure no Phone / NationalID / Email exposed in impact payload
    raw_impact = json.dumps(impact).lower()
    for sensitive in ("phone", "national", "email", "secret", "ssn-999"):
        assert sensitive not in raw_impact

    # Waiting-list entry stays untouched in 'Waiting' status
    with sf() as db:
        wl = db.get(WaitingListEntry, ids["wait_1_id"])
        assert wl is not None
        assert wl.entry_status == "Waiting"

    # Admin manually reschedules booked appointment to Peer Doctor 103's available slot
    resched = world.client.post(
        f"/api/v1/hospital/appointments/{ids['booked_appt_id']}/reschedule",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "new_slot_id": ids["slot_peer_alt"],
            "reason": "Reassigned due to emergency unavailability.",
        },
    )
    assert resched.status_code == 200

    # Vacated emergency slot must stay Blocked (not reopen as Available!)
    with sf() as db:
        old_slot = db.get(AppointmentSlot, ids["slot_booked_1030"])
        assert old_slot is not None
        assert old_slot.slot_status == "Blocked"

    # Cannot promote waiting-list patient onto an unavailable slot even if temporarily checked
    assert (
        world.client.post(
            f"/api/v1/hospital/waiting-list/{ids['wait_1_id']}/promote",
            headers=headers("admin_a", HOSPITAL_A),
            json={"slot_id": ids["slot_booked_1030"], "appointment_mode": "InPerson"},
        ).status_code
        == 409
    )

    # Admin marks emergency as Resolved
    resolve_resp = world.client.patch(
        f"/api/v1/hospital/schedules/availability-requests/{req_id}/review",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "decision": "resolve",
            "admin_comment": "All impacted patients contacted and rescheduled.",
        },
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["request"]["request_status"] == "Resolved"
    assert resolve_resp.json()["affected_booked_appointments_count"] == 0

    # Doctor sees timezone and resolved admin comment on list endpoint
    doc_list = world.client.get(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert doc_list.status_code == 200
    body = doc_list.json()
    assert body["hospital_timezone"] == "Asia/Kolkata"
    assert body["summary"]["resolved_count"] == 1
    assert body["items"][0]["admin_comment"] == "All impacted patients contacted and rescheduled."


def test_cross_doctor_cross_hospital_and_role_isolation_enforced(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    _seed_peer_doctor_and_slots(sf)

    # Doctor A creates a Pending request in Hospital A
    created = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "PlannedUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "reason": "Cross-tenant isolation check request.",
        },
    )
    assert created.status_code == 201
    req_id = created.json()["request"]["request_id"]

    # Unauthenticated -> 401
    assert world.client.get("/api/v1/scheduling/me/availability-requests").status_code == 401
    assert (
        world.client.get("/api/v1/hospital/schedules/availability-requests").status_code == 401
    )

    # Non-doctor roles cannot call doctor endpoints -> 403
    for role_key in ("admin_a", "patient_a", "superadmin"):
        assert (
            world.client.get(
                "/api/v1/scheduling/me/availability-requests",
                headers=headers(role_key, HOSPITAL_A),
            ).status_code
            == 403
        )

    # Doctor/Patient/SuperAdmin cannot call admin availability endpoints -> 403
    for role_key in ("doctor_a", "patient_a", "superadmin"):
        assert (
            world.client.get(
                "/api/v1/hospital/schedules/availability-requests",
                headers=headers(role_key, HOSPITAL_A),
            ).status_code
            == 403
        )

    # Cross-hospital isolation: Doctor B / Admin B in Hospital B cannot read Hospital A data
    assert (
        world.client.get(
            "/api/v1/scheduling/me/availability-requests",
            headers=headers("doctor_a", HOSPITAL_B),
        ).status_code
        == 403
    )
    b_list = world.client.get(
        "/api/v1/hospital/schedules/availability-requests",
        headers=headers("admin_b", HOSPITAL_B),
    )
    assert b_list.status_code == 200
    assert b_list.json()["items"] == []
    assert (
        world.client.get(
            f"/api/v1/hospital/schedules/availability-requests/{req_id}/impact",
            headers=headers("admin_b", HOSPITAL_B),
        ).status_code
        == 404
    )
    assert (
        world.client.patch(
            f"/api/v1/hospital/schedules/availability-requests/{req_id}/review",
            headers=headers("admin_b", HOSPITAL_B),
            json={"decision": "approve"},
        ).status_code
        == 404
    )

    # Cross-doctor isolation within same hospital (Doctor B 102 in Hospital A cannot withdraw)
    world.tenant_repo.memberships.add((HOSPITAL_A, 5, RoleName.DOCTOR))
    world.tenant_repo.active_doctors.add((HOSPITAL_A, 102))
    with sf() as db:
        db.add(HospitalDoctor(hospital_id=HOSPITAL_A, doctor_id=102, doctor_status="Active"))
        db.commit()
    assert (
        world.client.patch(
            f"/api/v1/scheduling/me/availability-requests/{req_id}/withdraw",
            headers=headers("doctor_b", HOSPITAL_A),
        ).status_code
        == 404
    )


def test_temporary_schedule_change_validation_cancellation_and_waiting_list_queue_order(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    """Cover TemporaryScheduleChange, FIFO waiting-list order, cancel blocking, and validation."""
    world, sf, _graph = hospital_ops_world
    ids = _seed_peer_doctor_and_slots(sf)

    # Seed a second patient and waiting-list entry after wait_1 to verify FIFO order
    with sf() as db:
        pat_203 = Patient(
            patient_id=203,
            user_id=203,
            first_name="Kiran",
            last_name="Dev",
            date_of_birth=date(1992, 8, 12),
            phone="+1-555-SECRET-203",
            national_id="SSN-203-00-0001",
        )
        hp_203 = HospitalPatient(
            hospital_id=HOSPITAL_A,
            patient_id=203,
            medical_record_number="MRN-A-203",
            is_active=True,
        )
        db.add_all([pat_203, hp_203])
        db.flush()
        wait_2 = WaitingListEntry(
            patient_id=203,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            preferred_date=date(2027, 1, 6),
            entry_status="Notified",
            created_at=datetime(2027, 1, 5, 12, 0),
        )
        # Ensure wait_1 created_at precedes wait_2
        wait_1_row = db.get(WaitingListEntry, ids["wait_1_id"])
        assert wait_1_row is not None
        wait_1_row.created_at = datetime(2027, 1, 5, 9, 0)
        db.add(wait_2)
        db.commit()
        wait_2_id = wait_2.waiting_list_id

    # Validation edge cases -> 422
    for invalid_payload in (
        {
            "request_type": "PlannedUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "14:00:00",
            "end_time": "12:00:00",
            "reason": "Reversed times validation",
        },
        {
            "request_type": "PlannedUnavailability",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "reason": "Missing start and end times",
        },
        {
            "request_type": "TemporaryScheduleChange",
            "request_date": "2027-01-06",
            "is_full_day": True,
            "reason": "No",
        },
    ):
        assert (
            world.client.post(
                "/api/v1/scheduling/me/availability-requests",
                headers=headers("doctor_a", HOSPITAL_A),
                json=invalid_payload,
            ).status_code
            == 422
        )

    # 1. Submit TemporaryScheduleChange (10:00 - 12:00) and approve with default (no slot block)
    t_resp = world.client.post(
        "/api/v1/scheduling/me/availability-requests",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "request_type": "TemporaryScheduleChange",
            "request_date": "2027-01-06",
            "is_full_day": False,
            "start_time": "10:00:00",
            "end_time": "12:00:00",
            "reason": "Shifting morning clinic format for telehealth follow-ups.",
        },
    )
    assert t_resp.status_code == 201
    t_id = t_resp.json()["request"]["request_id"]

    # Cannot resolve a non-Emergency request -> 409
    assert (
        world.client.patch(
            f"/api/v1/hospital/schedules/availability-requests/{t_id}/review",
            headers=headers("admin_a", HOSPITAL_A),
            json={"decision": "resolve"},
        ).status_code
        == 409
    )

    t_app = world.client.patch(
        f"/api/v1/hospital/schedules/availability-requests/{t_id}/review",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "decision": "approve",
            "admin_comment": "Approved temporary format shift without blocking slots.",
        },
    )
    assert t_app.status_code == 200
    assert t_app.json()["blocked_slots_created"] == 0

    # Verify FIFO waiting-list order preserved and unmutated on impact endpoint
    impact_t = world.client.get(
        f"/api/v1/hospital/schedules/availability-requests/{t_id}/impact",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert impact_t.status_code == 200
    wl_items = impact_t.json()["affected_waiting_list"]
    assert [(w["waiting_list_id"], w["queue_position"]) for w in wl_items] == [
        (ids["wait_1_id"], 1),
        (wait_2_id, 2),
    ]

    # If the Doctor cancels a Booked appointment inside an Approved TemporaryScheduleChange window,
    # the vacated slot must transition to Blocked rather than reopening as Available.
    cancel_doc = world.client.patch(
        f"/api/v1/appointments/me/{ids['booked_appt_id']}/status",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"appointment_status": "Cancelled", "reason": "Doctor cancelled during temp shift"},
    )
    assert cancel_doc.status_code == 200
    with sf() as db:
        vacated = db.get(AppointmentSlot, ids["slot_booked_1030"])
        assert vacated is not None
        assert vacated.slot_status == "Blocked"

    # Promoting a waiting-list patient onto an open slot within an active Approved request -> 409
    promote_blocked = world.client.post(
        f"/api/v1/hospital/waiting-list/{ids['wait_1_id']}/promote",
        headers=headers("admin_a", HOSPITAL_A),
        json={"slot_id": ids["slot_avail_10"], "appointment_mode": "InPerson"},
    )
    assert promote_blocked.status_code == 409

    # Reschedule-slot list must exclude blocked/unavailable Doctor 101 10:00 slot
    resched_list = world.client.get(
        "/api/v1/hospital/appointments/available-slots",
        headers=headers("admin_a", HOSPITAL_A),
        params={"date_from": "2027-01-06", "date_to": "2027-01-06"},
    )
    assert resched_list.status_code == 200
    listed_ids = {s["slot_id"] for s in resched_list.json()["items"]}
    assert ids["slot_avail_10"] not in listed_ids
    assert ids["slot_peer_alt"] in listed_ids
