"""API & security tests for Patient Portal Phase 1 auth, onboarding, dashboard & isolation."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.patient_auth_router import get_patient_auth_service
from app.modules.identity.patient_auth_service import PatientAuthService
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.notifications.email_provider import (
    EmailDeliveryStatusResult,
    EmailPayload,
    EmailProviderVerification,
    EmailSendResult,
)
from app.modules.notifications.email_service import MediConnectEmailService


@dataclass
class CapturingEmailProvider:
    provider_name: str = "capturing-test"
    sent: list[EmailPayload] = field(default_factory=list)

    def verify_provider(self) -> EmailProviderVerification:
        return EmailProviderVerification(
            provider=self.provider_name,
            configured=True,
            sender_name="MediConnect Test",
            sender_address="noreply@mediconnect-test.local",
            connection_status="connected",
            detail="Capturing test provider",
        )

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        self.sent.append(payload)
        return EmailSendResult(
            accepted=True,
            provider=self.provider_name,
            status="sent",
            message_id=f"msg-{len(self.sent)}",
        )

    def send_html_email(
        self,
        *,
        recipient_email: str,
        recipient_name: str | None = None,
        subject: str,
        html_body: str,
        plain_body: str,
        idempotency_key: str | None = None,
    ) -> EmailSendResult:
        return self.send_email(
            EmailPayload(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                plain_body=plain_body,
                html_body=html_body,
                idempotency_key=idempotency_key,
            )
        )

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult:
        return EmailDeliveryStatusResult(
            provider=self.provider_name,
            message_id=message_id,
            supported=True,
            status="Delivered",
        )


def _create_sqlite_schema(sf: sessionmaker[Session]) -> None:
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
        CREATE TABLE UserOAuthIdentity (
            OAuthIdentityID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            Provider VARCHAR(30) NOT NULL,
            ProviderSubject VARCHAR(200) NOT NULL,
            VerifiedEmail VARCHAR(254) NOT NULL,
            EmailVerifiedAt DATETIME NULL,
            LinkedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            LastLoginAt DATETIME NULL
        )
        """,
        """
        CREATE TABLE AuthActionToken (
            TokenID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            HospitalID INTEGER NULL,
            MembershipID INTEGER NULL,
            InvitationID INTEGER NULL,
            TokenType VARCHAR(40) NOT NULL,
            TokenHash VARCHAR(128) NOT NULL UNIQUE,
            TargetEmail VARCHAR(254) NOT NULL,
            Status VARCHAR(20) NOT NULL DEFAULT 'Pending',
            ExpiresAt DATETIME NOT NULL,
            ConsumedAt DATETIME NULL,
            RevokedAt DATETIME NULL,
            CreatedByUserID INTEGER NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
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
        CREATE TABLE PatientConsent (
            ConsentID INTEGER PRIMARY KEY AUTOINCREMENT,
            PatientID INTEGER NOT NULL,
            ConsentType VARCHAR(40) NOT NULL,
            PolicyVersion VARCHAR(30) NOT NULL,
            IsGranted INTEGER NOT NULL,
            RecordedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            HospitalID INTEGER NULL
        )
        """,
        """
        CREATE TABLE AuditEvent (
            AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NULL,
            ActorUserID INTEGER NULL,
            EventType VARCHAR(60) NOT NULL,
            EntityName VARCHAR(80) NOT NULL,
            EntityID VARCHAR(80) NOT NULL,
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
            ResourceType VARCHAR(40) NOT NULL,
            ResourceID VARCHAR(80) NOT NULL,
            AccessAction VARCHAR(30) NOT NULL,
            SourceIPAddress VARCHAR(45) NOT NULL,
            HospitalID INTEGER NULL,
            AccessedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Hospital (
            HospitalID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalCode VARCHAR(40) NOT NULL,
            HospitalName VARCHAR(150) NOT NULL,
            RegistrationNumber VARCHAR(80) NULL,
            HospitalStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
            TimeZone VARCHAR(60) NOT NULL DEFAULT 'Asia/Kolkata',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE HospitalMembership (
            MembershipID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            UserID INTEGER NOT NULL,
            RoleID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            AssignedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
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
        CREATE TABLE Doctor (
            DoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
            UserID INTEGER NOT NULL,
            FirstName VARCHAR(100) NOT NULL,
            LastName VARCHAR(100) NOT NULL,
            ProfessionalRegistrationNo VARCHAR(80) NOT NULL,
            ProfileSummary VARCHAR(1000) NULL,
            Qualifications VARCHAR(500) NULL,
            ExperienceYears INTEGER NULL,
            LanguagesSpoken VARCHAR(300) NULL,
            ProfilePhotoBlobKey VARCHAR(512) NULL,
            ProfilePhotoContentType VARCHAR(100) NULL,
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 0,
            DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
            ActivatedAt DATETIME NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE AppointmentSlot (
            SlotID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            SlotDate DATE NOT NULL,
            StartAt DATETIME NOT NULL,
            EndAt DATETIME NOT NULL,
            SlotStatus VARCHAR(20) NOT NULL DEFAULT 'Available',
            RowVersion BLOB NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Appointment (
            AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            SlotID INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL,
            AppointmentMode VARCHAR(20) NOT NULL,
            AppointmentStatus VARCHAR(20) NOT NULL DEFAULT 'Booked',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Consultation (
            ConsultationID INTEGER PRIMARY KEY AUTOINCREMENT,
            AppointmentID INTEGER NOT NULL,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL,
            StartedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CompletedAt DATETIME NULL,
            ConsultationStatus VARCHAR(20) NOT NULL DEFAULT 'Open',
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Prescription (
            PrescriptionID INTEGER PRIMARY KEY AUTOINCREMENT,
            ConsultationID INTEGER NOT NULL,
            PatientID INTEGER NOT NULL,
            DoctorID INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL,
            PrescriptionNumber VARCHAR(60) NOT NULL,
            PrescriptionStatus VARCHAR(20) NOT NULL DEFAULT 'Issued',
            PrescribedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE MedicalDocument (
            MedicalDocumentID INTEGER PRIMARY KEY AUTOINCREMENT,
            PatientID INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL,
            UploadedByUserID INTEGER NOT NULL,
            DocumentType VARCHAR(40) NOT NULL,
            OriginalFileName VARCHAR(255) NOT NULL,
            ContentType VARCHAR(120) NOT NULL,
            UploadedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE Notification (
            NotificationID INTEGER PRIMARY KEY AUTOINCREMENT,
            RecipientUserID INTEGER NOT NULL,
            AppointmentID INTEGER NULL,
            HospitalID INTEGER NOT NULL,
            NotificationType VARCHAR(40) NOT NULL,
            Channel VARCHAR(20) NOT NULL,
            ScheduledAt DATETIME NOT NULL,
            NotificationStatus VARCHAR(20) NOT NULL DEFAULT 'Sent',
            ReadAt DATETIME NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
    )
    with sf() as db:
        for ddl in ddls:
            db.execute(text(ddl))
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (4, 'Patient')"))
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (3, 'Doctor')"))
        db.commit()


def _extract_token_from_email(email_payload: EmailPayload) -> str:
    marker = "token="
    idx = email_payload.plain_body.find(marker)
    assert idx != -1
    rest = email_payload.plain_body[idx + len(marker) :]
    return rest.split()[0].strip()


@pytest.fixture
def patient_portal_env() -> Generator[
    tuple[TestClient, sessionmaker[Session], CapturingEmailProvider, Settings], None, None
]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _create_sqlite_schema(sf)

    email_provider = CapturingEmailProvider()
    settings = Settings(
        environment="local",
        auth_mode="entra",
        local_password_auth_enabled=True,
        patient_registration_enabled=True,
        patient_email_verification_required=True,
        patient_email_resend_cooldown_seconds=60,
        patient_onboarding_required=True,
        patient_portal_base_url="http://localhost:5173",
        local_jwt_signing_key="test-patient-jwt-signing-key-32-chars-minimum",
        google_client_id="test-google-client-id",
        google_client_secret="test-google-secret",
        google_patient_redirect_uri="http://localhost:5173/auth/google/callback",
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

    def _override_patient_auth_service() -> Generator[PatientAuthService, None, None]:
        db = sf()
        try:
            yield PatientAuthService(
                session=db,
                settings=settings,
                email_service=MediConnectEmailService(settings=settings, provider=email_provider),
            )
        finally:
            db.close()

    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_db_session] = _override_db
    application.dependency_overrides[get_identity_repository] = _override_identity_repo
    application.dependency_overrides[get_patient_auth_service] = _override_patient_auth_service

    with TestClient(application) as client:
        yield client, sf, email_provider, settings


def test_patient_register_verify_login_onboarding_and_dashboard_lifecycle(
    patient_portal_env: tuple[TestClient, sessionmaker[Session], CapturingEmailProvider, Settings],
) -> None:
    client, _sf, email_provider, _settings = patient_portal_env

    # 1. Register a new patient
    reg_resp = client.post(
        "/api/v1/auth/patient/register",
        json={
            "full_name": "Asha Nair",
            "email": "Asha.Nair@Example.com",
            "password": "StrongPassword!2026",
            "confirm_password": "StrongPassword!2026",
            "privacy_consent": True,
            "terms_consent": True,
        },
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["next_step"] == "email_verification"
    assert len(email_provider.sent) == 1
    verify_token = _extract_token_from_email(email_provider.sent[0])

    # 2. Duplicate registration returns generic safe message without leaking existence
    dup_resp = client.post(
        "/api/v1/auth/patient/register",
        json={
            "full_name": "Asha Nair",
            "email": "asha.nair@example.com",
            "password": "StrongPassword!2026",
            "confirm_password": "StrongPassword!2026",
            "privacy_consent": True,
            "terms_consent": True,
        },
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["message"] == reg_resp.json()["message"]
    assert len(email_provider.sent) == 1

    # 3. Unverified login is blocked
    unverified_login = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "asha.nair@example.com", "password": "StrongPassword!2026"},
    )
    assert unverified_login.status_code == 401

    # 4. Verify email
    verify_resp = client.post(
        "/api/v1/auth/patient/verify-email",
        json={"token": verify_token},
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "verified"

    # Reusing verification token reports already_verified
    reverify_resp = client.post(
        "/api/v1/auth/patient/verify-email",
        json={"token": verify_token},
    )
    assert reverify_resp.status_code == 200
    assert reverify_resp.json()["status"] == "already_verified"

    # 5. Verified login succeeds with onboarding_completed=False
    login_resp = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "asha.nair@example.com", "password": "StrongPassword!2026"},
    )
    assert login_resp.status_code == 200
    login_body = login_resp.json()
    assert login_body["onboarding_completed"] is False
    token = login_body["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 6. /identity/me resolves Patient principal
    me_resp = client.get("/api/v1/identity/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["roles"] == ["Patient"]

    # 7. Complete onboarding
    ob_resp = client.post(
        "/api/v1/patients/me/onboarding",
        headers=headers,
        json={
            "first_name": "Asha",
            "last_name": "Nair",
            "date_of_birth": "1994-08-15",
            "phone": "+91 98765 43210",
            "gender": "Female",
            "address_line1": "12 Lake View Road",
            "city": "Kottayam",
            "state": "Kerala",
            "postal_code": "686001",
            "country": "India",
            "emergency_contact_name": "Rohan Nair",
            "emergency_contact_relationship": "Brother",
            "emergency_contact_phone": "+91 98765 00001",
            "blood_group": "O+",
            "privacy_notice_accepted": True,
            "sms_reminders_consent": False,
            "email_reminders_consent": True,
        },
    )
    assert ob_resp.status_code == 200
    assert ob_resp.json()["onboarding_completed"] is True
    assert ob_resp.json()["profile_completion"] == 100

    # 8. Dashboard returns real summary
    dash_resp = client.get("/api/v1/patients/me/dashboard", headers=headers)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["patient"]["first_name"] == "Asha"
    assert dash["patient"]["onboarding_completed"] is True
    assert dash["statistics"]["upcoming_appointments"] == 0

    # 9. Role boundary: Patient cannot access doctor or platform endpoints
    assert client.get("/api/v1/platform/users", headers=headers).status_code == 403


def test_patient_forgot_and_reset_password_revokes_old_session(
    patient_portal_env: tuple[TestClient, sessionmaker[Session], CapturingEmailProvider, Settings],
) -> None:
    client, _sf, email_provider, _settings = patient_portal_env

    client.post(
        "/api/v1/auth/patient/register",
        json={
            "full_name": "Meera Menon",
            "email": "meera@example.com",
            "password": "OldPassword!2026",
            "confirm_password": "OldPassword!2026",
            "privacy_consent": True,
            "terms_consent": True,
        },
    )
    verify_token = _extract_token_from_email(email_provider.sent[0])
    client.post("/api/v1/auth/patient/verify-email", json={"token": verify_token})

    login1 = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "meera@example.com", "password": "OldPassword!2026"},
    )
    assert login1.status_code == 200
    old_token = login1.json()["access_token"]

    forgot_resp = client.post(
        "/api/v1/auth/patient/forgot-password",
        json={"email": "meera@example.com"},
    )
    assert forgot_resp.status_code == 200
    reset_token = _extract_token_from_email(email_provider.sent[-1])

    reset_resp = client.post(
        "/api/v1/auth/patient/reset-password",
        json={
            "token": reset_token,
            "new_password": "NewPassword!2026",
            "confirm_password": "NewPassword!2026",
        },
    )
    assert reset_resp.status_code == 200

    # Old token is revoked
    assert (
        client.get(
            "/api/v1/identity/me",
            headers={"Authorization": f"Bearer {old_token}"},
        ).status_code
        == 401
    )

    # New password works
    login2 = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "meera@example.com", "password": "NewPassword!2026"},
    )
    assert login2.status_code == 200


def test_patient_google_oauth_works_after_registration(
    patient_portal_env: tuple[TestClient, sessionmaker[Session], CapturingEmailProvider, Settings],
) -> None:
    client, sf, email_provider, settings = patient_portal_env

    # Generate RSA key pair for fake Google ID token
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _FakeSigningKey:
        key = public_key

    class _FakeJwksClient:
        def get_signing_key_from_jwt(self, _token: str) -> _FakeSigningKey:
            return _FakeSigningKey()

    captured_nonce: dict[str, str] = {}

    def _fake_transport(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://oauth2.googleapis.com/token"
        now = datetime.now(UTC)
        id_token = jwt.encode(
            {
                "iss": "https://accounts.google.com",
                "aud": settings.google_client_id,
                "sub": "google-sub-patient-123",
                "email": "google.patient@example.com",
                "email_verified": True,
                "nonce": captured_nonce["nonce"],
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=5)).timestamp()),
            },
            private_key,
            algorithm="RS256",
        )
        return httpx.Response(200, json={"id_token": id_token, "access_token": "fake-google"})

    fake_http = httpx.Client(transport=httpx.MockTransport(_fake_transport))
    fake_jwks = _FakeJwksClient()

    def _override_google_service() -> Generator[PatientAuthService, None, None]:
        db = sf()
        try:
            yield PatientAuthService(
                session=db,
                settings=settings,
                email_service=MediConnectEmailService(settings=settings, provider=email_provider),
                http_client=fake_http,
                jwks_client=fake_jwks,  # type: ignore[arg-type]
            )
        finally:
            db.close()

    client.app.dependency_overrides[get_patient_auth_service] = _override_google_service  # type: ignore[attr-defined]

    # 1. Before registration: Google sign-in is rejected
    auth1 = client.get("/api/v1/auth/patient/google/authorize").json()
    captured_nonce["nonce"] = parse_qs(urlparse(auth1["authorize_url"]).query)["nonce"][0]
    cb1 = client.post(
        "/api/v1/auth/patient/google/callback",
        json={"code": "code-1", "state": auth1["state"]},
    )
    assert cb1.status_code == 403

    # 2. Register & verify patient with that email
    client.post(
        "/api/v1/auth/patient/register",
        json={
            "full_name": "Google Patient",
            "email": "google.patient@example.com",
            "password": "StrongPassword!2026",
            "confirm_password": "StrongPassword!2026",
            "privacy_consent": True,
            "terms_consent": True,
        },
    )
    verify_token = _extract_token_from_email(email_provider.sent[-1])
    client.post("/api/v1/auth/patient/verify-email", json={"token": verify_token})

    # 3. After registration & verification: Google sign-in succeeds and links UserOAuthIdentity
    auth2 = client.get("/api/v1/auth/patient/google/authorize").json()
    captured_nonce["nonce"] = parse_qs(urlparse(auth2["authorize_url"]).query)["nonce"][0]
    cb2 = client.post(
        "/api/v1/auth/patient/google/callback",
        json={"code": "code-2", "state": auth2["state"]},
    )
    assert cb2.status_code == 200
    body: dict[str, Any] = cb2.json()
    assert body["auth_method"] == "google_oauth"
    assert body["email"] == "google.patient@example.com"


def test_patient_active_roles_query_compiles_valid_tsql_without_is_one() -> None:
    """Regression test for P0.1: BIT columns must compile to `= 1`, never `IS 1`, on MSSQL."""
    from sqlalchemy import select
    from sqlalchemy.dialects import mssql

    from app.modules.identity.models import Role, UserRole

    stmt = (
        select(Role.role_name)
        .join(UserRole, UserRole.role_id == Role.role_id)
        .where(UserRole.user_id == 1, UserRole.is_active == True)  # noqa: E712
    )
    compiled = str(stmt.compile(dialect=mssql.dialect()))
    assert "IS 1" not in compiled.upper()
    assert "[UserRole].[IsActive] = 1" in compiled


def test_patient_login_error_cases_lockout_disabled_and_logout(
    patient_portal_env: tuple[TestClient, sessionmaker[Session], CapturingEmailProvider, Settings],
) -> None:
    client, sf, email_provider, _settings = patient_portal_env

    # Register and verify a synthetic patient
    client.post(
        "/api/v1/auth/patient/register",
        json={
            "full_name": "Kiran Rao",
            "email": "kiran.rao@example.com",
            "password": "StrongPassword!2026",
            "confirm_password": "StrongPassword!2026",
            "privacy_consent": True,
            "terms_consent": True,
        },
    )
    verify_token = _extract_token_from_email(email_provider.sent[0])
    client.post("/api/v1/auth/patient/verify-email", json={"token": verify_token})

    # Unknown account and wrong password return identical 401 message (enumeration-resistant)
    unknown_resp = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!1"},
    )
    wrong_pw_resp = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "kiran.rao@example.com", "password": "WrongPassword!1"},
    )
    assert unknown_resp.status_code == 401
    assert wrong_pw_resp.status_code == 401
    assert unknown_resp.json()["message"] == wrong_pw_resp.json()["message"]

    # Invalid request schema -> 422
    bad_schema_resp = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "not-an-email", "password": ""},
    )
    assert bad_schema_resp.status_code == 422

    # Valid login succeeds
    ok_resp = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "kiran.rao@example.com", "password": "StrongPassword!2026"},
    )
    assert ok_resp.status_code == 200
    token = ok_resp.json()["access_token"]
    assert (
        client.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 200
    )

    # Logout revokes token
    logout_resp = client.post(
        "/api/v1/identity/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_resp.status_code == 200
    assert (
        client.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )

    # Invalid/tampered bearer token -> 401
    assert (
        client.get(
            "/api/v1/identity/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )

    # Disabled account -> 403
    with sf() as db:
        db.execute(
            text(
                "UPDATE UserAccount SET AccountStatus = 'Disabled' "
                "WHERE Email = 'kiran.rao@example.com'"
            )
        )
        db.commit()
    disabled_resp = client.post(
        "/api/v1/auth/patient/login",
        json={"email": "kiran.rao@example.com", "password": "StrongPassword!2026"},
    )
    assert disabled_resp.status_code == 403


def test_patient_google_oauth_security_and_error_cases(
    patient_portal_env: tuple[TestClient, sessionmaker[Session], CapturingEmailProvider, Settings],
) -> None:
    client, sf, email_provider, settings = patient_portal_env

    # Config & authorize URL checks
    cfg_resp = client.get("/api/v1/auth/patient/google/config")
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["enabled"] is True

    auth_resp = client.get("/api/v1/auth/patient/google/authorize")
    assert auth_resp.status_code == 200
    auth_query = parse_qs(urlparse(auth_resp.json()["authorize_url"]).query)
    assert auth_query["redirect_uri"] == ["http://localhost:5173/auth/google/callback"]
    assert auth_query["scope"] == ["openid email profile"]

    # Invalid state -> 401
    bad_state_resp = client.post(
        "/api/v1/auth/patient/google/callback",
        json={"code": "some-code", "state": "forged-state"},
    )
    assert bad_state_resp.status_code == 401

    # Replay of consumed state -> 401
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _FakeSigningKey:
        key = public_key

    class _FakeJwksClient:
        def get_signing_key_from_jwt(self, _token: str) -> _FakeSigningKey:
            return _FakeSigningKey()

    nonce_val = auth_query["nonce"][0]

    def _unverified_email_transport(_request: httpx.Request) -> httpx.Response:
        now = datetime.now(UTC)
        id_token = jwt.encode(
            {
                "iss": "https://accounts.google.com",
                "aud": settings.google_client_id,
                "sub": "google-sub-unverified",
                "email": "unverified.google@example.com",
                "email_verified": False,
                "nonce": nonce_val,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=5)).timestamp()),
            },
            private_key,
            algorithm="RS256",
        )
        return httpx.Response(200, json={"id_token": id_token})

    fake_http = httpx.Client(transport=httpx.MockTransport(_unverified_email_transport))
    fake_jwks = _FakeJwksClient()

    def _override_google_service() -> Generator[PatientAuthService, None, None]:
        db = sf()
        try:
            yield PatientAuthService(
                session=db,
                settings=settings,
                email_service=MediConnectEmailService(settings=settings, provider=email_provider),
                http_client=fake_http,
                jwks_client=fake_jwks,  # type: ignore[arg-type]
            )
        finally:
            db.close()

    client.app.dependency_overrides[get_patient_auth_service] = _override_google_service  # type: ignore[attr-defined]

    unverified_cb = client.post(
        "/api/v1/auth/patient/google/callback",
        json={"code": "code-unverified", "state": auth_resp.json()["state"]},
    )
    assert unverified_cb.status_code == 401

    # Replaying the exact same state is rejected
    replay_cb = client.post(
        "/api/v1/auth/patient/google/callback",
        json={"code": "code-unverified", "state": auth_resp.json()["state"]},
    )
    assert replay_cb.status_code == 401
