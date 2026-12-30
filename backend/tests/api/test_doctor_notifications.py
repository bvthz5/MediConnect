"""API security and aggregation tests for the Doctor Notification Center."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.documents.models import InvestigationRequest
from app.modules.scheduling.models import AppointmentSlot, DoctorAvailabilityRequest
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_notification_source_tables(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        for ddl in (
            """
            CREATE TABLE IF NOT EXISTS InvestigationRequest (
                InvestigationRequestID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                ConsultationID INTEGER NULL,
                MedicalDocumentID INTEGER NULL,
                InvestigationCategory VARCHAR(30) NOT NULL,
                TestName VARCHAR(160) NOT NULL,
                ClinicalIndication VARCHAR(500) NULL,
                Priority VARCHAR(20) NOT NULL DEFAULT 'Routine',
                InvestigationStatus VARCHAR(20) NOT NULL DEFAULT 'Ordered',
                FindingsSummary VARCHAR(2000) NULL,
                ClinicalInterpretation VARCHAR(2000) NULL,
                RequestedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CompletedAt DATETIME NULL,
                UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS DoctorAvailabilityRequest (
                RequestID INTEGER PRIMARY KEY AUTOINCREMENT,
                DoctorID INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL,
                RequestType VARCHAR(30) NOT NULL,
                RequestDate DATE NOT NULL,
                StartAt DATETIME NOT NULL,
                EndAt DATETIME NOT NULL,
                IsFullDay INTEGER NOT NULL DEFAULT 0,
                Reason VARCHAR(500) NOT NULL,
                RequestStatus VARCHAR(25) NOT NULL DEFAULT 'Pending',
                SubmittedByUserID INTEGER NULL,
                ReviewedByUserID INTEGER NULL,
                SubmittedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ReviewedAt DATETIME NULL,
                AdminComment VARCHAR(500) NULL,
                UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS HospitalAnnouncement (
                AnnouncementID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                CreatedByUserID INTEGER NOT NULL,
                Title VARCHAR(160) NOT NULL,
                Body VARCHAR(2000) NOT NULL,
                TargetAudience VARCHAR(20) NOT NULL DEFAULT 'Doctors',
                Priority VARCHAR(20) NOT NULL DEFAULT 'Normal',
                IsActive INTEGER NOT NULL DEFAULT 1,
                PublishedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ExpiresAt DATETIME NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS ConversationThread (
                ThreadID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                PatientID INTEGER NOT NULL,
                ConsultationID INTEGER NULL,
                Subject VARCHAR(200) NOT NULL,
                ThreadStatus VARCHAR(20) NOT NULL DEFAULT 'Open',
                CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                LastMessageAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS ThreadMessage (
                MessageID INTEGER PRIMARY KEY AUTOINCREMENT,
                ThreadID INTEGER NOT NULL,
                SenderUserID INTEGER NOT NULL,
                SenderRole VARCHAR(30) NOT NULL,
                Body VARCHAR(2000) NOT NULL,
                IsRead INTEGER NOT NULL DEFAULT 0,
                SentAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS Notification (
                NotificationID INTEGER PRIMARY KEY AUTOINCREMENT,
                RecipientUserID INTEGER NOT NULL,
                AppointmentID INTEGER NULL,
                NotificationType VARCHAR(40) NOT NULL,
                Channel VARCHAR(20) NOT NULL,
                ScheduledAt DATETIME NOT NULL,
                NotificationStatus VARCHAR(20) NOT NULL DEFAULT 'Queued',
                CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ReadAt DATETIME NULL,
                HospitalID INTEGER NOT NULL
            )
            """,
        ):
            db.execute(text(ddl))
        db.commit()


def test_doctor_notifications_aggregates_doctor_scoped_events_and_enforces_isolation(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world
    now_utc = datetime.now(UTC)

    with sf() as db:
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=(now_utc + timedelta(hours=3)).replace(tzinfo=None),
            end_at=(now_utc + timedelta(hours=3, minutes=30)).replace(tzinfo=None),
            slot_status="Booked",
        )
        db.add(slot)
        db.flush()
        db.add(
            Appointment(
                hospital_id=HOSPITAL_A,
                patient_id=201,
                doctor_id=101,
                slot_id=slot.slot_id,
                appointment_mode="Online",
                appointment_status="Booked",
            )
        )
        db.add(
            DoctorAvailabilityRequest(
                doctor_id=101,
                hospital_id=HOSPITAL_A,
                request_type="PlannedUnavailability",
                request_date=now_utc.date(),
                start_at=now_utc.replace(tzinfo=None),
                end_at=(now_utc + timedelta(hours=4)).replace(tzinfo=None),
                is_full_day=False,
                reason="Conference",
                request_status="Approved",
                admin_comment="Approved by admin",
                reviewed_at=now_utc.replace(tzinfo=None),
            )
        )
        db.add(
            InvestigationRequest(
                hospital_id=HOSPITAL_A,
                patient_id=201,
                doctor_id=101,
                investigation_category="Lab",
                test_name="HbA1c",
                priority="Routine",
                investigation_status="Completed",
                completed_at=now_utc.replace(tzinfo=None),
            )
        )
        # Another doctor's investigation in Hospital B must never appear
        db.add(
            InvestigationRequest(
                hospital_id=HOSPITAL_B,
                patient_id=202,
                doctor_id=102,
                investigation_category="Radiology",
                test_name="Chest X-Ray",
                priority="Urgent",
                investigation_status="Completed",
                completed_at=now_utc.replace(tzinfo=None),
            )
        )
        db.commit()

    assert world.client.get("/api/v1/notifications/me").status_code == 401
    assert (
        world.client.get(
            "/api/v1/notifications/me", headers=headers("patient_a", HOSPITAL_A)
        ).status_code
        == 403
    )

    resp = world.client.get("/api/v1/notifications/me", headers=headers("doctor_a", HOSPITAL_A))
    assert resp.status_code == 200
    body = resp.json()
    assert body["hospital_id"] == HOSPITAL_A
    types = {item["notification_type"] for item in body["items"]}
    assert "NewAppointment" in types
    assert "ConsultationReminder" in types
    assert "AvailabilityDecision" in types
    assert "InvestigationResult" in types
    assert all("Chest X-Ray" not in item["title"] for item in body["items"])

    # Category filter
    inv_only = world.client.get(
        "/api/v1/notifications/me?category=Investigations",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert inv_only.status_code == 200
    assert len(inv_only.json()["items"]) == 1
    assert inv_only.json()["items"][0]["target_route"] == "/investigations"


def test_notification_queries_compile_for_mssql_without_is_1_or_is_0() -> None:
    """Verify BIT filters in notifications compile to = 1 / = 0 on MSSQL (not IS 1 / IS 0)."""
    from sqlalchemy import false, select, true
    from sqlalchemy.dialects import mssql

    from app.modules.messaging.models import ThreadMessage
    from app.modules.notification.models import HospitalAnnouncement

    ann_sql = str(
        select(HospitalAnnouncement.announcement_id)
        .where(HospitalAnnouncement.is_active == true())
        .compile(dialect=mssql.dialect())
    )
    msg_sql = str(
        select(ThreadMessage.message_id)
        .where(ThreadMessage.is_read == false())
        .compile(dialect=mssql.dialect())
    )
    assert "IS 1" not in ann_sql
    assert "= 1" in ann_sql
    assert "IS 0" not in msg_sql
    assert "= 0" in msg_sql
