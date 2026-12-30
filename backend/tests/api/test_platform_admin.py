"""API, RBAC, and tenant-isolation tests for SuperAdmin /api/v1/platform/* & Clinical Directory."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.integrations.email import (
    DisabledEntraDirectoryProvider,
    DisabledEntraInvitationProvider,
)
from app.modules.audit.models import AuditEvent
from app.modules.hospital.master_data import (
    HospitalMasterDataRepository,
    HospitalMasterDataService,
)
from app.modules.hospital.master_data_router import get_master_data_service
from app.modules.platform.clinical_router import get_platform_clinical_service
from app.modules.platform.clinical_service import (
    PlatformClinicalRepository,
    PlatformClinicalService,
)
from app.modules.platform.router import get_platform_service
from app.modules.platform.service import PlatformRepository, PlatformService
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers


@pytest.fixture()
def platform_world(
    test_settings: Settings,
) -> Generator[tuple[TwoHospitalWorld, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    with engine.begin() as conn:
        for ddl in (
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
                ExternalSubjectID TEXT NOT NULL,
                IdentityProvider TEXT NOT NULL DEFAULT 'EntraID',
                Email TEXT NULL,
                DisplayName TEXT NOT NULL,
                AccountStatus TEXT NOT NULL DEFAULT 'Active',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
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
                SendCount INTEGER NOT NULL DEFAULT 1,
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
            CREATE TABLE DoctorInvitationAuthMethod (
                InvitationAuthMethodID INTEGER PRIMARY KEY AUTOINCREMENT,
                InvitationID INTEGER NOT NULL,
                AuthMethod TEXT NOT NULL,
                IsEnabled INTEGER NOT NULL DEFAULT 1,
                UNIQUE (InvitationID, AuthMethod)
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
            CREATE TABLE AppointmentSlot (
                SlotID INTEGER PRIMARY KEY AUTOINCREMENT,
                DoctorID INTEGER NOT NULL,
                StartAt TEXT NOT NULL,
                EndAt TEXT NOT NULL,
                SlotStatus TEXT NOT NULL DEFAULT 'Available',
                RowVersion BLOB NULL,
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE Appointment (
                AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
                PatientID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                SlotID INTEGER NOT NULL,
                AppointmentMode TEXT NOT NULL DEFAULT 'InPerson',
                AppointmentStatus TEXT NOT NULL DEFAULT 'Booked',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE Patient (
                PatientID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL UNIQUE,
                FirstName TEXT NOT NULL DEFAULT 'Test',
                LastName TEXT NOT NULL DEFAULT 'Patient',
                DateOfBirth TEXT NULL,
                Phone TEXT NULL,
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
            CREATE TABLE HospitalConfiguration (
                ConfigID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                ConfigKey TEXT NOT NULL,
                ConfigValue TEXT NOT NULL,
                Description TEXT NULL,
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (HospitalID, ConfigKey)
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
        ):
            conn.exec_driver_sql(ddl)
        conn.exec_driver_sql("INSERT INTO Role (RoleID, RoleName) VALUES (1, 'SuperAdmin')")
        conn.exec_driver_sql("INSERT INTO Role (RoleID, RoleName) VALUES (2, 'HospitalAdmin')")
        conn.exec_driver_sql("INSERT INTO Role (RoleID, RoleName) VALUES (3, 'Doctor')")
        conn.exec_driver_sql("INSERT INTO Role (RoleID, RoleName) VALUES (4, 'Patient')")
        conn.exec_driver_sql(
            "INSERT INTO Hospital "
            "(HospitalID, HospitalCode, HospitalName, RegistrationNumber, HospitalStatus) "
            "VALUES (1, 'MC_A', 'Alpha Tenant Hospital', 'REG-A', 'Active')"
        )
        conn.exec_driver_sql(
            "INSERT INTO Hospital "
            "(HospitalID, HospitalCode, HospitalName, RegistrationNumber, HospitalStatus) "
            "VALUES (2, 'MC_B', 'Beta Tenant Hospital', 'REG-B', 'Active')"
        )
        conn.exec_driver_sql(
            "INSERT INTO UserAccount (UserID, ExternalSubjectID, Email, DisplayName) "
            "VALUES (3, 'adm-001', 'adm1@mediconnect.local', 'Admin One')"
        )
        conn.exec_driver_sql(
            "INSERT INTO UserAccount (UserID, ExternalSubjectID, Email, DisplayName) "
            "VALUES (4, 'sup-001', 'super@mediconnect.local', 'Super Admin')"
        )
        conn.exec_driver_sql(
            "INSERT INTO UserAccount (UserID, ExternalSubjectID, Email, DisplayName) "
            "VALUES (10, 'staff-010', 'staff10@mediconnect.local', 'Candidate Staff')"
        )
        conn.exec_driver_sql("INSERT INTO UserRole (UserID, RoleID) VALUES (3, 2)")
        conn.exec_driver_sql("INSERT INTO UserRole (UserID, RoleID) VALUES (4, 1)")
        conn.exec_driver_sql(
            "INSERT INTO HospitalMembership (HospitalID, UserID, RoleID) VALUES (1, 3, 2)"
        )
        conn.exec_driver_sql(
            "INSERT INTO AuditEvent "
            "(ActorUserID, EventType, EntityName, EntityID, EventSummary, HospitalID) "
            "VALUES (3, 'DepartmentCreated', 'Department', '1', 'Hospital A dept', 1)"
        )
        conn.exec_driver_sql(
            "INSERT INTO AuditEvent "
            "(ActorUserID, EventType, EntityName, EntityID, EventSummary, HospitalID) "
            "VALUES (7, 'DepartmentCreated', 'Department', '2', 'Hospital B dept', 2)"
        )
        conn.exec_driver_sql(
            "INSERT INTO AuditEvent "
            "(ActorUserID, EventType, EntityName, EntityID, EventSummary, HospitalID) "
            "VALUES (4, 'PlatformAudit', 'System', '0', 'Global event', NULL)"
        )

    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    world = TwoHospitalWorld(test_settings)

    def _override_platform_service() -> Generator[PlatformService, None, None]:
        with session_factory() as session:
            yield PlatformService(
                PlatformRepository(session),
                invitation_provider=DisabledEntraInvitationProvider(),
                directory_provider=DisabledEntraDirectoryProvider(),
            )

    def _override_clinical_service() -> Generator[PlatformClinicalService, None, None]:
        with session_factory() as session:
            yield PlatformClinicalService(PlatformClinicalRepository(session))

    def _override_master_data_service() -> Generator[HospitalMasterDataService, None, None]:
        with session_factory() as session:
            yield HospitalMasterDataService(HospitalMasterDataRepository(session))

    world.app.dependency_overrides[get_platform_service] = _override_platform_service
    world.app.dependency_overrides[get_platform_clinical_service] = _override_clinical_service
    world.app.dependency_overrides[get_master_data_service] = _override_master_data_service
    try:
        yield world, session_factory
    finally:
        world.app.dependency_overrides.clear()
        engine.dispose()


def test_superadmin_platform_crud_and_audit(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, session_factory = platform_world
    hdr_super = headers("superadmin")

    # Dashboard
    dash = world.client.get("/api/v1/platform/dashboard", headers=hdr_super)
    assert dash.status_code == 200
    assert dash.json()["total_hospitals"] == 2
    assert dash.json()["hospital_admin_count"] == 1
    assert dash.json()["operational_health"]["database_status"] == "healthy"

    # Create hospital
    created = world.client.post(
        "/api/v1/platform/hospitals",
        headers=hdr_super,
        json={
            "hospital_code": "mc_c",
            "hospital_name": "Gamma Medical Center",
            "registration_number": "REG-C",
        },
    )
    assert created.status_code == 201
    hid = created.json()["hospital_id"]
    assert created.json()["hospital_code"] == "MC_C"

    # Duplicate hospital -> 409
    dup = world.client.post(
        "/api/v1/platform/hospitals",
        headers=hdr_super,
        json={
            "hospital_code": "MC_C",
            "hospital_name": "Duplicate",
            "registration_number": "REG-OTHER",
        },
    )
    assert dup.status_code == 409

    # Detail, update, deactivate, reactivate, unsafe deletion blocked (has audit event!)
    detail = world.client.get(f"/api/v1/platform/hospitals/{hid}", headers=hdr_super)
    assert detail.status_code == 200
    assert detail.json()["hospital_name"] == "Gamma Medical Center"
    assert detail.json()["dependencies"]["can_delete"] is False

    del_resp = world.client.delete(f"/api/v1/platform/hospitals/{hid}", headers=hdr_super)
    assert del_resp.status_code == 409

    upd = world.client.patch(
        f"/api/v1/platform/hospitals/{hid}",
        headers=hdr_super,
        json={"hospital_name": "Gamma Regional Hospital"},
    )
    assert upd.status_code == 200
    assert upd.json()["hospital_name"] == "Gamma Regional Hospital"

    deact = world.client.post(f"/api/v1/platform/hospitals/{hid}/deactivate", headers=hdr_super)
    assert deact.status_code == 200
    assert deact.json()["hospital_status"] == "Inactive"

    react = world.client.post(f"/api/v1/platform/hospitals/{hid}/reactivate", headers=hdr_super)
    assert react.status_code == 200
    assert react.json()["hospital_status"] == "Active"

    # Assign & toggle HospitalAdmin membership
    assign = world.client.post(
        "/api/v1/platform/hospital-admins/memberships",
        headers=hdr_super,
        json={"hospital_id": hid, "user_id": 10},
    )
    assert assign.status_code == 201
    membership_id = assign.json()["membership_id"]
    assert assign.json()["is_active"] is True

    toggle = world.client.post(
        f"/api/v1/platform/hospital-admins/memberships/{membership_id}/deactivate",
        headers=hdr_super,
    )
    assert toggle.status_code == 200
    assert toggle.json()["is_active"] is False

    # Global specialization catalog
    spec = world.client.post(
        "/api/v1/platform/specializations",
        headers=hdr_super,
        json={"specialization_name": "Endocrinology"},
    )
    assert spec.status_code == 201
    spec_id = spec.json()["specialization_id"]

    spec_upd = world.client.patch(
        f"/api/v1/platform/specializations/{spec_id}",
        headers=hdr_super,
        json={"is_active": False},
    )
    assert spec_upd.status_code == 200
    assert spec_upd.json()["is_active"] is False

    # Users & audit logs
    users = world.client.get("/api/v1/platform/users", headers=hdr_super)
    assert users.status_code == 200
    assert users.json()["total"] == 3

    audits = world.client.get("/api/v1/platform/audit-logs", headers=hdr_super)
    assert audits.status_code == 200
    assert audits.json()["total"] >= 8
    assert all("outcome" in item for item in audits.json()["items"])

    with session_factory() as db:
        event_types = {e.event_type for e in db.execute(select(AuditEvent)).scalars()}
        assert "PlatformHospitalCreated" in event_types
        assert "PlatformHospitalReactivated" in event_types
        assert "HospitalAdminMembershipAssigned" in event_types


def test_role_separation_and_hospital_scoped_audit_logs(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, _ = platform_world

    # HospitalAdmin, Doctor, Patient cannot access /api/v1/platform/* or /api/v1/platform/clinical/*
    for key in ("admin_a", "doctor_a", "patient_a"):
        for path in (
            "/api/v1/platform/dashboard",
            "/api/v1/platform/hospitals",
            "/api/v1/platform/roles",
            "/api/v1/platform/reports",
            "/api/v1/platform/settings",
            "/api/v1/platform/notifications",
            "/api/v1/platform/system-health",
            "/api/v1/platform/users/10",
            "/api/v1/platform/clinical/departments",
            "/api/v1/platform/clinical/doctors",
            f"/api/v1/platform/clinical/hospitals/{HOSPITAL_A}/specializations",
        ):
            assert world.client.get(path, headers=headers(key, HOSPITAL_A)).status_code == 403
        assert (
            world.client.post(
                f"/api/v1/platform/hospitals/{HOSPITAL_A}/suspend",
                headers=headers(key, HOSPITAL_A),
            ).status_code
            == 403
        )
        assert (
            world.client.post(
                "/api/v1/platform/clinical/departments",
                headers=headers(key, HOSPITAL_A),
                json={"hospital_id": HOSPITAL_A, "department_name": "Unauthorized"},
            ).status_code
            == 403
        )

    # Unauthenticated -> 401
    assert world.client.get("/api/v1/platform/dashboard").status_code == 401
    assert world.client.get("/api/v1/platform/clinical/doctors").status_code == 401

    # SuperAdmin cannot access HospitalAdmin-only endpoints
    assert (
        world.client.get(
            "/api/v1/hospital/departments", headers=headers("superadmin", HOSPITAL_A)
        ).status_code
        == 403
    )
    assert (
        world.client.get(
            "/api/v1/hospital/audit-logs", headers=headers("superadmin", HOSPITAL_A)
        ).status_code
        == 403
    )

    # HospitalAdmin A only sees Hospital A audit events
    audit_a = world.client.get(
        "/api/v1/hospital/audit-logs", headers=headers("admin_a", HOSPITAL_A)
    )
    assert audit_a.status_code == 200
    items_a = audit_a.json()["items"]
    assert len(items_a) == 1
    assert items_a[0]["hospital_id"] == HOSPITAL_A
    assert items_a[0]["event_summary"] == "Hospital A dept"

    # HospitalAdmin A cannot query Hospital B audit logs
    assert (
        world.client.get(
            "/api/v1/hospital/audit-logs", headers=headers("admin_a", HOSPITAL_B)
        ).status_code
        == 403
    )


def test_superadmin_governance_roles_reports_settings_health_and_lifecycle(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, session_factory = platform_world
    hdr_super = headers("superadmin")

    with session_factory() as db:
        db.connection().exec_driver_sql(
            "INSERT INTO HospitalConfiguration (HospitalID, ConfigKey, ConfigValue) "
            "VALUES (1, 'TimeZone', 'Asia/Kolkata')"
        )
        db.connection().exec_driver_sql(
            "INSERT INTO Doctor (DoctorID, UserID, FirstName, LastName, "
            "ProfessionalRegistrationNo, DoctorStatus) "
            "VALUES (1, 10, 'Priya', 'Menon', 'LIC-1001', 'Active')"
        )
        db.connection().exec_driver_sql(
            "INSERT INTO HospitalDoctor (HospitalID, DoctorID, DoctorStatus) "
            "VALUES (1, 1, 'Active')"
        )
        db.connection().exec_driver_sql("INSERT INTO Patient (PatientID, UserID) VALUES (1, 11)")
        db.commit()

    # Dashboard includes expanded KPIs & analytics
    dash = world.client.get("/api/v1/platform/dashboard?days=14", headers=hdr_super)
    assert dash.status_code == 200
    dash_json = dash.json()
    assert dash_json["total_doctors"] == 1
    assert dash_json["active_doctors"] == 1
    assert dash_json["total_patients"] == 1
    assert len(dash_json["hospital_growth"]) == 14
    assert len(dash_json["user_registrations"]) == 14
    assert len(dash_json["hospital_status_distribution"]) == 4

    # Hospital detail includes doctors list, operational_stats, configuration_summary, audit_history
    detail = world.client.get("/api/v1/platform/hospitals/1", headers=hdr_super)
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["doctor_count"] == 1
    assert len(detail_json["doctors"]) == 1
    assert detail_json["doctors"][0]["professional_registration_no"] == "LIC-1001"
    assert detail_json["configuration_summary"]["TimeZone"] == "Asia/Kolkata"

    # Suspend hospital
    susp = world.client.post("/api/v1/platform/hospitals/2/suspend", headers=hdr_super)
    assert susp.status_code == 200
    assert susp.json()["hospital_status"] == "Suspended"

    # User detail, search by OID, suspend, block, activate
    by_oid = world.client.get("/api/v1/platform/users?search=staff-010", headers=hdr_super)
    assert by_oid.status_code == 200
    assert by_oid.json()["total"] == 1
    assert by_oid.json()["items"][0]["external_subject_id"] == "staff-010"

    user_detail = world.client.get("/api/v1/platform/users/10", headers=hdr_super)
    assert user_detail.status_code == 200
    assert user_detail.json()["user_id"] == 10
    assert user_detail.json()["doctor_id"] == 1

    susp_user = world.client.post(
        "/api/v1/platform/users/10/suspend",
        headers=hdr_super,
        json={"reason": "Routine compliance hold"},
    )
    assert susp_user.status_code == 200
    assert susp_user.json()["account_status"] == "Suspended"

    react_user = world.client.post("/api/v1/platform/users/10/activate", headers=hdr_super)
    assert react_user.status_code == 200
    assert react_user.json()["account_status"] == "Active"

    # Authorized role assignment on another user, plus self-modification & provider guards
    assign_role = world.client.post(
        "/api/v1/platform/users/10/roles",
        headers=hdr_super,
        json={"role_name": "Doctor"},
    )
    assert assign_role.status_code == 200
    assert "Doctor" in assign_role.json()["roles"]

    # Provider boundary: cannot assign Patient to EntraID account
    bad_role = world.client.post(
        "/api/v1/platform/users/10/roles",
        headers=hdr_super,
        json={"role_name": "Patient"},
    )
    assert bad_role.status_code == 422

    # Self-role modification is blocked (403) and self-deactivation is blocked (422)
    self_sa_revoke = world.client.delete(
        "/api/v1/platform/users/4/roles/SuperAdmin", headers=hdr_super
    )
    assert self_sa_revoke.status_code == 403
    self_sa_disable = world.client.post("/api/v1/platform/users/4/deactivate", headers=hdr_super)
    assert self_sa_disable.status_code == 422

    # Last SuperAdmin protection on a distinct SuperAdmin user when caller is not active in DB
    with session_factory() as db:
        db.connection().exec_driver_sql(
            "INSERT INTO UserAccount (UserID, ExternalSubjectID, Email, DisplayName) "
            "VALUES (20, 'sup-020', 'super20@mediconnect.local', 'Only Active Super')"
        )
        db.connection().exec_driver_sql("UPDATE UserRole SET IsActive = 0 WHERE UserID = 4")
        db.connection().exec_driver_sql("INSERT INTO UserRole (UserID, RoleID) VALUES (20, 1)")
        db.commit()
    last_sa_revoke = world.client.delete(
        "/api/v1/platform/users/20/roles/SuperAdmin", headers=hdr_super
    )
    assert last_sa_revoke.status_code == 422
    last_sa_disable = world.client.post("/api/v1/platform/users/20/deactivate", headers=hdr_super)
    assert last_sa_disable.status_code == 422
    with session_factory() as db:
        db.connection().exec_driver_sql("UPDATE UserRole SET IsActive = 1 WHERE UserID = 4")
        db.commit()

    # Assign then revoke HospitalAdmin membership
    assign = world.client.post(
        "/api/v1/platform/hospital-admins/memberships",
        headers=hdr_super,
        json={"hospital_id": 1, "user_id": 10},
    )
    assert assign.status_code == 201
    mid = assign.json()["membership_id"]
    rev = world.client.post(
        f"/api/v1/platform/hospital-admins/memberships/{mid}/revoke",
        headers=hdr_super,
    )
    assert rev.status_code == 200
    assert rev.json()["is_active"] is False

    # Roles, Reports, Settings, Notifications, System Health
    roles_res = world.client.get("/api/v1/platform/roles", headers=hdr_super)
    assert roles_res.status_code == 200
    assert any(r["role_name"] == "SuperAdmin" for r in roles_res.json()["roles"])
    assert len(roles_res.json()["role_assignments"]) >= 3

    rep_res = world.client.get("/api/v1/platform/reports?days=7", headers=hdr_super)
    assert rep_res.status_code == 200
    assert len(rep_res.json()["hospital_registrations"]) == 7

    set_res = world.client.get("/api/v1/platform/settings", headers=hdr_super)
    assert set_res.status_code == 200
    assert set_res.json()["self_assign_superadmin_allowed"] is False

    notif_res = world.client.get("/api/v1/platform/notifications", headers=hdr_super)
    assert notif_res.status_code == 200
    assert notif_res.json()["total"] >= 1

    health_res = world.client.get("/api/v1/platform/system-health", headers=hdr_super)
    assert health_res.status_code == 200
    h_json = health_res.json()
    assert h_json["api_status"] == "ok"
    assert h_json["database_status"] == "connected"
    assert h_json["database_latency_ms"] is not None
    assert h_json["schema_verification"]["tables_verified"] is True
    assert h_json["schema_verification"]["roles_verified"] is True
    assert h_json["auth_provider"]["mfa_required_for_workforce"] is True
    assert h_json["safe_environment"]["registered_modules_count"] >= 10
    assert len(h_json["services"]) >= 5


def test_clinical_directory_departments_doctors_affiliations_and_specializations(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, _ = platform_world
    hdr_super = headers("superadmin")

    # 1. Create canonical specializations
    s1 = world.client.post(
        "/api/v1/platform/specializations",
        headers=hdr_super,
        json={"specialization_name": "Cardiology"},
    )
    assert s1.status_code == 201
    spec_cardio_id = s1.json()["specialization_id"]

    s2 = world.client.post(
        "/api/v1/platform/specializations",
        headers=hdr_super,
        json={"specialization_name": "Neurology"},
    )
    assert s2.status_code == 201
    spec_neuro_id = s2.json()["specialization_id"]

    # Adopt Cardiology in Hospital 1 only (keeping global catalog separate from hospital adoption)
    adopt = world.client.post(
        f"/api/v1/platform/clinical/hospitals/{HOSPITAL_A}/specializations/{spec_cardio_id}/adopt",
        headers=hdr_super,
    )
    assert adopt.status_code == 200
    assert adopt.json()["adopted"] is True
    assert adopt.json()["hospital_is_active"] is True

    hosp_specs_a = world.client.get(
        f"/api/v1/platform/clinical/hospitals/{HOSPITAL_A}/specializations", headers=hdr_super
    )
    assert hosp_specs_a.status_code == 200
    assert hosp_specs_a.json()["adopted_count"] == 1

    # Toggle Hospital 1 adoption off without disabling global specialization
    toggle_off = world.client.post(
        f"/api/v1/platform/clinical/hospitals/{HOSPITAL_A}/specializations/{spec_cardio_id}/toggle",
        headers=hdr_super,
        json={"is_active": False},
    )
    assert toggle_off.status_code == 200
    assert toggle_off.json()["hospital_is_active"] is False
    assert toggle_off.json()["global_is_active"] is True

    # 2. Create Departments in Hospital A and Hospital B
    dept_a = world.client.post(
        "/api/v1/platform/clinical/departments",
        headers=hdr_super,
        json={
            "hospital_id": HOSPITAL_A,
            "department_name": "Cardiology Dept",
            "description": "Heart & vascular care",
        },
    )
    assert dept_a.status_code == 201
    dept_a_id = dept_a.json()["department_id"]

    # Duplicate department in same hospital -> 409
    dup_dept = world.client.post(
        "/api/v1/platform/clinical/departments",
        headers=hdr_super,
        json={"hospital_id": HOSPITAL_A, "department_name": "cardiology dept"},
    )
    assert dup_dept.status_code == 409

    # Same name in Hospital B -> allowed (hospital-scoped!)
    dept_b = world.client.post(
        "/api/v1/platform/clinical/departments",
        headers=hdr_super,
        json={"hospital_id": HOSPITAL_B, "department_name": "Cardiology Dept"},
    )
    assert dept_b.status_code == 201
    dept_b_id = dept_b.json()["department_id"]

    # Edit, archive, activate department
    dept_upd = world.client.patch(
        f"/api/v1/platform/clinical/departments/{dept_a_id}",
        headers=hdr_super,
        json={"description": "Interventional cardiology unit"},
    )
    assert dept_upd.status_code == 200
    assert dept_upd.json()["description"] == "Interventional cardiology unit"

    dept_arch = world.client.post(
        f"/api/v1/platform/clinical/departments/{dept_a_id}/archive", headers=hdr_super
    )
    assert dept_arch.status_code == 200
    assert dept_arch.json()["is_active"] is False

    dept_act = world.client.post(
        f"/api/v1/platform/clinical/departments/{dept_a_id}/activate", headers=hdr_super
    )
    assert dept_act.status_code == 200
    assert dept_act.json()["is_active"] is True

    # 3. Create Doctor with pending Entra identity & initial Hospital A affiliation
    doc_create = world.client.post(
        "/api/v1/platform/clinical/doctors",
        headers=hdr_super,
        json={
            "first_name": "Arjun",
            "last_name": "Nair",
            "professional_registration_no": "MCI-2026-991",
            "profile_summary": "Senior Interventional Cardiologist",
            "work_email": "arjun.nair@mediconnect.local",
            "is_online_enabled": True,
            "doctor_status": "Active",
            "hospital_id": HOSPITAL_A,
            "department_ids": [dept_a_id],
            "specialization_ids": [spec_cardio_id],
        },
    )
    assert doc_create.status_code == 201
    doc = doc_create.json()
    doc_id = doc["doctor_id"]
    doc_user_id = doc["user_id"]
    assert doc["identity_linked"] is False
    assert doc["account_status"] == "Pending"
    assert len(doc["affiliations"]) == 1
    assert len(doc["departments"]) == 1
    assert len(doc["specializations"]) == 1

    # Duplicate doctor registration number -> 409 (prevents duplicating doctors!)
    dup_doc = world.client.post(
        "/api/v1/platform/clinical/doctors",
        headers=hdr_super,
        json={
            "first_name": "Arjun",
            "last_name": "Nair",
            "professional_registration_no": "MCI-2026-991",
            "work_email": "arjun.dup@mediconnect.local",
        },
    )
    assert dup_doc.status_code == 409

    # Department A now has assigned doctor -> DELETE must be blocked (409)!
    dept_del_blocked = world.client.delete(
        f"/api/v1/platform/clinical/departments/{dept_a_id}", headers=hdr_super
    )
    assert dept_del_blocked.status_code == 409

    # Department detail shows assigned doctor and can_delete=False
    dept_detail = world.client.get(
        f"/api/v1/platform/clinical/departments/{dept_a_id}", headers=hdr_super
    )
    assert dept_detail.status_code == 200
    assert dept_detail.json()["can_delete"] is False
    assert len(dept_detail.json()["assigned_doctors"]) == 1

    # Multi-hospital affiliation WITHOUT duplicating doctor profile
    aff_b = world.client.post(
        f"/api/v1/platform/clinical/doctors/{doc_id}/affiliations",
        headers=hdr_super,
        json={"hospital_id": HOSPITAL_B, "doctor_status": "Active", "is_online_enabled": False},
    )
    assert aff_b.status_code == 201
    assert len(aff_b.json()["affiliations"]) == 2

    # Hospital isolation check: cannot assign Hospital B department under Hospital A endpoint!
    cross_dept = world.client.put(
        f"/api/v1/platform/clinical/doctors/{doc_id}/hospitals/{HOSPITAL_A}/departments",
        headers=hdr_super,
        json={"department_ids": [dept_b_id]},
    )
    assert cross_dept.status_code == 422

    # Assign specializations (add Neurology)
    upd_specs = world.client.put(
        f"/api/v1/platform/clinical/doctors/{doc_id}/specializations",
        headers=hdr_super,
        json={"specialization_ids": [spec_cardio_id, spec_neuro_id]},
    )
    assert upd_specs.status_code == 200
    assert len(upd_specs.json()["specializations"]) == 2

    # Restore fails before Entra OID is linked
    restore_fail = world.client.post(
        f"/api/v1/platform/clinical/doctors/{doc_id}/restore", headers=hdr_super
    )
    assert restore_fail.status_code == 422

    # Link verified Entra OID via People & Access endpoint, then block login & restore
    link_res = world.client.post(
        f"/api/v1/platform/users/{doc_user_id}/link-identity",
        headers=hdr_super,
        json={"external_subject_id": "oid-dr-arjun-001"},
    )
    assert link_res.status_code == 200
    assert link_res.json()["identity_linked"] is True

    block_res = world.client.post(
        f"/api/v1/platform/clinical/doctors/{doc_id}/block-login",
        headers=hdr_super,
        json={"reason": "Credential verification review"},
    )
    assert block_res.status_code == 200
    assert block_res.json()["account_status"] == "Disabled"

    restore_ok = world.client.post(
        f"/api/v1/platform/clinical/doctors/{doc_id}/restore", headers=hdr_super
    )
    assert restore_ok.status_code == 200
    assert restore_ok.json()["account_status"] == "Active"
    assert restore_ok.json()["doctor_status"] == "Active"

    # Doctor detail returns full profile, affiliations, schedule summary, and audit trail
    doc_detail = world.client.get(
        f"/api/v1/platform/clinical/doctors/{doc_id}", headers=hdr_super
    )
    assert doc_detail.status_code == 200
    assert doc_detail.json()["schedule_summary"]["total_slots"] == 0
    assert len(doc_detail.json()["audit_history"]) >= 4

    # Empty department B can be cleanly deleted (204)
    dept_b_del = world.client.delete(
        f"/api/v1/platform/clinical/departments/{dept_b_id}", headers=hdr_super
    )
    assert dept_b_del.status_code == 204
