"""API, ownership, concurrency, and clinical release tests for Patient Portal M3.18-M3.20."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.local_jwt import issue_patient_local_access_token
from app.database.session import get_db_session
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import SqlIdentityRepository


def _create_clinical_sqlite_schema(sf: sessionmaker[Session]) -> None:
    ddls = (
        """
        CREATE TABLE UserAccount (
            UserID INTEGER PRIMARY KEY AUTOINCREMENT,
            IdentityProvider VARCHAR(30) NOT NULL,
            ExternalSubjectID VARCHAR(200) NOT NULL,
            Email VARCHAR(254) NULL,
            DisplayName VARCHAR(150) NOT NULL,
            AccountStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Role (
            RoleID INTEGER PRIMARY KEY AUTOINCREMENT,
            RoleName VARCHAR(40) NOT NULL UNIQUE,
            Description VARCHAR(250) NULL
        )
        """,
        """
        CREATE TABLE UserRole (
            UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            RoleID INTEGER NOT NULL,
            AssignedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            IsActive INTEGER NOT NULL DEFAULT 1
        )
        """,
        """
        CREATE TABLE UserLocalCredential (
            CredentialID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL UNIQUE,
            PasswordHash VARCHAR(500) NOT NULL,
            HashAlgorithm VARCHAR(40) NOT NULL DEFAULT 'argon2id',
            IsEnabled INTEGER NOT NULL DEFAULT 1,
            MustChangePassword INTEGER NOT NULL DEFAULT 0,
            EmailVerifiedAt DATETIME NULL,
            PasswordUpdatedAt DATETIME NULL,
            FailedLoginAttempts INTEGER NOT NULL DEFAULT 0,
            LockedUntil DATETIME NULL,
            LastFailedLoginAt DATETIME NULL,
            LastLoginAt DATETIME NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Patient (
            PatientID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL UNIQUE,
            FirstName VARCHAR(100) NOT NULL,
            LastName VARCHAR(100) NOT NULL,
            DateOfBirth DATE NULL,
            Phone VARCHAR(20) NULL,
            NationalID VARCHAR(30) NULL,
            Gender VARCHAR(30) NULL,
            PreferredLanguage VARCHAR(40) NULL,
            AddressLine1 VARCHAR(250) NULL,
            AddressLine2 VARCHAR(250) NULL,
            City VARCHAR(100) NULL,
            District VARCHAR(100) NULL,
            State VARCHAR(100) NULL,
            PostalCode VARCHAR(20) NULL,
            Country VARCHAR(100) NULL,
            EmergencyContactName VARCHAR(150) NULL,
            EmergencyContactRelationship VARCHAR(60) NULL,
            EmergencyContactPhone VARCHAR(20) NULL,
            BloodGroup VARCHAR(10) NULL,
            KnownAllergiesNote VARCHAR(1000) NULL,
            ChronicConditionsNote VARCHAR(1000) NULL,
            CurrentMedicationsNote VARCHAR(1000) NULL,
            OnboardingCompletedAt DATETIME NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Doctor (
            DoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL UNIQUE,
            FirstName VARCHAR(100) NOT NULL,
            LastName VARCHAR(100) NOT NULL,
            ProfessionalRegistrationNo VARCHAR(80) NOT NULL UNIQUE,
            ProfileSummary VARCHAR(1000) NULL,
            Qualifications VARCHAR(500) NULL,
            ExperienceYears INTEGER NULL,
            LanguagesSpoken VARCHAR(300) NULL,
            ProfilePhotoBlobKey VARCHAR(512) NULL,
            ProfilePhotoContentType VARCHAR(100) NULL,
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 1,
            DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
            ActivatedAt DATETIME NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Hospital (
            HospitalID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalCode VARCHAR(40) NOT NULL UNIQUE,
            HospitalName VARCHAR(150) NOT NULL,
            RegistrationNumber VARCHAR(80) NOT NULL UNIQUE,
            HospitalStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE HospitalConfiguration (
            ConfigID INTEGER PRIMARY KEY AUTOINCREMENT,
            ConfigKey VARCHAR(100) NOT NULL,
            ConfigValue VARCHAR(500) NOT NULL,
            Description VARCHAR(250) NULL,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE HospitalMembership (
            MembershipID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            UserID INTEGER NOT NULL,
            RoleID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE HospitalPatient (
            HospitalPatientID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            PatientID INTEGER NOT NULL,
            MedicalRecordNumber VARCHAR(60) NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            EnrolledAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE HospitalDoctor (
            HospitalDoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 1,
            JoinedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE AppointmentSlot (
            SlotID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            StartAt DATETIME NOT NULL,
            EndAt DATETIME NOT NULL,
            SlotStatus VARCHAR(20) NOT NULL DEFAULT 'Available',
            RowVersion BLOB NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE Appointment (
            AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            SlotID INTEGER NOT NULL,
            AppointmentMode VARCHAR(20) NOT NULL,
            AppointmentStatus VARCHAR(20) NOT NULL DEFAULT 'Booked',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE Consultation (
            ConsultationID INTEGER PRIMARY KEY AUTOINCREMENT,
            AppointmentID INTEGER NOT NULL UNIQUE,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            StartedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CompletedAt DATETIME NULL,
            ConsultationStatus VARCHAR(20) NOT NULL DEFAULT 'Open',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE ConsultationNote (
            NoteID INTEGER PRIMARY KEY AUTOINCREMENT,
            ConsultationID INTEGER NOT NULL,
            AuthorDoctorID INTEGER NOT NULL,
            NoteText TEXT NOT NULL,
            VersionNo INTEGER NOT NULL,
            NoteStatus VARCHAR(20) NOT NULL DEFAULT 'Finalized',
            AmendedFromNoteID INTEGER NULL,
            AmendmentReason VARCHAR(500) NULL,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE Prescription (
            PrescriptionID INTEGER PRIMARY KEY AUTOINCREMENT,
            PrescriptionNumber VARCHAR(30) NOT NULL UNIQUE,
            ConsultationID INTEGER NOT NULL,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            PrescribedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PrescriptionStatus VARCHAR(20) NOT NULL DEFAULT 'Issued',
            SupersedesPrescriptionID INTEGER NULL,
            PdfBlobKey VARCHAR(512) NULL,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE PrescriptionItem (
            PrescriptionItemID INTEGER PRIMARY KEY AUTOINCREMENT,
            PrescriptionID INTEGER NOT NULL,
            MedicationName VARCHAR(200) NOT NULL,
            Dosage VARCHAR(100) NOT NULL,
            Frequency VARCHAR(100) NOT NULL,
            Duration VARCHAR(100) NULL,
            Instructions VARCHAR(500) NULL,
            DisplayOrder INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE Notification (
            NotificationID INTEGER PRIMARY KEY AUTOINCREMENT,
            RecipientUserID INTEGER NOT NULL,
            AppointmentID INTEGER NULL,
            NotificationType VARCHAR(40) NOT NULL,
            Channel VARCHAR(20) NOT NULL,
            ScheduledAt DATETIME NOT NULL,
            NotificationStatus VARCHAR(20) NOT NULL DEFAULT 'Sent',
            ReadAt DATETIME NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE AuditEvent (
            AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NULL,
            ActorUserID INTEGER NULL,
            EventType VARCHAR(60) NOT NULL,
            EntityName VARCHAR(128) NOT NULL,
            EntityID VARCHAR(80) NULL,
            EventSummary VARCHAR(500) NOT NULL,
            CorrelationID VARCHAR(36) NULL,
            OccurredAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE PatientRecordAccessLog (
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
    )
    with sf() as db:
        for ddl in ddls:
            db.execute(text(ddl))

        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (4, 'Patient')"))
        db.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                "VALUES "
                "(10, 'EntraExternalID', 'pat-sub-10', 'pat10@example.invalid', 'Pat A', 'Active'),"
                "(11, 'EntraExternalID', 'pat-sub-11', 'pat11@example.invalid', 'Pat B', 'Active'),"
                "(20, 'EntraID', 'doc-sub-20', 'doc20@example.invalid', 'Dr. Nair', 'Active')"
            )
        )
        db.execute(
            text(
                "INSERT INTO UserRole (UserID, RoleID, IsActive) VALUES (10, 4, 1), (11, 4, 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO UserLocalCredential "
                "(UserID, PasswordHash, HashAlgorithm, IsEnabled, MustChangePassword, "
                "EmailVerifiedAt) VALUES "
                "(10, 'unused', 'argon2id', 1, 0, CURRENT_TIMESTAMP),"
                "(11, 'unused', 'argon2id', 1, 0, CURRENT_TIMESTAMP)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Patient "
                "(PatientID, UserID, FirstName, LastName, OnboardingCompletedAt, IsActive) "
                "VALUES (100, 10, 'Pat', 'A', CURRENT_TIMESTAMP, 1), "
                "(101, 11, 'Pat', 'B', CURRENT_TIMESTAMP, 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Hospital "
                "(HospitalID, HospitalCode, HospitalName, RegistrationNumber, HospitalStatus) "
                "VALUES (1, 'CODE-01', 'Alpha Care Hospital', 'REG-001', 'Active')"
            )
        )
        db.execute(
            text(
                "INSERT INTO Doctor "
                "(DoctorID, UserID, FirstName, LastName, ProfessionalRegistrationNo, "
                "Qualifications, IsOnlineEnabled, DoctorStatus) "
                "VALUES (200, 20, 'Meera', 'Nair', 'REG-200', 'MD Cardiology', 1, 'Active')"
            )
        )
        db.execute(
            text(
                "INSERT INTO HospitalDoctor (HospitalID, DoctorID, DoctorStatus, IsOnlineEnabled) "
                "VALUES (1, 200, 'Active', 1)"
            )
        )

        future_start = (datetime.now(UTC) + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
        future_end = (datetime.now(UTC) + timedelta(days=2, minutes=30)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        past_start = (datetime.now(UTC) - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
        past_end = (datetime.now(UTC) - timedelta(days=5) + timedelta(minutes=30)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        db.execute(
            text(
                "INSERT INTO AppointmentSlot "
                "(SlotID, DoctorID, StartAt, EndAt, SlotStatus, HospitalID) "
                "VALUES (501, 200, :fs, :fe, 'Available', 1), "
                "(502, 200, :ps, :pe, 'Reserved', 1)"
            ),
            {"fs": future_start, "fe": future_end, "ps": past_start, "pe": past_end},
        )
        db.execute(
            text(
                "INSERT INTO Appointment "
                "(AppointmentID, PatientID, DoctorID, SlotID, AppointmentMode, "
                "AppointmentStatus, HospitalID) "
                "VALUES (601, 100, 200, 502, 'InPerson', 'Completed', 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Consultation "
                "(ConsultationID, AppointmentID, PatientID, DoctorID, "
                "ConsultationStatus, HospitalID) "
                "VALUES (701, 601, 100, 200, 'Completed', 1)"
            )
        )
        # Note 801 Finalized (visible), Note 802 Draft (MUST BE HIDDEN)
        db.execute(
            text(
                "INSERT INTO ConsultationNote "
                "(NoteID, ConsultationID, AuthorDoctorID, NoteText, VersionNo, "
                "NoteStatus, HospitalID) VALUES "
                "(801, 701, 200, 'Finalized clinical summary.', 1, 'Finalized', 1),"
                "(802, 701, 200, 'Internal draft note.', 2, 'Draft', 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Prescription "
                "(PrescriptionID, PrescriptionNumber, ConsultationID, PatientID, DoctorID, "
                "PrescriptionStatus, HospitalID) VALUES "
                "(901, 'RX-2026-001', 701, 100, 200, 'Issued', 1),"
                "(902, 'RX-2026-002', 701, 100, 200, 'Withdrawn', 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO PrescriptionItem "
                "(PrescriptionItemID, PrescriptionID, MedicationName, Dosage, Frequency, "
                "Duration, Instructions, DisplayOrder, HospitalID) VALUES "
                "(1001, 901, 'Atorvastatin', '10 mg', 'Once nightly', "
                "'30 days', 'After dinner', 1, 1)"
            )
        )
        db.commit()


@pytest.fixture
def clinical_env() -> Generator[tuple[TestClient, Settings], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _create_clinical_sqlite_schema(sf)

    settings = Settings(
        environment="local",
        auth_mode="entra",
        local_password_auth_enabled=True,
        local_jwt_signing_key="test-clinical-jwt-signing-key-32-chars",
    )
    application = create_app(settings=settings)

    def _override_db() -> Generator[Session, None, None]:
        db = sf()
        try:
            yield db
        finally:
            db.close()

    def _override_identity_repo() -> Generator[SqlIdentityRepository, None, None]:
        db = sf()
        try:
            yield SqlIdentityRepository(session=db)
        finally:
            db.close()

    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_db_session] = _override_db
    application.dependency_overrides[get_identity_repository] = _override_identity_repo

    with TestClient(application) as client:
        yield client, settings


def test_patient_booking_concurrency_cancel_and_isolation(
    clinical_env: tuple[TestClient, Settings],
) -> None:
    client, settings = clinical_env
    tok_a, _ = issue_patient_local_access_token(
        settings, user_id=10, email="pat10@example.invalid", display_name="Pat A"
    )
    tok_b, _ = issue_patient_local_access_token(
        settings, user_id=11, email="pat11@example.invalid", display_name="Pat B"
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # 1. Discover available slots
    slots_resp = client.get(
        "/api/v1/patients/doctors/200/slots",
        params={"hospital_id": 1},
        headers=headers_a,
    )
    assert slots_resp.status_code == 200
    assert [s["slot_id"] for s in slots_resp.json()["items"]] == [501]

    # 2. Patient A books slot 501
    book_resp = client.post(
        "/api/v1/patients/me/appointments",
        json={
            "hospital_id": 1,
            "doctor_id": 200,
            "slot_id": 501,
            "appointment_mode": "Online",
        },
        headers=headers_a,
    )
    assert book_resp.status_code == 201
    appt_id = book_resp.json()["appointment_id"]

    # 3. Patient B trying to book the same slot gets 409 Conflict
    conflict_resp = client.post(
        "/api/v1/patients/me/appointments",
        json={
            "hospital_id": 1,
            "doctor_id": 200,
            "slot_id": 501,
            "appointment_mode": "InPerson",
        },
        headers=headers_b,
    )
    assert conflict_resp.status_code == 409

    # 4. Patient B cannot view or cancel Patient A's appointment
    assert (
        client.get(f"/api/v1/patients/me/appointments/{appt_id}", headers=headers_b).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/patients/me/appointments/{appt_id}/cancel",
            json={},
            headers=headers_b,
        ).status_code
        == 404
    )

    # 5. Patient A cancels -> slot 501 is Available again
    cancel_resp = client.post(
        f"/api/v1/patients/me/appointments/{appt_id}/cancel",
        json={"reason": "Schedule conflict"},
        headers=headers_a,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["appointment_status"] == "Cancelled"

    slots_after = client.get(
        "/api/v1/patients/doctors/200/slots",
        params={"hospital_id": 1},
        headers=headers_a,
    )
    assert [s["slot_id"] for s in slots_after.json()["items"]] == [501]

    # 6. Notifications were created for Confirmation + Cancellation
    notif_resp = client.get("/api/v1/patients/me/notifications", headers=headers_a)
    assert notif_resp.status_code == 200
    types = {n["notification_type"] for n in notif_resp.json()["items"]}
    assert {"Confirmation", "Cancellation"}.issubset(types)


def test_patient_medical_records_and_prescriptions_release_and_isolation(
    clinical_env: tuple[TestClient, Settings],
) -> None:
    client, settings = clinical_env
    tok_a, _ = issue_patient_local_access_token(
        settings, user_id=10, email="pat10@example.invalid", display_name="Pat A"
    )
    tok_b, _ = issue_patient_local_access_token(
        settings, user_id=11, email="pat11@example.invalid", display_name="Pat B"
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # Medical records: Finalized note visible, Draft note hidden
    rec_detail = client.get("/api/v1/patients/me/medical-records/701", headers=headers_a)
    assert rec_detail.status_code == 200
    notes = rec_detail.json()["notes"]
    assert len(notes) == 1
    assert notes[0]["note_text"] == "Finalized clinical summary."

    # Cross-patient isolation
    assert (
        client.get("/api/v1/patients/me/medical-records/701", headers=headers_b).status_code
        == 404
    )

    # Prescriptions: Issued visible, Withdrawn hidden, PDF download works
    rx_list = client.get("/api/v1/patients/me/prescriptions", headers=headers_a)
    assert rx_list.status_code == 200
    assert [r["prescription_number"] for r in rx_list.json()["items"]] == ["RX-2026-001"]

    pdf_resp = client.get("/api/v1/patients/me/prescriptions/901/pdf", headers=headers_a)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-1.4")

    assert (
        client.get("/api/v1/patients/me/prescriptions/901/pdf", headers=headers_b).status_code
        == 404
    )
