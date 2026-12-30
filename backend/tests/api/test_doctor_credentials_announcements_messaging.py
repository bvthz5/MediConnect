"""API security & persistence tests for Credentials, Announcements, and Messaging."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.appointment.models import Appointment
from app.modules.audit.models import PatientRecordAccessLog
from app.modules.documents.models import DoctorCredentialDocument
from app.modules.messaging.models import ThreadMessage
from app.modules.scheduling.models import AppointmentSlot
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world


@pytest.fixture(autouse=True)
def _ensure_new_tables(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    _world, sf, _graph = hospital_ops_world
    with sf() as db:
        for ddl in (
            """
            CREATE TABLE IF NOT EXISTS DoctorCredentialDocument (
                CredentialDocumentID INTEGER PRIMARY KEY AUTOINCREMENT,
                DoctorID INTEGER NOT NULL,
                HospitalID INTEGER NOT NULL,
                DocumentCategory VARCHAR(40) NOT NULL,
                Title VARCHAR(160) NOT NULL,
                OriginalFileName VARCHAR(260) NOT NULL,
                BlobObjectKey VARCHAR(512) NOT NULL,
                ContentType VARCHAR(100) NOT NULL,
                VerificationStatus VARCHAR(20) NOT NULL DEFAULT 'Pending',
                UploadedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ReviewedAt DATETIME NULL,
                ReviewerNotes VARCHAR(500) NULL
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
            """,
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
                ReadAt DATETIME NULL,
                HospitalID INTEGER NOT NULL
            )
            """,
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


def test_doctor_credential_documents_upload_download_and_verified_protection(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Upload Pending credential document
    upload_res = world.client.post(
        "/api/v1/documents/me/credentials",
        headers=headers("doctor_a", HOSPITAL_A),
        data={"document_category": "MedicalRegistration", "title": "State Medical License"},
        files={"file": ("license.pdf", b"%PDF-1.4 sample credential", "application/pdf")},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["credential_document_id"]
    assert upload_res.json()["verification_status"] == "Pending"
    assert "blob_object_key" not in upload_res.json()

    # Download works for owner, blocked for cross-hospital
    dl_res = world.client.get(
        f"/api/v1/documents/me/credentials/{doc_id}/download",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert dl_res.status_code == 200
    assert dl_res.content.startswith(b"%PDF-1.4")
    assert (
        world.client.get(
            f"/api/v1/documents/me/credentials/{doc_id}/download",
            headers=headers("doctor_b", HOSPITAL_B),
        ).status_code
        == 404
    )

    # Mark Verified -> doctor cannot delete it (409 Conflict)
    with sf() as db:
        row = db.get(DoctorCredentialDocument, doc_id)
        assert row is not None
        row.verification_status = "Verified"
        db.commit()

    del_verified = world.client.delete(
        f"/api/v1/documents/me/credentials/{doc_id}",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert del_verified.status_code == 409


def test_hospital_announcements_publish_and_doctor_retrieval(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    # Doctor cannot publish announcement
    assert (
        world.client.post(
            "/api/v1/notifications/hospital-announcements",
            headers=headers("doctor_a", HOSPITAL_A),
            json={"title": "Unauthorized", "body": "Nope"},
        ).status_code
        == 403
    )

    # HospitalAdmin A publishes announcement
    pub_a = world.client.post(
        "/api/v1/notifications/hospital-announcements",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "title": "MRI Maintenance Window",
            "body": "MRI Suite 2 offline Sunday 02:00-06:00.",
            "target_audience": "Doctors",
            "priority": "Important",
        },
    )
    assert pub_a.status_code == 201

    # HospitalAdmin B publishes announcement in Hospital B
    pub_b = world.client.post(
        "/api/v1/notifications/hospital-announcements",
        headers=headers("admin_b", HOSPITAL_B),
        json={"title": "Hospital B Only", "body": "Isolated"},
    )
    assert pub_b.status_code == 201

    doc_ann = world.client.get(
        "/api/v1/notifications/me/announcements",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert doc_ann.status_code == 200
    titles = [a["title"] for a in doc_ann.json()["items"]]
    assert "MRI Maintenance Window" in titles
    assert "Hospital B Only" not in titles


def test_secure_messaging_entitlement_read_receipts_and_audit(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Patient 202 has no relationship with Doctor 101 -> 403
    unauth = world.client.post(
        "/api/v1/messaging/me/threads",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"patient_id": 202, "subject": "Follow-up", "initial_message": "Hello"},
    )
    assert unauth.status_code == 403

    # Create appointment entitlement between Doctor 101 and Patient 201
    with sf() as db:
        slot = AppointmentSlot(
            hospital_id=HOSPITAL_A,
            doctor_id=101,
            start_at=datetime(2027, 5, 1, 9, 0),
            end_at=datetime(2027, 5, 1, 9, 30),
            slot_status="Reserved",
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
        db.commit()

    create_res = world.client.post(
        "/api/v1/messaging/me/threads",
        headers=headers("doctor_a", HOSPITAL_A),
        json={
            "patient_id": 201,
            "subject": "Lab Follow-Up",
            "initial_message": "Your blood pressure looks stable.",
        },
    )
    assert create_res.status_code == 201
    thread_id = create_res.json()["thread_id"]

    # Simulate incoming unread patient reply
    with sf() as db:
        db.add(
            ThreadMessage(
                thread_id=thread_id,
                sender_user_id=201,
                sender_role="Patient",
                body="Thank you, Doctor!",
                is_read=False,
            )
        )
        db.commit()

    # Notification center surfaces unread patient message
    notifs = world.client.get(
        "/api/v1/notifications/me",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert notifs.status_code == 200
    assert any(n["notification_type"] == "SecureMessage" for n in notifs.json()["items"])

    # Viewing thread marks patient message read and writes PatientRecordAccessLog
    detail = world.client.get(
        f"/api/v1/messaging/me/threads/{thread_id}",
        headers=headers("doctor_a", HOSPITAL_A),
    )
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2

    reply = world.client.post(
        f"/api/v1/messaging/me/threads/{thread_id}/messages",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"body": "Please continue current medication."},
    )
    assert reply.status_code == 201

    with sf() as db:
        logs = (
            db.execute(
                select(PatientRecordAccessLog).where(
                    PatientRecordAccessLog.resource_type == "ThreadMessage",
                    PatientRecordAccessLog.resource_id == str(thread_id),
                )
            )
            .scalars()
            .all()
        )
        assert len(logs) >= 1
