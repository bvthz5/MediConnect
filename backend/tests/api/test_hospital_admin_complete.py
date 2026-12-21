"""API tests for Hospital Profile, Preferences, Waiting List, Rescheduling, and Doctor Invites."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.audit.models import AuditEvent
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import (
    FakeGraphProvider,
    hospital_ops_world,  # noqa: F401
)
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers


def _ensure_waiting_list_table(sf: sessionmaker[Session]) -> None:
    with sf() as db:
        cols = [
            row[1]
            for row in db.execute(text("PRAGMA table_info(HospitalConfiguration)")).all()
        ]
        if "Description" not in cols:
            db.execute(text("ALTER TABLE HospitalConfiguration ADD COLUMN Description TEXT NULL"))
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
        db.commit()


def test_hospital_profile_and_preferences_lifecycle(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    world, sf, _graph = hospital_ops_world
    _ensure_waiting_list_table(sf)
    h_a = headers("admin_a", HOSPITAL_A)

    res = world.client.get("/api/v1/hospital/profile", headers=h_a)
    assert res.status_code == 200
    assert res.json()["hospital_code"] == "MEDICONNECT_A"

    invalid_coord = world.client.put(
        "/api/v1/hospital/profile",
        headers=h_a,
        json={
            "hospital_name": "MediConnect Test Hospital A",
            "registration_number": "REG-A-001",
            "email": "admin@apollo.org",
            "phone": "+91 80 1234 5678",
            "line1": "154 Bannerghatta Rd",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "India",
            "postal_code": "560076",
            "latitude": 95.0,
            "longitude": 77.5,
            "timezone": "Asia/Kolkata",
        },
    )
    assert invalid_coord.status_code == 422

    ok = world.client.put(
        "/api/v1/hospital/profile",
        headers=h_a,
        json={
            "hospital_name": "MediConnect Test Hospital A",
            "registration_number": "REG-A-001",
            "hospital_type": "Multi-Specialty",
            "email": "admin@apollo.org",
            "phone": "+91 80 1234 5678",
            "website": "https://apollo.org",
            "line1": "154 Bannerghatta Rd",
            "city": "Bengaluru",
            "district": "Bengaluru Urban",
            "state": "Karnataka",
            "country": "India",
            "postal_code": "560076",
            "latitude": 12.8958,
            "longitude": 77.5988,
            "timezone": "Asia/Kolkata",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["latitude"] == pytest.approx(12.8958)
    assert ok.json()["timezone"] == "Asia/Kolkata"

    bad_prefs = world.client.put(
        "/api/v1/hospital/configuration/preferences",
        headers=h_a,
        json={
            "timezone": "Asia/Kolkata",
            "locale": "en-IN",
            "date_format": "DD/MM/YYYY",
            "opening_time": "18:00",
            "closing_time": "09:00",
            "working_days": ["Mon", "Tue"],
            "default_slot_minutes": 30,
            "max_advance_days": 30,
            "cancellation_window_hours": 24,
            "allow_online_booking": True,
            "allow_waiting_list": True,
            "buffer_minutes": 5,
            "reminder_24h_enabled": True,
            "reminder_1h_enabled": True,
            "waiting_list_alerts_enabled": True,
            "session_idle_minutes": 30,
            "primary_color": "#06272E",
            "accent_color": "#0D9488",
        },
    )
    assert bad_prefs.status_code == 422

    good_prefs = world.client.put(
        "/api/v1/hospital/configuration/preferences",
        headers=h_a,
        json={
            "timezone": "Asia/Kolkata",
            "locale": "en-IN",
            "date_format": "DD/MM/YYYY",
            "opening_time": "08:00",
            "closing_time": "20:00",
            "working_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
            "default_slot_minutes": 20,
            "max_advance_days": 45,
            "cancellation_window_hours": 12,
            "allow_online_booking": True,
            "allow_waiting_list": True,
            "buffer_minutes": 5,
            "reminder_24h_enabled": True,
            "reminder_1h_enabled": False,
            "waiting_list_alerts_enabled": True,
            "session_idle_minutes": 20,
            "primary_color": "#06272E",
            "accent_color": "#0D9488",
        },
    )
    assert good_prefs.status_code == 200
    assert good_prefs.json()["default_slot_minutes"] == 20


def test_waiting_list_and_appointment_rescheduling(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    world, sf, _graph = hospital_ops_world
    _ensure_waiting_list_table(sf)
    h_a = headers("admin_a", HOSPITAL_A)
    h_b = headers("admin_b", HOSPITAL_B)

    tomorrow = datetime.now(UTC).date() + timedelta(days=2)
    with sf() as db:
        slot2 = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime.combine(tomorrow, time(11, 0)),
            end_at=datetime.combine(tomorrow, time(11, 30)),
            slot_status="Available",
        )
        db.add(slot2)
        db.commit()
        slot2_id = slot2.slot_id

    pref_date = (datetime.now(UTC).date() + timedelta(days=3)).isoformat()
    wl_res = world.client.post(
        "/api/v1/hospital/waiting-list",
        headers=h_a,
        json={"patient_id": 201, "doctor_id": 101, "preferred_date": pref_date},
    )
    assert wl_res.status_code == 201
    wl_id = wl_res.json()["waiting_list_id"]

    dup_wl = world.client.post(
        "/api/v1/hospital/waiting-list",
        headers=h_a,
        json={"patient_id": 201, "doctor_id": 101, "preferred_date": pref_date},
    )
    assert dup_wl.status_code == 409

    b_list = world.client.get("/api/v1/hospital/waiting-list", headers=h_b)
    assert b_list.status_code == 200
    assert b_list.json()["total"] == 0

    upd_wl = world.client.patch(
        f"/api/v1/hospital/waiting-list/{wl_id}",
        headers=h_a,
        json={"entry_status": "Notified"},
    )
    assert upd_wl.status_code == 200
    assert upd_wl.json()["entry_status"] == "Notified"

    slots_res = world.client.get(
        "/api/v1/hospital/appointments/available-slots",
        headers=h_a,
        params={"doctor_id": 101},
    )
    assert slots_res.status_code == 200
    assert any(s["slot_id"] == slot2_id for s in slots_res.json()["items"])

    resched = world.client.post(
        "/api/v1/hospital/appointments/601/reschedule",
        headers=h_a,
        json={"new_slot_id": slot2_id, "reason": "Patient requested 11am"},
    )
    assert resched.status_code == 200
    assert resched.json()["slot_id"] == slot2_id

    done = world.client.patch(
        "/api/v1/hospital/appointments/601/status",
        headers=h_a,
        json={"appointment_status": "Completed"},
    )
    assert done.status_code == 200
    invalid_trans = world.client.patch(
        "/api/v1/hospital/appointments/601/status",
        headers=h_a,
        json={"appointment_status": "Cancelled"},
    )
    assert invalid_trans.status_code == 422

    with sf() as db:
        audits = (
            db.execute(
                select(AuditEvent.event_type).where(AuditEvent.hospital_id == HOSPITAL_A)
            )
            .scalars()
            .all()
        )
    assert "HospitalAppointmentRescheduled" in audits
    assert "HospitalWaitingListCreated" in audits


def test_doctor_creation_with_entra_invitation_forces_pending(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    world, _sf, graph = hospital_ops_world
    h_a = headers("admin_a", HOSPITAL_A)

    res = world.client.post(
        "/api/v1/hospital/doctors",
        headers=h_a,
        json={
            "first_name": "Meera",
            "last_name": "Krishnan",
            "professional_registration_no": "KMC-INV-77",
            "email": "meera.krishnan@gmail.com",
            "doctor_status": "Active",
            "send_invitation": True,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["doctor_status"] == "Pending"
    assert body["invitation_status"] == "Pending"
    assert body["delivery_status"] == "invitation_created"
    assert len(graph.requests) == 1
    assert graph.requests[0].invited_email == "meera.krishnan@gmail.com"
