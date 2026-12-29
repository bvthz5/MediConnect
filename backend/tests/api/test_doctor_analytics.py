"""API security and aggregation tests for Doctor Reports & Analytics."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.consultation.models import Consultation
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_analytics_tables(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        db.execute(
            text(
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
                """
            )
        )
        db.commit()


def test_doctor_analytics_aggregation_date_filter_and_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    with sf() as db:
        s1 = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 4, 1, 9, 0),
            end_at=datetime(2027, 4, 1, 9, 30),
            slot_status="Reserved",
        )
        s2 = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 4, 2, 10, 0),
            end_at=datetime(2027, 4, 2, 10, 30),
            slot_status="Reserved",
        )
        s3 = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 4, 3, 11, 0),
            end_at=datetime(2027, 4, 3, 11, 30),
            slot_status="Available",
        )
        s_other_doc = AppointmentSlot(
            hospital_id=HOSPITAL_B,
            doctor_id=102,
            start_at=datetime(2027, 4, 1, 14, 0),
            end_at=datetime(2027, 4, 1, 14, 30),
            slot_status="Reserved",
        )
        db.add_all([s1, s2, s3, s_other_doc])
        db.flush()

        a1 = Appointment(
            hospital_id=HOSPITAL_A,
            patient_id=201,
            doctor_id=101,
            slot_id=s1.slot_id,
            appointment_mode="InPerson",
            appointment_status="Completed",
        )
        a2 = Appointment(
            hospital_id=HOSPITAL_A,
            patient_id=201,
            doctor_id=101,
            slot_id=s2.slot_id,
            appointment_mode="Online",
            appointment_status="Cancelled",
        )
        a_other = Appointment(
            hospital_id=HOSPITAL_B,
            patient_id=202,
            doctor_id=102,
            slot_id=s_other_doc.slot_id,
            appointment_mode="InPerson",
            appointment_status="Completed",
        )
        db.add_all([a1, a2, a_other])
        db.flush()

        # Two consultations for patient 201 (repeat visit)
        db.add(
            Consultation(
                appointment_id=a1.appointment_id,
                patient_id=201,
                doctor_id=101,
                started_at=datetime(2027, 4, 1, 9, 5),
                consultation_status="Completed",
                hospital_id=HOSPITAL_A,
            )
        )
        db.add(
            Consultation(
                appointment_id=a2.appointment_id,
                patient_id=201,
                doctor_id=101,
                started_at=datetime(2027, 4, 2, 10, 5),
                consultation_status="Open",
                hospital_id=HOSPITAL_A,
            )
        )
        # Other doctor consultation must never leak
        db.add(
            Consultation(
                appointment_id=a_other.appointment_id,
                patient_id=202,
                doctor_id=102,
                started_at=datetime(2027, 4, 1, 14, 5),
                consultation_status="Completed",
                hospital_id=HOSPITAL_B,
            )
        )
        db.commit()

    assert world.client.get("/api/v1/reporting/me/analytics").status_code == 401
    assert (
        world.client.get(
            "/api/v1/reporting/me/analytics", headers=headers("admin_a", HOSPITAL_A)
        ).status_code
        == 403
    )

    resp = world.client.get(
        "/api/v1/reporting/me/analytics?date_from=2027-04-01&date_to=2027-04-05",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_consultations"] == 2
    assert body["completed_consultations"] == 1
    assert body["open_consultations"] == 1
    assert body["utilization"]["completed_appointments"] == 1
    assert body["utilization"]["cancelled_appointments"] == 1
    assert body["utilization"]["booked_slots"] == 1
    assert body["utilization"]["available_slots"] == 1
    assert body["utilization"]["utilization_rate_percent"] == 50.0
    assert body["follow_up_trends"]["repeat_visit_patients"] == 1
    assert body["follow_up_trends"]["follow_up_rate_percent"] == 100.0
    assert len(body["daily_volume"]) == 2
    assert len(body["monthly_volume"]) == 1
