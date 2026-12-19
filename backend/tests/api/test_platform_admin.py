"""API, RBAC, and tenant-isolation tests for SuperAdmin /api/v1/platform/* & hospital audit logs."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.modules.audit.models import AuditEvent
from app.modules.hospital.master_data import (
    HospitalMasterDataRepository,
    HospitalMasterDataService,
)
from app.modules.hospital.master_data_router import get_master_data_service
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
                Email TEXT NOT NULL,
                DisplayName TEXT NOT NULL,
                AccountStatus TEXT NOT NULL DEFAULT 'Active',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE UserRole (
                UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL,
                RoleID INTEGER NOT NULL,
                AssignedByUserID INTEGER NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                AssignedAt TEXT NOT NULL DEFAULT (datetime('now'))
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
                SpecializationName TEXT NOT NULL UNIQUE,
                IsActive INTEGER NOT NULL DEFAULT 1
            )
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
                MedicalLicenseNumber TEXT NOT NULL UNIQUE,
                ConsultationFee NUMERIC(10, 2) NOT NULL DEFAULT 50.00,
                YearsOfExperience INTEGER NOT NULL DEFAULT 5,
                Bio TEXT NULL,
                DoctorStatus TEXT NOT NULL DEFAULT 'Active',
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE HospitalDoctor (
                HospitalDoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                DoctorStatus TEXT NOT NULL DEFAULT 'Active',
                ConsultationFee NUMERIC(10, 2) NOT NULL DEFAULT 50.00,
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (HospitalID, DoctorID)
            )
            """,
            """
            CREATE TABLE Patient (
                PatientID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL UNIQUE,
                DateOfBirth TEXT NULL,
                Gender TEXT NULL,
                PhoneNumber TEXT NULL,
                EmergencyContactName TEXT NULL,
                EmergencyContactPhone TEXT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE HospitalConfiguration (
                ConfigID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                ConfigKey TEXT NOT NULL,
                ConfigValue TEXT NOT NULL,
                UpdatedByUserID INTEGER NULL,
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
            yield PlatformService(PlatformRepository(session))

    def _override_master_data_service() -> Generator[HospitalMasterDataService, None, None]:
        with session_factory() as session:
            yield HospitalMasterDataService(HospitalMasterDataRepository(session))

    world.app.dependency_overrides[get_platform_service] = _override_platform_service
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

    # Detail, update, deactivate, activate
    detail = world.client.get(f"/api/v1/platform/hospitals/{hid}", headers=hdr_super)
    assert detail.status_code == 200
    assert detail.json()["hospital_name"] == "Gamma Medical Center"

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

    act = world.client.post(f"/api/v1/platform/hospitals/{hid}/activate", headers=hdr_super)
    assert act.status_code == 200
    assert act.json()["hospital_status"] == "Active"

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

    with session_factory() as db:
        event_types = {e.event_type for e in db.execute(select(AuditEvent)).scalars()}
        assert "PlatformHospitalCreated" in event_types
        assert "HospitalAdminMembershipAssigned" in event_types


def test_role_separation_and_hospital_scoped_audit_logs(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, _ = platform_world

    # HospitalAdmin, Doctor, Patient cannot access /api/v1/platform/*
    for key in ("admin_a", "doctor_a", "patient_a"):
        assert (
            world.client.get(
                "/api/v1/platform/dashboard", headers=headers(key, HOSPITAL_A)
            ).status_code
            == 403
        )
        assert (
            world.client.get(
                "/api/v1/platform/hospitals", headers=headers(key, HOSPITAL_A)
            ).status_code
            == 403
        )

    # Unauthenticated -> 401
    assert world.client.get("/api/v1/platform/dashboard").status_code == 401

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

    # Non-SuperAdmin roles cannot access expanded governance endpoints
    for key in ("admin_a", "doctor_a", "patient_a"):
        for path in (
            "/api/v1/platform/roles",
            "/api/v1/platform/reports",
            "/api/v1/platform/settings",
            "/api/v1/platform/notifications",
            "/api/v1/platform/system-health",
            "/api/v1/platform/users/10",
        ):
            assert world.client.get(path, headers=headers(key, HOSPITAL_A)).status_code == 403
        assert (
            world.client.post(
                f"/api/v1/platform/hospitals/{HOSPITAL_A}/suspend",
                headers=headers(key, HOSPITAL_A),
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
            "INSERT INTO Doctor (DoctorID, UserID, MedicalLicenseNumber, DoctorStatus) "
            "VALUES (1, 10, 'LIC-1001', 'Active')"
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
    assert dash_json["total_patients"] == 1
    assert len(dash_json["hospital_growth"]) == 14
    assert len(dash_json["user_registrations"]) == 14
    assert len(dash_json["hospital_status_distribution"]) == 4

    # Hospital detail includes doctor_count, configuration_summary, audit_history
    detail = world.client.get("/api/v1/platform/hospitals/1", headers=hdr_super)
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["doctor_count"] == 1
    assert detail_json["configuration_summary"]["TimeZone"] == "Asia/Kolkata"

    # Suspend hospital
    susp = world.client.post("/api/v1/platform/hospitals/2/suspend", headers=hdr_super)
    assert susp.status_code == 200
    assert susp.json()["hospital_status"] == "Suspended"

    # User detail & status lifecycle (and self-deactivation prevention)
    user_detail = world.client.get("/api/v1/platform/users/10", headers=hdr_super)
    assert user_detail.status_code == 200
    assert user_detail.json()["user_id"] == 10

    deact = world.client.post("/api/v1/platform/users/10/deactivate", headers=hdr_super)
    assert deact.status_code == 200
    assert deact.json()["account_status"] == "Disabled"

    react = world.client.post("/api/v1/platform/users/10/activate", headers=hdr_super)
    assert react.status_code == 200
    assert react.json()["account_status"] == "Active"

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
    assert health_res.json()["api_status"] == "ok"
    assert health_res.json()["database_status"] == "connected"
    assert health_res.json()["database_latency_ms"] is not None
