"""API, security, and SQL Server dialect tests for M3.16 Patient Hospital Discovery."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.local_jwt import (
    issue_doctor_local_access_token,
    issue_hospital_admin_local_access_token,
    issue_patient_local_access_token,
)
from app.database.session import get_db_session
from app.main import create_app
from app.modules.hospital.models import (
    Department,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import SqlIdentityRepository


def _create_discovery_sqlite_schema(sf: sessionmaker[Session]) -> None:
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
            ProfessionalRegistrationNo VARCHAR(80) NOT NULL,
            DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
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
        CREATE TABLE Department (
            DepartmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            DepartmentName VARCHAR(100) NOT NULL,
            Description VARCHAR(300) NULL,
            IsActive INTEGER NOT NULL DEFAULT 1,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE Specialization (
            SpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NULL,
            SpecializationName VARCHAR(100) NOT NULL,
            NormalizedName VARCHAR(100) NOT NULL,
            Description VARCHAR(300) NULL,
            SourceType VARCHAR(20) NOT NULL DEFAULT 'Global',
            IsActive INTEGER NOT NULL DEFAULT 1,
            CreatedByUserID INTEGER NULL,
            CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE HospitalSpecialization (
            HospitalSpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            HospitalID INTEGER NOT NULL,
            SpecializationID INTEGER NOT NULL,
            IsActive INTEGER NOT NULL DEFAULT 1
        )
        """,
    )
    with sf() as db:
        for ddl in ddls:
            db.execute(text(ddl))

        # Roles & synthetic users
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (1, 'SuperAdmin')"))
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (2, 'HospitalAdmin')"))
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (3, 'Doctor')"))
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (4, 'Patient')"))

        db.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                "VALUES (10, 'EntraExternalID', 'pat-sub-10', 'pat10@example.invalid', "
                "'Patient Ten', 'Active')"
            )
        )
        db.execute(text("INSERT INTO UserRole (UserID, RoleID, IsActive) VALUES (10, 4, 1)"))
        db.execute(
            text(
                "INSERT INTO UserLocalCredential "
                "(UserID, PasswordHash, HashAlgorithm, IsEnabled, MustChangePassword, "
                "EmailVerifiedAt) VALUES "
                "(10, 'unused-test-hash', 'argon2id', 1, 0, CURRENT_TIMESTAMP)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Patient "
                "(PatientID, UserID, FirstName, LastName, OnboardingCompletedAt, IsActive) "
                "VALUES (100, 10, 'Patient', 'Ten', CURRENT_TIMESTAMP, 1)"
            )
        )

        db.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                "VALUES (20, 'EntraID', 'doc-sub-20', 'doc20@example.invalid', "
                "'Doctor Twenty', 'Active')"
            )
        )
        db.execute(text("INSERT INTO UserRole (UserID, RoleID, IsActive) VALUES (20, 3, 1)"))
        db.execute(
            text(
                "INSERT INTO Doctor "
                "(DoctorID, UserID, FirstName, LastName, ProfessionalRegistrationNo, DoctorStatus) "
                "VALUES (200, 20, 'Doc', 'Twenty', 'REG-200', 'Active')"
            )
        )

        db.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                "VALUES (30, 'EntraID', 'admin-sub-30', 'admin30@example.invalid', "
                "'Admin Thirty', 'Active')"
            )
        )
        db.execute(text("INSERT INTO UserRole (UserID, RoleID, IsActive) VALUES (30, 2, 1)"))

        # Hospitals: 1-3 Active, 4 Pending, 5 Suspended, 6 Inactive
        db.execute(
            text(
                "INSERT INTO Hospital "
                "(HospitalID, HospitalCode, HospitalName, RegistrationNumber, HospitalStatus) "
                "VALUES "
                "(1, 'CODE-01', 'Alpha Care Hospital', 'REG-001', 'Active'),"
                "(2, 'CODE-02', 'Bharath Ārogya Kendra', 'REG-002', 'Active'),"
                "(3, 'CODE-03', '100% Wellness Clinic', 'REG-003', 'Active'),"
                "(4, 'CODE-04', 'Pending Hospital', 'REG-004', 'Pending'),"
                "(5, 'CODE-05', 'Suspended Hospital', 'REG-005', 'Suspended'),"
                "(6, 'CODE-06', 'Inactive Hospital', 'REG-006', 'Inactive')"
            )
        )

        # HospitalConfiguration for Hospital 1 & 2 (including unsafe javascript: website test)
        configs = [
            (1, "hospital.profile.hospital_type", "Multi-Specialty"),
            (1, "hospital.profile.description", "Comprehensive tertiary care hospital."),
            (1, "hospital.profile.logo_url", "https://cdn.example.invalid/alpha.png"),
            (1, "hospital.contact.phone", "+91-484-1234567"),
            (1, "hospital.contact.email", "care@alpha.example.invalid"),
            (1, "hospital.contact.website", "https://alpha.example.invalid"),
            (1, "hospital.contact.emergency_email", "internal-er@alpha.example.invalid"),
            (1, "hospital.address.line1", "100 Health Avenue"),
            (1, "hospital.address.city", "Kochi"),
            (1, "hospital.address.district", "Ernakulam"),
            (1, "hospital.address.state", "Kerala"),
            (1, "hospital.address.country", "India"),
            (1, "hospital.address.postal_code", "682001"),
            (1, "hospital.regional.timezone", "Asia/Kolkata"),
            (2, "hospital.profile.hospital_type", "Specialty Clinic"),
            (2, "hospital.address.city", "Kottayam"),
            (2, "hospital.address.district", "Kottayam"),
            (2, "hospital.address.state", "Kerala"),
            (2, "hospital.contact.website", "javascript:alert(1)"),
            (2, "hospital.profile.logo_url", "ftp://unsafe.example.invalid/logo.png"),
        ]
        for hid, key, val in configs:
            db.execute(
                text(
                    "INSERT INTO HospitalConfiguration (HospitalID, ConfigKey, ConfigValue) "
                    "VALUES (:hid, :k, :v)"
                ),
                {"hid": hid, "k": key, "v": val},
            )

        # Departments: active & inactive
        db.execute(
            text(
                "INSERT INTO Department "
                "(DepartmentID, DepartmentName, Description, IsActive, HospitalID) VALUES "
                "(101, 'Cardiology', 'Heart and vascular care', 1, 1),"
                "(102, 'Internal Hidden Dept', 'Should not appear', 0, 1),"
                "(103, 'Pediatrics', 'Child care', 1, 2)"
            )
        )

        # Specializations: active & inactive
        db.execute(
            text(
                "INSERT INTO Specialization "
                "(SpecializationID, HospitalID, SpecializationName, NormalizedName, "
                "Description, SourceType, IsActive) VALUES "
                "(201, NULL, 'Interventional Cardiology', 'interventional cardiology', "
                "'Cardiac procedures', 'Global', 1),"
                "(202, NULL, 'Retired Spec', 'retired spec', 'Inactive global', 'Global', 0),"
                "(203, NULL, 'Neonatology', 'neonatology', 'Newborn care', 'Global', 1)"
            )
        )

        # HospitalSpecialization links
        db.execute(
            text(
                "INSERT INTO HospitalSpecialization (HospitalID, SpecializationID, IsActive) "
                "VALUES "
                "(1, 201, 1),"
                "(1, 202, 1),"  # Specialization itself is inactive -> excluded
                "(1, 203, 0),"  # Link is inactive -> excluded
                "(2, 203, 1)"
            )
        )
        db.commit()


