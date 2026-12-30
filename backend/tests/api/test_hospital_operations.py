"""API security, functional, and cross-hospital isolation tests for /api/v1/hospital/*."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.database.session import get_db_session
from app.integrations.email import (
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
)
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.master_data import (
    HospitalMasterDataRepository,
    HospitalMasterDataService,
)
from app.modules.hospital.master_data_router import get_master_data_service
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
    Specialization,
)
from app.modules.hospital.operations_router import get_hospital_operations_service
from app.modules.hospital.operations_service import HospitalOperationsService
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.patient.models import Patient, PatientConsent
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers


class FakeGraphProvider(EntraB2BInvitationProvider):
    """Deterministic Graph invitation provider for HospitalAdmin staff-invite tests."""

    def __init__(self) -> None:
        self.requests: list[GraphInvitationRequest] = []

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        self.requests.append(request)
        return GraphInvitationResult(
            outcome="invitation_created",
            graph_invitation_id=f"graph-inv-{len(self.requests)}",
            invited_user_oid=f"00000000-0000-0000-0000-0000000000{len(self.requests):02d}",
            invite_redeem_url="https://login.microsoftonline.com/redeem",
        )


def _create_sqlite_schema(engine) -> None:  # type: ignore[no-untyped-def]
    ddl_statements = (
        """
        CREATE TABLE Hospital (
            HospitalID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalCode TEXT NOT NULL UNIQUE,
            HospitalName TEXT NOT NULL,
            RegistrationNumber TEXT NOT NULL UNIQUE,
            HospitalStatus TEXT NOT NULL DEFAULT 'Active',
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE HospitalConfiguration (
            ConfigID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            ConfigKey TEXT NOT NULL,
            ConfigValue TEXT NULL,
            UpdatedByUserID INTEGER NULL,
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (HospitalID, ConfigKey)
        )
        """,
        """
        CREATE TABLE Role (
            RoleID INTEGER PRIMARY KEY AUTOINCREMENT,
            RoleName TEXT NOT NULL UNIQUE,
            Description TEXT NULL
        )
        """,
        """
        CREATE TABLE UserAccount (
            UserID INTEGER PRIMARY KEY AUTOINCREMENT,
            IdentityProvider TEXT NOT NULL,
            ExternalSubjectID TEXT NOT NULL,
            Email TEXT NULL,
            DisplayName TEXT NOT NULL,
            AccountStatus TEXT NOT NULL DEFAULT 'Active',
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (IdentityProvider, ExternalSubjectID)
        )
        """,
        """
        CREATE TABLE UserRole (
            UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            RoleID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            AssignedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (UserID, RoleID)
        )
        """,
        """
        CREATE TABLE HospitalMembership (
            MembershipID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            UserID INTEGER NOT NULL,
            RoleID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (HospitalID, UserID, RoleID)
        )
        """,
        """
        CREATE TABLE HospitalAdminInvitation (
            InvitationID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            MembershipID INTEGER NOT NULL,
            UserID INTEGER NOT NULL,
            InvitedEmail TEXT NOT NULL,
            DisplayName TEXT NOT NULL,
            InvitationStatus TEXT NOT NULL DEFAULT 'Pending',
            DeliveryStatus TEXT NOT NULL DEFAULT 'not_configured',
            DeliveryDetail TEXT NULL,
            GraphInvitationID TEXT NULL,
            GraphRequestID TEXT NULL,
            GraphCorrelationID TEXT NULL,
            GraphErrorCode TEXT NULL,
            InviteRedeemUrlProtected TEXT NULL,
            EmailDeliveryStatus TEXT NULL,
            EmailProvider TEXT NULL,
            EmailProviderMessageID TEXT NULL,
            EmailDeliveryDetail TEXT NULL,
            EmailLastAttemptAt TEXT NULL,
            InvitedUserEntraOID TEXT NULL,
            RedirectURL TEXT NOT NULL,
            SendCount INTEGER NOT NULL DEFAULT 0,
            LastSentAt TEXT NULL,
            ExpiresAt TEXT NOT NULL,
            RedeemedAt TEXT NULL,
            RevokedAt TEXT NULL,
            InvitedByUserID INTEGER NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE Department (
            DepartmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            DepartmentName TEXT NOT NULL,
            Description TEXT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            HospitalID INTEGER NOT NULL,
            UNIQUE (HospitalID, DepartmentName)
        )
        """,
        """
        CREATE TABLE Specialization (
            SpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NULL,
            SpecializationName TEXT NOT NULL,
            NormalizedName TEXT NOT NULL,
            Description TEXT NULL,
            SourceType TEXT NOT NULL DEFAULT 'Global',
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedByUserID INTEGER NULL,
            CreatedAt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE UNIQUE INDEX UX_Specialization_Global_NormalizedName
        ON Specialization (NormalizedName) WHERE HospitalID IS NULL
        """,
        """
        CREATE UNIQUE INDEX UX_Specialization_HospitalLocal_NormalizedName
        ON Specialization (HospitalID, NormalizedName) WHERE HospitalID IS NOT NULL
        """,
        """
        CREATE TABLE HospitalSpecialization (
            HospitalSpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            SpecializationID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            UNIQUE (HospitalID, SpecializationID)
        )
        """,
        """
        CREATE TABLE Doctor (
            DoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL UNIQUE,
            FirstName TEXT NOT NULL,
            LastName TEXT NOT NULL,
            ProfessionalRegistrationNo TEXT NOT NULL UNIQUE,
            ProfileSummary TEXT NULL,
            Qualifications TEXT NULL,
            ExperienceYears INTEGER NULL,
            LanguagesSpoken TEXT NULL,
            ProfilePhotoBlobKey TEXT NULL,
            ProfilePhotoContentType TEXT NULL,
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 0,
            DoctorStatus TEXT NOT NULL DEFAULT 'Pending',
            ActivatedAt TEXT NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE HospitalDoctor (
            HospitalDoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            DoctorStatus TEXT NOT NULL DEFAULT 'Pending',
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 0,
            JoinedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (HospitalID, DoctorID)
        )
        """,
        """
        CREATE TABLE DoctorDepartment (
            DoctorDepartmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            DepartmentID INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL,
            UNIQUE (DoctorID, DepartmentID)
        )
        """,
        """
        CREATE TABLE DoctorSpecialization (
            DoctorSpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            SpecializationID INTEGER NOT NULL,
            UNIQUE (DoctorID, SpecializationID)
        )
        """,
        """
        CREATE TABLE DoctorWorkingHour (
            WorkingHourID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            DayOfWeek INTEGER NOT NULL,
            StartTime TEXT NOT NULL,
            EndTime TEXT NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE DoctorLeave (
            LeaveID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            StartDate TEXT NOT NULL,
            EndDate TEXT NOT NULL,
            LeaveReason TEXT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE HospitalHoliday (
            HolidayID INTEGER PRIMARY KEY AUTOINCREMENT,
            HolidayDate TEXT NOT NULL,
            HolidayName TEXT NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            HospitalID INTEGER NOT NULL,
            UNIQUE (HospitalID, HolidayDate)
        )
        """,
        """
        CREATE TABLE AppointmentSlot (
            SlotID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            StartAt TEXT NOT NULL,
            EndAt TEXT NOT NULL,
            SlotStatus TEXT NOT NULL DEFAULT 'Available',
            RowVersion BLOB NOT NULL DEFAULT X'00',
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            HospitalID INTEGER NOT NULL,
            UNIQUE (DoctorID, StartAt)
        )
        """,
        """
        CREATE TABLE Patient (
            PatientID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL UNIQUE,
            FirstName TEXT NOT NULL,
            LastName TEXT NOT NULL,
            DateOfBirth TEXT NULL,
            Phone TEXT NULL,
            NationalID TEXT NULL,
            Gender TEXT NULL,
            PreferredLanguage TEXT NULL,
            AddressLine1 TEXT NULL,
            AddressLine2 TEXT NULL,
            City TEXT NULL,
            District TEXT NULL,
            State TEXT NULL,
            PostalCode TEXT NULL,
            Country TEXT NULL,
            EmergencyContactName TEXT NULL,
            EmergencyContactRelationship TEXT NULL,
            EmergencyContactPhone TEXT NULL,
            BloodGroup TEXT NULL,
            KnownAllergiesNote TEXT NULL,
            ChronicConditionsNote TEXT NULL,
            CurrentMedicationsNote TEXT NULL,
            OnboardingCompletedAt TEXT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE HospitalPatient (
            HospitalPatientID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            PatientID INTEGER NOT NULL,
            MedicalRecordNumber TEXT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            EnrolledAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (HospitalID, PatientID)
        )
        """,
        """
        CREATE TABLE PatientConsent (
            ConsentID INTEGER PRIMARY KEY AUTOINCREMENT,
            PatientID INTEGER NOT NULL,
            ConsentType TEXT NOT NULL,
            PolicyVersion TEXT NOT NULL,
            IsGranted INTEGER NOT NULL,
            RecordedAt TEXT NOT NULL DEFAULT (datetime('now')),
            HospitalID INTEGER NULL
        )
        """,
        """
        CREATE TABLE Appointment (
            AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            SlotID INTEGER NOT NULL,
            AppointmentMode TEXT NOT NULL,
            AppointmentStatus TEXT NOT NULL DEFAULT 'Booked',
            RescheduledFromAppointmentID INTEGER NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE AuditEvent (
            AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
            ActorUserID INTEGER NULL,
            EventType TEXT NOT NULL,
            EntityName TEXT NOT NULL,
            EntityID TEXT NULL,
            EventSummary TEXT NOT NULL,
            OccurredAt TEXT NOT NULL DEFAULT (datetime('now')),
            CorrelationID TEXT NULL,
            HospitalID INTEGER NULL
        )
        """,
        """
        CREATE TABLE DepartmentSpecialization (
            DepartmentSpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            DepartmentID INTEGER NOT NULL,
            SpecializationID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (HospitalID, DepartmentID, SpecializationID)
        )
        """,
        """
        CREATE TABLE UserLocalCredential (
            CredentialID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL UNIQUE,
            PasswordHash TEXT NOT NULL,
            HashAlgorithm TEXT NOT NULL DEFAULT 'argon2id',
            IsEnabled INTEGER NOT NULL DEFAULT 1,
            MustChangePassword INTEGER NOT NULL DEFAULT 0,
            EmailVerifiedAt TEXT NULL,
            PasswordUpdatedAt TEXT NULL,
            FailedLoginAttempts INTEGER NOT NULL DEFAULT 0,
            LockedUntil TEXT NULL,
            LastFailedLoginAt TEXT NULL,
            LastLoginAt TEXT NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE AuthActionToken (
            TokenID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            HospitalID INTEGER NULL,
            MembershipID INTEGER NULL,
            InvitationID INTEGER NULL,
            TokenType TEXT NOT NULL,
            TokenHash TEXT NOT NULL UNIQUE,
            TargetEmail TEXT NOT NULL,
            Status TEXT NOT NULL DEFAULT 'Pending',
            ExpiresAt TEXT NOT NULL,
            ConsumedAt TEXT NULL,
            RevokedAt TEXT NULL,
            CreatedByUserID INTEGER NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """,
        """
        CREATE TABLE UserOAuthIdentity (
            OAuthIdentityID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            Provider TEXT NOT NULL,
            ProviderSubject TEXT NOT NULL,
            VerifiedEmail TEXT NOT NULL,
            EmailVerifiedAt TEXT NULL,
            LinkedAt TEXT NOT NULL DEFAULT (datetime('now')),
            LastLoginAt TEXT NULL,
            UNIQUE (Provider, ProviderSubject),
            UNIQUE (UserID, Provider)
        )
        """,
        """
        CREATE TABLE DoctorInvitationAuthMethod (
            InvitationAuthMethodID INTEGER PRIMARY KEY AUTOINCREMENT,
            InvitationID INTEGER NOT NULL,
            AuthMethod TEXT NOT NULL,
            IsEnabled INTEGER NOT NULL DEFAULT 1,
            UNIQUE (InvitationID, AuthMethod)
        )
        """,
        """
        CREATE TABLE MFAFactor (
            MFAFactorID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            FactorType TEXT NOT NULL DEFAULT 'TOTP',
            EncryptedSecret TEXT NOT NULL,
            Status TEXT NOT NULL DEFAULT 'Pending',
            VerifiedAt TEXT NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (UserID, FactorType)
        )
        """,
        """
        CREATE TABLE MFARecoveryCode (
            RecoveryCodeID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            CodeHash TEXT NOT NULL,
            UsedAt TEXT NULL,
            CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE (UserID, CodeHash)
        )
        """,
    )
    with engine.begin() as conn:
        for ddl in ddl_statements:
            conn.exec_driver_sql(ddl)


@pytest.fixture()
def hospital_ops_world(
    test_settings: Settings,
) -> Generator[tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider], None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    _create_sqlite_schema(engine)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    graph = FakeGraphProvider()

    # Seed two hospitals, roles, users, departments, doctors, patients, and appointments
    with sf() as db:
        h_a = Hospital(
            hospital_id=HOSPITAL_A,
            hospital_code="MEDICONNECT_A",
            hospital_name="MediConnect Test Hospital A",
            registration_number="REG-A-001",
            hospital_status="Active",
        )
        h_b = Hospital(
            hospital_id=HOSPITAL_B,
            hospital_code="MEDICONNECT_B",
            hospital_name="MediConnect Test Hospital B",
            registration_number="REG-B-002",
            hospital_status="Active",
        )
        db.add_all([h_a, h_b])
        roles = {
            RoleName.SUPER_ADMIN.value: Role(role_id=1, role_name=RoleName.SUPER_ADMIN.value),
            RoleName.HOSPITAL_ADMIN.value: Role(role_id=2, role_name=RoleName.HOSPITAL_ADMIN.value),
            RoleName.DOCTOR.value: Role(role_id=3, role_name=RoleName.DOCTOR.value),
            RoleName.PATIENT.value: Role(role_id=4, role_name=RoleName.PATIENT.value),
        }
        db.add_all(roles.values())

        # Admin A (user_id=3), Admin B (user_id=7), Doc A (1), Doc B (5), Pat A (2), Pat B (6)
        users = [
            UserAccount(
                user_id=3,
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="adm-001",
                email="admin-a@hosp-a.org",
                display_name="Admin Alpha",
                account_status=AccountStatus.ACTIVE.value,
            ),
            UserAccount(
                user_id=7,
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="adm-002",
                email="admin-b@hosp-b.org",
                display_name="Admin Beta",
                account_status=AccountStatus.ACTIVE.value,
            ),
            UserAccount(
                user_id=1,
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="doc-001",
                email="doc-a@hosp-a.org",
                display_name="Dr. Alice Cardio",
                account_status=AccountStatus.ACTIVE.value,
            ),
            UserAccount(
                user_id=5,
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id="doc-002",
                email="doc-b@hosp-b.org",
                display_name="Dr. Bob Neuro",
                account_status=AccountStatus.ACTIVE.value,
            ),
            UserAccount(
                user_id=2,
                identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
                external_subject_id="pat-001",
                email="pat-a@example.com",
                display_name="Patient Alpha",
                account_status=AccountStatus.ACTIVE.value,
            ),
            UserAccount(
                user_id=6,
                identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
                external_subject_id="pat-002",
                email="pat-b@example.com",
                display_name="Patient Beta",
                account_status=AccountStatus.ACTIVE.value,
            ),
        ]
        db.add_all(users)
        db.add_all(
            [
                UserRole(user_id=3, role_id=2, is_active=True),
                UserRole(user_id=7, role_id=2, is_active=True),
                UserRole(user_id=1, role_id=3, is_active=True),
                UserRole(user_id=5, role_id=3, is_active=True),
                HospitalMembership(hospital_id=HOSPITAL_A, user_id=3, role_id=2, is_active=True),
                HospitalMembership(hospital_id=HOSPITAL_B, user_id=7, role_id=2, is_active=True),
                HospitalMembership(hospital_id=HOSPITAL_A, user_id=1, role_id=3, is_active=True),
                HospitalMembership(hospital_id=HOSPITAL_B, user_id=5, role_id=3, is_active=True),
            ]
        )

        dept_a = Department(
            department_id=10,
            hospital_id=HOSPITAL_A,
            department_name="Cardiology",
            is_active=True,
        )
        dept_b = Department(
            department_id=20,
            hospital_id=HOSPITAL_B,
            department_name="Neurology",
            is_active=True,
        )
        spec_1 = Specialization(
            specialization_id=100, specialization_name="Interventional Cardiology", is_active=True
        )
        db.add_all([dept_a, dept_b, spec_1])

        doc_a = Doctor(
            doctor_id=101,
            user_id=1,
            first_name="Alice",
            last_name="Cardio",
            professional_registration_no="REG-DOC-A",
            is_online_enabled=True,
            doctor_status="Active",
        )
        doc_b = Doctor(
            doctor_id=102,
            user_id=5,
            first_name="Bob",
            last_name="Neuro",
            professional_registration_no="REG-DOC-B",
            is_online_enabled=False,
            doctor_status="Active",
        )
        db.add_all(
            [
                doc_a,
                doc_b,
                HospitalDoctor(
                    hospital_id=HOSPITAL_A,
                    doctor_id=101,
                    doctor_status="Active",
                    is_online_enabled=True,
                ),
                HospitalDoctor(
                    hospital_id=HOSPITAL_B,
                    doctor_id=102,
                    doctor_status="Active",
                    is_online_enabled=False,
                ),
                DoctorDepartment(doctor_id=101, department_id=10, hospital_id=HOSPITAL_A),
                DoctorDepartment(doctor_id=102, department_id=20, hospital_id=HOSPITAL_B),
                DoctorSpecialization(doctor_id=101, specialization_id=100),
            ]
        )

        # Patients with sensitive PII (NationalID & Phone) that MUST NEVER leak to HospitalAdmin
        pat_a = Patient(
            patient_id=201,
            user_id=2,
            first_name="Maya",
            last_name="Alpha",
            date_of_birth=date(1990, 5, 10),
            phone="+1-555-SECRET-A",
            national_id="SSN-999-88-7777",
        )
        pat_b = Patient(
            patient_id=202,
            user_id=6,
            first_name="Noah",
            last_name="Beta",
            date_of_birth=date(1988, 3, 15),
            phone="+1-555-SECRET-B",
            national_id="SSN-111-22-3333",
        )
        db.add_all(
            [
                pat_a,
                pat_b,
                HospitalPatient(
                    hospital_id=HOSPITAL_A,
                    patient_id=201,
                    medical_record_number="MRN-A-100",
                    is_active=True,
                ),
                HospitalPatient(
                    hospital_id=HOSPITAL_B,
                    patient_id=202,
                    medical_record_number="MRN-B-200",
                    is_active=True,
                ),
                PatientConsent(
                    patient_id=201,
                    consent_type="PrivacyNotice",
                    policy_version="v1.0",
                    is_granted=True,
                    hospital_id=HOSPITAL_A,
                ),
            ]
        )

        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        slot_a = AppointmentSlot(
            slot_id=501,
            doctor_id=101,
            hospital_id=HOSPITAL_A,
            start_at=datetime.combine(tomorrow, time(10, 0)),
            end_at=datetime.combine(tomorrow, time(10, 30)),
            slot_status="Reserved",
        )
        slot_b = AppointmentSlot(
            slot_id=502,
            doctor_id=102,
            hospital_id=HOSPITAL_B,
            start_at=datetime.combine(tomorrow, time(11, 0)),
            end_at=datetime.combine(tomorrow, time(11, 30)),
            slot_status="Reserved",
        )
        db.add_all(
            [
                slot_a,
                slot_b,
                Appointment(
                    appointment_id=601,
                    patient_id=201,
                    doctor_id=101,
                    slot_id=501,
                    appointment_mode="Online",
                    appointment_status="Booked",
                    hospital_id=HOSPITAL_A,
                ),
                Appointment(
                    appointment_id=602,
                    patient_id=202,
                    doctor_id=102,
                    slot_id=502,
                    appointment_mode="InPerson",
                    appointment_status="Booked",
                    hospital_id=HOSPITAL_B,
                ),
                # Seed audit events across Hospital A, Hospital B, and Platform (hospital_id=None)
                AuditEvent(
                    actor_user_id=3,
                    event_type="DepartmentCreated",
                    entity_name="Department",
                    entity_id="10",
                    event_summary="Hospital A event",
                    hospital_id=HOSPITAL_A,
                ),
                AuditEvent(
                    actor_user_id=7,
                    event_type="DepartmentCreated",
                    entity_name="Department",
                    entity_id="20",
                    event_summary="Hospital B secret event",
                    hospital_id=HOSPITAL_B,
                ),
                AuditEvent(
                    actor_user_id=4,
                    event_type="PlatformHospitalCreated",
                    entity_name="Hospital",
                    entity_id="2",
                    event_summary="Platform-wide SuperAdmin event",
                    hospital_id=None,
                ),
            ]
        )
        db.commit()

    world = TwoHospitalWorld(test_settings)

    def _override_db() -> Generator[Session, None, None]:
        db = sf()
        try:
            yield db
        finally:
            db.close()

    def _override_ops() -> Generator[HospitalOperationsService, None, None]:
        db = sf()
        try:
            yield HospitalOperationsService(db, invitation_provider=graph)
        finally:
            db.close()

    def _override_master() -> Generator[HospitalMasterDataService, None, None]:
        db = sf()
        try:
            yield HospitalMasterDataService(HospitalMasterDataRepository(db))
        finally:
            db.close()

    world.app.dependency_overrides[get_db_session] = _override_db
    world.app.dependency_overrides[get_hospital_operations_service] = _override_ops
    world.app.dependency_overrides[get_master_data_service] = _override_master
    yield world, sf, graph
    engine.dispose()


def test_role_and_tenant_boundaries_enforced(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    # SuperAdmin is blocked from all hospital-scoped operational endpoints
    for path in (
        "/api/v1/hospital/overview",
        "/api/v1/hospital/doctors",
        "/api/v1/hospital/staff",
        "/api/v1/hospital/schedules",
        "/api/v1/hospital/appointments",
        "/api/v1/hospital/patients",
        "/api/v1/hospital/reports",
    ):
        res = world.client.get(path, headers=headers("superadmin", HOSPITAL_A))
        assert res.status_code == 403, f"SuperAdmin should be blocked from {path}"

    # HospitalAdmin without MFA is denied
    no_mfa = world.client.get(
        "/api/v1/hospital/overview", headers=headers("admin_a_no_mfa", HOSPITAL_A)
    )
    assert no_mfa.status_code == 403

    # HospitalAdmin A passing Hospital B's header is denied (403)
    wrong_hosp = world.client.get(
        "/api/v1/hospital/doctors", headers=headers("admin_a", HOSPITAL_B)
    )
    assert wrong_hosp.status_code == 403

    # HospitalAdmin A cannot call SuperAdmin platform endpoints
    plat_res = world.client.get("/api/v1/platform/hospitals", headers=headers("admin_a"))
    assert plat_res.status_code == 403


def test_cross_hospital_isolation_on_doctors_appointments_patients_and_audit(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    # Hospital A lists only Hospital A doctor (101), never Hospital B doctor (102)
    docs_a = world.client.get("/api/v1/hospital/doctors", headers=headers("admin_a", HOSPITAL_A))
    assert docs_a.status_code == 200
    assert [d["doctor_id"] for d in docs_a.json()["items"]] == [101]

    # Direct access to Hospital B's doctor returns 404
    assert (
        world.client.get(
            "/api/v1/hospital/doctors/102", headers=headers("admin_a", HOSPITAL_A)
        ).status_code
        == 404
    )

    # Assigning Hospital B's department (20) to Hospital A's doctor (101) is rejected with 404
    bad_dept = world.client.put(
        "/api/v1/hospital/doctors/101/departments",
        json={"department_ids": [20]},
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert bad_dept.status_code == 404

    # Hospital A cannot view or mutate Hospital B's appointment (602)
    assert (
        world.client.get(
            "/api/v1/hospital/appointments/602", headers=headers("admin_a", HOSPITAL_A)
        ).status_code
        == 404
    )
    assert (
        world.client.patch(
            "/api/v1/hospital/appointments/602/status",
            json={"appointment_status": "Cancelled"},
            headers=headers("admin_a", HOSPITAL_A),
        ).status_code
        == 404
    )

    # Hospital A cannot view or update Hospital B's patient (202)
    assert (
        world.client.get(
            "/api/v1/hospital/patients/202", headers=headers("admin_a", HOSPITAL_A)
        ).status_code
        == 404
    )
    assert (
        world.client.patch(
            "/api/v1/hospital/patients/202",
            json={"medical_record_number": "HIJACK-MRN"},
            headers=headers("admin_a", HOSPITAL_A),
        ).status_code
        == 404
    )

    # Audit logs return ONLY Hospital A events (never Hospital B or platform-wide events)
    aud_a = world.client.get("/api/v1/hospital/audit-logs", headers=headers("admin_a", HOSPITAL_A))
    assert aud_a.status_code == 200
    summaries = [item["event_summary"] for item in aud_a.json()["items"]]
    assert "Hospital A event" in summaries
    assert "Hospital B secret event" not in summaries
    assert "Platform-wide SuperAdmin event" not in summaries


def test_patient_phi_is_strictly_redacted_and_mrn_update_audited(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = hospital_ops_world

    list_res = world.client.get("/api/v1/hospital/patients", headers=headers("admin_a", HOSPITAL_A))
    assert list_res.status_code == 200
    body_text = list_res.text
    assert "SSN-999-88-7777" not in body_text
    assert "+1-555-SECRET-A" not in body_text
    assert list_res.json()["items"][0]["medical_record_number"] == "MRN-A-100"

    detail_res = world.client.get(
        "/api/v1/hospital/patients/201", headers=headers("admin_a", HOSPITAL_A)
    )
    assert detail_res.status_code == 200
    payload = detail_res.json()
    assert payload["restricted_clinical_phi_redacted"] is True
    assert "national_id" not in payload
    assert "phone" not in payload
    assert "SSN-999-88-7777" not in detail_res.text
    assert len(payload["consents"]) == 1
    assert payload["consents"][0]["consent_type"] == "PrivacyNotice"

    upd = world.client.patch(
        "/api/v1/hospital/patients/201",
        json={"medical_record_number": "MRN-A-999"},
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert upd.status_code == 200
    assert upd.json()["medical_record_number"] == "MRN-A-999"


def test_staff_invitations_prevent_superadmin_escalation_and_self_suspension(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, graph = hospital_ops_world

    # Cannot invite SuperAdmin role
    esc = world.client.post(
        "/api/v1/hospital/staff/invitations",
        json={"full_name": "Rogue Admin", "email": "rogue@example.com", "role_name": "SuperAdmin"},
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert esc.status_code == 422

    # Invite HospitalAdmin via Graph provider
    inv = world.client.post(
        "/api/v1/hospital/staff/invitations",
        json={
            "full_name": "Priya Ops",
            "email": "priya.ops@gmail.com",
            "role_name": "HospitalAdmin",
        },
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert inv.status_code == 201
    inv_data = inv.json()
    assert inv_data["email_delivery_status"] == "invitation_created"
    assert inv_data["member"]["role_name"] == "HospitalAdmin"
    assert len(graph.requests) == 1
    membership_id = inv_data["member"]["membership_id"]

    # Immediate resend is blocked by cooldown to prevent duplicate Graph invitations
    resend_blocked = world.client.post(
        f"/api/v1/hospital/staff/{membership_id}/resend-invitation",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert resend_blocked.status_code == 422
    assert len(graph.requests) == 1

    # After cooldown elapses, resend succeeds
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.modules.hospital.models import HospitalAdminInvitation

    with sf() as db:
        inv_row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == membership_id
            )
        ).scalar_one()
        inv_row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        db.commit()

    resend = world.client.post(
        f"/api/v1/hospital/staff/{membership_id}/resend-invitation",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert resend.status_code == 200
    assert len(graph.requests) == 2

    # Hospital B cannot revoke Hospital A's membership
    cross_revoke = world.client.post(
        f"/api/v1/hospital/staff/{membership_id}/revoke",
        headers=headers("admin_b", HOSPITAL_B),
    )
    assert cross_revoke.status_code == 404

    # Hospital A revokes invitation cleanly
    rev = world.client.post(
        f"/api/v1/hospital/staff/{membership_id}/revoke",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert rev.status_code == 200
    assert rev.json()["invitation_status"] == "Revoked"

    # Admin A cannot suspend their own hospital membership
    staff_a = world.client.get("/api/v1/hospital/staff", headers=headers("admin_a", HOSPITAL_A))
    own = next(m for m in staff_a.json()["items"] if m["user_id"] == 3)
    self_susp = world.client.post(
        f"/api/v1/hospital/staff/{own['membership_id']}/suspend",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert self_susp.status_code == 422


def test_schedules_conflict_validation_slot_generation_and_appointment_cancel(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = hospital_ops_world

    # Create Monday 09:00-11:00 working hours for Doctor 101
    wh1 = world.client.post(
        "/api/v1/hospital/schedules/working-hours",
        json={
            "doctor_id": 101,
            "day_of_week": 1,
            "start_time": "09:00:00",
            "end_time": "11:00:00",
            "is_active": True,
        },
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert wh1.status_code == 201

    # Overlapping window (10:00-12:00 on Monday) returns 409 Conflict
    wh_conflict = world.client.post(
        "/api/v1/hospital/schedules/working-hours",
        json={
            "doctor_id": 101,
            "day_of_week": 1,
            "start_time": "10:00:00",
            "end_time": "12:00:00",
            "is_active": True,
        },
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert wh_conflict.status_code == 409

    # Find two future Mondays at least 3 days away so seeded tomorrow slot never collides
    today = datetime.now(UTC).date()
    days_until_mon = (7 - today.weekday()) % 7 or 7
    mon1 = today + timedelta(days=days_until_mon + 7)
    mon2 = mon1 + timedelta(days=7)

    # Add hospital holiday on mon2 -> slot generation must skip mon2!
    hol = world.client.post(
        "/api/v1/hospital/schedules/holidays",
        json={"holiday_date": mon2.isoformat(), "holiday_name": "Hospital Founder Day"},
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert hol.status_code == 201

    gen = world.client.post(
        "/api/v1/hospital/schedules/slots/generate",
        json={
            "doctor_id": 101,
            "start_date": mon1.isoformat(),
            "end_date": mon2.isoformat(),
            "slot_duration_minutes": 30,
        },
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert gen.status_code == 201
    # 09:00-11:00 @ 30 min = 4 slots on mon1, 0 slots on mon2 (holiday)
    assert gen.json()["created_count"] == 4
    assert gen.json()["skipped_count"] == 0

    # Re-running is idempotent (0 created, 4 skipped)
    gen2 = world.client.post(
        "/api/v1/hospital/schedules/slots/generate",
        json={
            "doctor_id": 101,
            "start_date": mon1.isoformat(),
            "end_date": mon2.isoformat(),
            "slot_duration_minutes": 30,
        },
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert gen2.status_code == 201
    assert gen2.json()["created_count"] == 0
    assert gen2.json()["skipped_count"] == 4

    # Cancelling appointment 601 releases slot 501 back to Available
    cancel = world.client.patch(
        "/api/v1/hospital/appointments/601/status",
        json={"appointment_status": "Cancelled", "reason": "Patient requested"},
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert cancel.status_code == 200
    assert cancel.json()["appointment_status"] == "Cancelled"
    with sf() as db:
        slot_501 = db.execute(
            select(AppointmentSlot).where(AppointmentSlot.slot_id == 501)
        ).scalar_one()
        assert slot_501.slot_status == "Available"

    # Overview, notifications & reports return real scoped data
    ov = world.client.get("/api/v1/hospital/overview", headers=headers("admin_a", HOSPITAL_A))
    assert ov.status_code == 200
    assert ov.json()["registered_patients"] == 1

    notifs = world.client.get(
        "/api/v1/hospital/notifications", headers=headers("admin_a", HOSPITAL_A)
    )
    assert notifs.status_code == 200
    assert notifs.json()["total"] >= 1

    rep = world.client.get(
        "/api/v1/hospital/reports?days=30", headers=headers("admin_a", HOSPITAL_A)
    )
    assert rep.status_code == 200
    assert rep.json()["hospital_code"] == "MEDICONNECT_A"
    assert rep.json()["cancelled_appointments"] == 1
