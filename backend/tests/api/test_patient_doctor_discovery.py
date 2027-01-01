"""API, security, and SQL Server dialect tests for M3.17 Patient Doctor Discovery."""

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
    issue_patient_local_access_token,
)
from app.database.session import get_db_session
from app.main import create_app
from app.modules.doctor.models import DoctorDepartment, DoctorSpecialization
from app.modules.hospital.models import Department, Specialization
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import SqlIdentityRepository


def _create_doctor_discovery_sqlite_schema(sf: sessionmaker[Session]) -> None:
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
            ProfessionalRegistrationNo VARCHAR(80) NOT NULL UNIQUE,
            ProfileSummary VARCHAR(1000) NULL,
            Qualifications VARCHAR(500) NULL,
            ExperienceYears INTEGER NULL,
            LanguagesSpoken VARCHAR(300) NULL,
            ProfilePhotoBlobKey VARCHAR(512) NULL,
            ProfilePhotoContentType VARCHAR(100) NULL,
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 0,
            DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Pending',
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
            DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Pending',
            IsOnlineEnabled INTEGER NOT NULL DEFAULT 0,
            JoinedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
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
        CREATE TABLE DoctorDepartment (
            DoctorDepartmentID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            DepartmentID INTEGER NOT NULL,
            HospitalID INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE DoctorSpecialization (
            DoctorSpecializationID INTEGER PRIMARY KEY AUTOINCREMENT,
            DoctorID INTEGER NOT NULL,
            SpecializationID INTEGER NOT NULL
        )
        """,
    )
    with sf() as db:
        for ddl in ddls:
            db.execute(text(ddl))

        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (3, 'Doctor')"))
        db.execute(text("INSERT INTO Role (RoleID, RoleName) VALUES (4, 'Patient')"))

        db.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, IdentityProvider, ExternalSubjectID, Email, DisplayName, AccountStatus) "
                "VALUES (10, 'EntraExternalID', 'pat-sub-10', 'pat10@example.invalid', "
                "'Patient Ten', 'Active'),"
                "(20, 'EntraID', 'doc-sub-20', 'doc20@example.invalid', 'Meera Nair', 'Active'),"
                "(21, 'EntraID', 'doc-sub-21', 'doc21@example.invalid', 'Arun Das', 'Active'),"
                "(22, 'EntraID', 'doc-sub-22', 'doc22@example.invalid', 'Pending Doc', 'Active')"
            )
        )
        db.execute(text("INSERT INTO UserRole (UserID, RoleID, IsActive) VALUES (10, 4, 1)"))
        db.execute(text("INSERT INTO UserRole (UserID, RoleID, IsActive) VALUES (20, 3, 1)"))
        db.execute(
            text(
                "INSERT INTO UserLocalCredential "
                "(UserID, PasswordHash, HashAlgorithm, IsEnabled, MustChangePassword, "
                "EmailVerifiedAt) VALUES "
                "(10, 'unused-test-hash', 'argon2id', 1, 0, CURRENT_TIMESTAMP),"
                "(20, 'unused-test-hash', 'argon2id', 1, 0, CURRENT_TIMESTAMP)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Patient "
                "(PatientID, UserID, FirstName, LastName, OnboardingCompletedAt, IsActive) "
                "VALUES (100, 10, 'Patient', 'Ten', CURRENT_TIMESTAMP, 1)"
            )
        )

        # Hospitals: 1 Active, 2 Suspended
        db.execute(
            text(
                "INSERT INTO Hospital "
                "(HospitalID, HospitalCode, HospitalName, RegistrationNumber, HospitalStatus) "
                "VALUES "
                "(1, 'CODE-01', 'Alpha Care Hospital', 'REG-001', 'Active'),"
                "(2, 'CODE-02', 'Suspended Hospital', 'REG-002', 'Suspended')"
            )
        )

        # Doctors: 200 Active+Online, 201 Active+Offline, 202 Pending
        db.execute(
            text(
                "INSERT INTO Doctor "
                "(DoctorID, UserID, FirstName, LastName, ProfessionalRegistrationNo, "
                "Qualifications, ExperienceYears, LanguagesSpoken, IsOnlineEnabled, DoctorStatus) "
                "VALUES "
                "(200, 20, 'Meera', 'Nair', 'MED-REG-200', 'MD Cardiology', 12, "
                "'English, Malayalam', 1, 'Active'),"
                "(201, 21, 'Arun', 'Das', 'MED-REG-201', 'MS Orthopedics', 8, "
                "'English', 0, 'Active'),"
                "(202, 22, 'Pending', 'Doctor', 'MED-REG-202', 'MBBS', 3, 'English', 0, 'Pending')"
            )
        )

        # Affiliations: 200 active at Hosp 1; 201 at Hosp 1 & Suspended Hosp 2; 202 Pending doc
        db.execute(
            text(
                "INSERT INTO HospitalDoctor (HospitalID, DoctorID, DoctorStatus, IsOnlineEnabled) "
                "VALUES (1, 200, 'Active', 1), (1, 201, 'Active', 0), "
                "(2, 201, 'Active', 1), (1, 202, 'Active', 0)"
            )
        )

        db.execute(
            text(
                "INSERT INTO Department (DepartmentID, DepartmentName, IsActive, HospitalID) "
                "VALUES (101, 'Cardiology', 1, 1), (102, 'Hidden Dept', 0, 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO Specialization "
                "(SpecializationID, HospitalID, SpecializationName, NormalizedName, "
                "SourceType, IsActive) "
                "VALUES (301, NULL, 'Cardiology', 'cardiology', 'Global', 1),"
                "(302, NULL, 'Inactive Spec', 'inactive spec', 'Global', 0)"
            )
        )
        db.execute(
            text(
                "INSERT INTO DoctorDepartment (DoctorID, DepartmentID, HospitalID) "
                "VALUES (200, 101, 1), (200, 102, 1)"
            )
        )
        db.execute(
            text(
                "INSERT INTO DoctorSpecialization (DoctorID, SpecializationID) "
                "VALUES (200, 301), (200, 302)"
            )
        )
        db.commit()


@pytest.fixture
def doctor_discovery_env() -> Generator[tuple[TestClient, Settings], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _create_doctor_discovery_sqlite_schema(sf)

    settings = Settings(
        environment="local",
        auth_mode="entra",
        local_password_auth_enabled=True,
        local_jwt_signing_key="test-doctor-discovery-jwt-key-32chars",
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


def test_doctor_discovery_auth_eligibility_and_filters(
    doctor_discovery_env: tuple[TestClient, Settings],
) -> None:
    client, settings = doctor_discovery_env

    # Unauthenticated -> 401; Doctor -> 403
    assert client.get("/api/v1/patients/doctors").status_code == 401
    doc_tok, _ = issue_doctor_local_access_token(
        settings,
        user_id=20,
        email="doc20@example.invalid",
        display_name="Meera Nair",
        must_change_password=False,
    )
    assert (
        client.get(
            "/api/v1/patients/doctors",
            headers={"Authorization": f"Bearer {doc_tok}"},
        ).status_code
        == 403
    )

    pat_tok, _ = issue_patient_local_access_token(
        settings,
        user_id=10,
        email="pat10@example.invalid",
        display_name="Patient Ten",
    )
    headers = {"Authorization": f"Bearer {pat_tok}"}

    # Only Active doctors with Active hospital affiliation appear; Pending doctor excluded
    resp = client.get("/api/v1/patients/doctors", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert [d["full_name"] for d in body["items"]] == ["Dr. Arun Das", "Dr. Meera Nair"]

    # Sensitive fields excluded; inactive dept/spec/suspended hospital excluded
    meera = next(d for d in body["items"] if d["doctor_id"] == 200)
    assert "professional_registration_no" not in meera
    assert [d["department_name"] for d in meera["departments"]] == ["Cardiology"]
    assert [s["specialization_name"] for s in meera["specializations"]] == ["Cardiology"]

    arun = next(d for d in body["items"] if d["doctor_id"] == 201)
    assert [h["hospital_name"] for h in arun["hospitals"]] == ["Alpha Care Hospital"]

    # online_only filter
    online_resp = client.get(
        "/api/v1/patients/doctors",
        params={"online_only": True},
        headers=headers,
    )
    assert [d["doctor_id"] for d in online_resp.json()["items"]] == [200]

    # Detail & 404 for Pending doctor
    assert client.get("/api/v1/patients/doctors/200", headers=headers).status_code == 200
    assert client.get("/api/v1/patients/doctors/202", headers=headers).status_code == 404
    assert client.get("/api/v1/patients/doctors/abc", headers=headers).status_code == 422


def test_doctor_discovery_queries_compile_valid_tsql() -> None:
    """Ensure BIT predicates in doctor discovery compile to `= 1` on MSSQL."""
    stmt = (
        select(DoctorDepartment.doctor_id, Department)
        .join(Department, Department.department_id == DoctorDepartment.department_id)
        .where(
            DoctorDepartment.doctor_id.in_([200]),
            Department.is_active == True,  # noqa: E712
        )
    )
    stmt_spec = (
        select(DoctorSpecialization.doctor_id, Specialization)
        .join(
            Specialization,
            Specialization.specialization_id == DoctorSpecialization.specialization_id,
        )
        .where(
            DoctorSpecialization.doctor_id.in_([200]),
            Specialization.is_active == True,  # noqa: E712
        )
    )
    for s in (stmt, stmt_spec):
        compiled = str(s.compile(dialect=mssql.dialect()))
        assert "IS 1" not in compiled.upper()
        assert "= 1" in compiled