@pytest.fixture
def discovery_env() -> Generator[tuple[TestClient, Settings], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _create_discovery_sqlite_schema(sf)

    settings = Settings(
        environment="local",
        auth_mode="entra",
        local_password_auth_enabled=True,
        local_jwt_signing_key="test-discovery-jwt-signing-key-32-chars",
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


def test_hospital_discovery_authorization_boundaries(
    discovery_env: tuple[TestClient, Settings],
) -> None:
    client, settings = discovery_env

    # Unauthenticated -> 401
    assert client.get("/api/v1/patients/hospitals").status_code == 401
    assert client.get("/api/v1/patients/hospitals/1").status_code == 401

    # Doctor -> 403
    doc_tok, _ = issue_doctor_local_access_token(
        settings,
        user_id=20,
        email="doc20@example.invalid",
        display_name="Doctor Twenty",
        must_change_password=False,
    )
    assert (
        client.get(
            "/api/v1/patients/hospitals",
            headers={"Authorization": f"Bearer {doc_tok}"},
        ).status_code
        == 403
    )

    # HospitalAdmin -> 403
    admin_tok, _ = issue_hospital_admin_local_access_token(
        settings,
        user_id=30,
        email="admin30@example.invalid",
        display_name="Admin Thirty",
    )
    assert (
        client.get(
            "/api/v1/patients/hospitals",
            headers={"Authorization": f"Bearer {admin_tok}"},
        ).status_code
        == 403
    )

    # Patient -> 200
    pat_tok, _ = issue_patient_local_access_token(
        settings,
        user_id=10,
        email="pat10@example.invalid",
        display_name="Patient Ten",
    )
    resp = client.get(
        "/api/v1/patients/hospitals",
        headers={"Authorization": f"Bearer {pat_tok}"},
    )
    assert resp.status_code == 200


def test_hospital_discovery_eligibility_search_filters_and_pagination(
    discovery_env: tuple[TestClient, Settings],
) -> None:
    client, settings = discovery_env
    pat_tok, _ = issue_patient_local_access_token(
        settings,
        user_id=10,
        email="pat10@example.invalid",
        display_name="Patient Ten",
    )
    headers = {"Authorization": f"Bearer {pat_tok}"}

    # Only the 3 Active hospitals appear; Pending/Suspended/Inactive excluded
    resp = client.get("/api/v1/patients/hospitals", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    names = [item["hospital_name"] for item in body["items"]]
    assert names == ["100% Wellness Clinic", "Alpha Care Hospital", "Bharath Ārogya Kendra"]
    assert body["meta"]["total_items"] == 3

    # Inactive department and inactive specialization/link excluded from Hospital 1
    alpha = next(item for item in body["items"] if item["hospital_id"] == 1)
    assert [d["department_name"] for d in alpha["departments"]] == ["Cardiology"]
    assert [s["specialization_name"] for s in alpha["specializations"]] == [
        "Interventional Cardiology"
    ]

    # LIKE wildcard escaping: searching '100%' only matches '100% Wellness Clinic'
    wildcard_resp = client.get(
        "/api/v1/patients/hospitals",
        params={"q": "100%"},
        headers=headers,
    )
    assert wildcard_resp.status_code == 200
    assert [i["hospital_name"] for i in wildcard_resp.json()["items"]] == ["100% Wellness Clinic"]

    # Unicode search
    uni_resp = client.get(
        "/api/v1/patients/hospitals",
        params={"q": "  ārogya  "},
        headers=headers,
    )
    assert uni_resp.status_code == 200
    assert [i["hospital_name"] for i in uni_resp.json()["items"]] == ["Bharath Ārogya Kendra"]

    # Combined filters: city + department + specialization
    combo_resp = client.get(
        "/api/v1/patients/hospitals",
        params={
            "city": "Kochi",
            "hospital_type": "Multi-Specialty",
            "department_id": 101,
            "specialization_id": 201,
        },
        headers=headers,
    )
    assert combo_resp.status_code == 200
    assert [i["hospital_id"] for i in combo_resp.json()["items"]] == [1]

    # Pagination
    p1 = client.get(
        "/api/v1/patients/hospitals",
        params={"page": 1, "page_size": 2},
        headers=headers,
    ).json()
    p2 = client.get(
        "/api/v1/patients/hospitals",
        params={"page": 2, "page_size": 2},
        headers=headers,
    ).json()
    assert len(p1["items"]) == 2
    assert len(p2["items"]) == 1
    assert p1["meta"]["has_next"] is True
    assert p2["meta"]["has_previous"] is True
    assert p2["meta"]["has_next"] is False

    # Invalid page -> 422
    assert (
        client.get(
            "/api/v1/patients/hospitals",
            params={"page": 0},
            headers=headers,
        ).status_code
        == 422
    )


def test_hospital_discovery_detail_security_and_missing_fields(
    discovery_env: tuple[TestClient, Settings],
) -> None:
    client, settings = discovery_env
    pat_tok, _ = issue_patient_local_access_token(
        settings,
        user_id=10,
        email="pat10@example.invalid",
        display_name="Patient Ten",
    )
    headers = {"Authorization": f"Bearer {pat_tok}"}

    # Eligible hospital detail omits admin fields
    d1 = client.get("/api/v1/patients/hospitals/1", headers=headers)
    assert d1.status_code == 200
    b1 = d1.json()
    assert b1["hospital_name"] == "Alpha Care Hospital"
    assert b1["website"] == "https://alpha.example.invalid"
    assert "hospital_code" not in b1
    assert "registration_number" not in b1
    assert "emergency_email" not in b1

    # Unsafe javascript:/ftp: URLs are stripped server-side; missing fields default safely
    d2 = client.get("/api/v1/patients/hospitals/2", headers=headers)
    assert d2.status_code == 200
    b2 = d2.json()
    assert b2["website"] is None
    assert b2["logo_url"] is None
    assert b2["timezone"] == "UTC"

    # Pending, Suspended, Inactive, and Unknown hospitals return 404
    for hidden_id in (4, 5, 6, 9999):
        assert (
            client.get(f"/api/v1/patients/hospitals/{hidden_id}", headers=headers).status_code
            == 404
        )

    # Malformed ID -> 422
    assert client.get("/api/v1/patients/hospitals/not-an-id", headers=headers).status_code == 422


def test_hospital_discovery_queries_compile_valid_tsql() -> None:
    """Ensure all BIT predicates in hospital discovery compile to `= 1`, never `IS 1`."""
    stmt_dept = select(Department).where(
        Department.hospital_id.in_([1, 2]),
        Department.is_active == True,  # noqa: E712
    )
    stmt_spec = (
        select(HospitalSpecialization.hospital_id, Specialization)
        .join(
            Specialization,
            Specialization.specialization_id == HospitalSpecialization.specialization_id,
        )
        .where(
            HospitalSpecialization.hospital_id.in_([1, 2]),
            HospitalSpecialization.is_active == True,  # noqa: E712
            Specialization.is_active == True,  # noqa: E712
        )
    )
    for stmt in (stmt_dept, stmt_spec):
        compiled = str(stmt.compile(dialect=mssql.dialect()))
        assert "IS 1" not in compiled.upper()
        assert "IS 0" not in compiled.upper()
        assert "= 1" in compiled
