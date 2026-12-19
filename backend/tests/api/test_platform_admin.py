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
                IdentityProvider TEXT NOT NULL DEFAULT 'MicrosoftEntraID',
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
