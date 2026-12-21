"""API and tenant-isolation tests for Hospital Master Data (Departments & Specializations)."""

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
from app.modules.hospital.models import Specialization
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers


@pytest.fixture()
def master_data_world(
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

    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    world = TwoHospitalWorld(test_settings)

    def _override_service() -> Generator[HospitalMasterDataService, None, None]:
        with session_factory() as session:
            yield HospitalMasterDataService(HospitalMasterDataRepository(session))

    world.app.dependency_overrides[get_master_data_service] = _override_service
    try:
        yield world, session_factory
    finally:
        world.app.dependency_overrides.clear()
        engine.dispose()


def test_department_crud_search_filter_pagination_and_audit(
    master_data_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, session_factory = master_data_world
    hdr_a = headers("admin_a", HOSPITAL_A)

    # Create 3 departments
    c1 = world.client.post(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        json={"department_name": "Cardiology", "description": "Heart care"},
    )
    c2 = world.client.post(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        json={"department_name": "Neurology", "description": "Brain and nerve care"},
    )
    c3 = world.client.post(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        json={"department_name": "Orthopedics", "description": "Bone and joint care"},
    )
    assert c1.status_code == 201
    assert c2.status_code == 201
    assert c3.status_code == 201
    dept_id = c1.json()["department_id"]

    # Duplicate department in same hospital (case-insensitive) -> 409 Conflict
    dup = world.client.post(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        json={"department_name": "  cardiology  "},
    )
    assert dup.status_code == 409

    # View details
    detail = world.client.get(f"/api/v1/hospital/departments/{dept_id}", headers=hdr_a)
    assert detail.status_code == 200
    assert detail.json()["department_name"] == "Cardiology"

    # Update
    upd = world.client.patch(
        f"/api/v1/hospital/departments/{dept_id}",
        headers=hdr_a,
        json={"description": "Interventional cardiology"},
    )
    assert upd.status_code == 200
    assert upd.json()["description"] == "Interventional cardiology"

    # Deactivate & Activate
    deact = world.client.post(f"/api/v1/hospital/departments/{dept_id}/deactivate", headers=hdr_a)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Filter inactive & search
    filtered = world.client.get(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        params={"is_active": "false", "search": "cardio"},
    )
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["total"] == 1
    assert body["active_count"] == 2
    assert body["inactive_count"] == 1
    assert body["items"][0]["department_id"] == dept_id

    # Reactivate
    act = world.client.post(f"/api/v1/hospital/departments/{dept_id}/activate", headers=hdr_a)
    assert act.status_code == 200
    assert act.json()["is_active"] is True

    # Pagination & sorting
    page1 = world.client.get(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        params={"page": 1, "page_size": 2, "sort_by": "department_name", "sort_dir": "desc"},
    )
    assert page1.status_code == 200
    p1 = page1.json()
    assert p1["total"] == 3
    assert p1["total_pages"] == 2
    assert [d["department_name"] for d in p1["items"]] == ["Orthopedics", "Neurology"]

    # Audit events recorded with hospital_id = HOSPITAL_A
    with session_factory() as db:
        events = list(
            db.execute(select(AuditEvent).order_by(AuditEvent.audit_event_id.asc())).scalars()
        )
    event_types = [e.event_type for e in events]
    assert "DepartmentCreated" in event_types
    assert "DepartmentUpdated" in event_types
    assert "DepartmentDeactivated" in event_types
    assert "DepartmentActivated" in event_types
    assert all(e.hospital_id == HOSPITAL_A for e in events)


def test_specialization_crud_catalogue_reuse_and_tenant_isolation(
    master_data_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, session_factory = master_data_world
    hdr_a = headers("admin_a", HOSPITAL_A)
    hdr_b = headers("admin_b", HOSPITAL_B)

    # SuperAdmin global catalogue contains Cardiology & Pediatrics
    # (HospitalAdmin cannot invent new global entries)
    with session_factory() as db:
        cardio = Specialization(specialization_name="Cardiology", is_active=True)
        peds = Specialization(specialization_name="Pediatrics", is_active=True)
        db.add_all([cardio, peds])
        db.commit()
        cardio_id = cardio.specialization_id
        peds_id = peds.specialization_id

    # Creating a hospital-local specialization stays scoped to Hospital A
    local_a = world.client.post(
        "/api/v1/hospital/specializations",
        headers=hdr_a,
        json={"specialization_name": "InventedByHospitalAdmin"},
    )
    assert local_a.status_code == 201
    assert local_a.json()["source_type"] == "HospitalLocal"

    # Adopting unknown global specialization ID -> 404
    unknown = world.client.post(
        "/api/v1/hospital/specializations",
        headers=hdr_a,
        json={"specialization_id": 999999},
    )
    assert unknown.status_code == 404

    # Hospital A adopts Cardiology from global catalogue by specialization_id
    add_a = world.client.post(
        "/api/v1/hospital/specializations",
        headers=hdr_a,
        json={"specialization_id": cardio_id},
    )
    assert add_a.status_code == 201
    spec_id = add_a.json()["specialization_id"]
    assert add_a.json()["hospital_id"] == HOSPITAL_A

    # Duplicate local/global name conflict in Hospital A -> 409
    dup_a = world.client.post(
        "/api/v1/hospital/specializations",
        headers=hdr_a,
        json={"specialization_name": "cardiology"},
    )
    assert dup_a.status_code == 409

    # Hospital B adopts Cardiology -> reuses global Specialization row, creates separate mapping
    add_b = world.client.post(
        "/api/v1/hospital/specializations",
        headers=hdr_b,
        json={"specialization_id": cardio_id},
    )
    assert add_b.status_code == 201
    assert add_b.json()["specialization_id"] == spec_id
    assert add_b.json()["hospital_id"] == HOSPITAL_B

    # Deactivating in Hospital A does NOT deactivate Hospital B
    deact_a = world.client.post(
        f"/api/v1/hospital/specializations/{spec_id}/deactivate", headers=hdr_a
    )
    assert deact_a.status_code == 200
    assert deact_a.json()["is_active"] is False

    list_b = world.client.get("/api/v1/hospital/specializations", headers=hdr_b)
    assert list_b.status_code == 200
    assert list_b.json()["items"][0]["is_active"] is True

    # Hospital B adopts Pediatrics; Hospital A cannot view or toggle it
    add_b2 = world.client.post(
        "/api/v1/hospital/specializations",
        headers=hdr_b,
        json={"specialization_id": peds_id},
    )
    assert add_b2.status_code == 201
    ped_id = add_b2.json()["specialization_id"]

    cross_get = world.client.get(f"/api/v1/hospital/specializations/{ped_id}", headers=hdr_a)
    assert cross_get.status_code == 404
    cross_deact = world.client.post(
        f"/api/v1/hospital/specializations/{ped_id}/deactivate", headers=hdr_a
    )
    assert cross_deact.status_code == 404

    with session_factory() as db:
        specs = list(db.execute(select(Specialization)).scalars())
        assert len(specs) == 3
        assert sum(1 for s in specs if s.source_type == "Global") == 2


def test_department_cross_hospital_isolation_and_rbac_enforced(
    master_data_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, _ = master_data_world
    hdr_a = headers("admin_a", HOSPITAL_A)
    hdr_b = headers("admin_b", HOSPITAL_B)

    created_b = world.client.post(
        "/api/v1/hospital/departments",
        headers=hdr_b,
        json={"department_name": "Oncology"},
    )
    assert created_b.status_code == 201
    dept_b_id = created_b.json()["department_id"]

    # Same department name allowed in Hospital A
    created_a = world.client.post(
        "/api/v1/hospital/departments",
        headers=hdr_a,
        json={"department_name": "Oncology"},
    )
    assert created_a.status_code == 201
    assert created_a.json()["hospital_id"] == HOSPITAL_A

    # Admin A cannot read, patch, or toggle Hospital B's department
    assert (
        world.client.get(f"/api/v1/hospital/departments/{dept_b_id}", headers=hdr_a).status_code
        == 404
    )
    assert (
        world.client.patch(
            f"/api/v1/hospital/departments/{dept_b_id}",
            headers=hdr_a,
            json={"description": "Tamper"},
        ).status_code
        == 404
    )
    assert (
        world.client.post(
            f"/api/v1/hospital/departments/{dept_b_id}/deactivate", headers=hdr_a
        ).status_code
        == 404
    )

    # Admin A cannot select Hospital B header
    assert (
        world.client.get(
            "/api/v1/hospital/departments", headers=headers("admin_a", HOSPITAL_B)
        ).status_code
        == 403
    )

    # Non-admin roles and missing MFA are rejected
    for key in ("doctor_a", "patient_a", "superadmin", "admin_a_no_mfa"):
        assert (
            world.client.get(
                "/api/v1/hospital/departments", headers=headers(key, HOSPITAL_A)
            ).status_code
            == 403
        )
        assert (
            world.client.get(
                "/api/v1/hospital/specializations", headers=headers(key, HOSPITAL_A)
            ).status_code
            == 403
        )

    # Unauthenticated rejected
    assert world.client.get("/api/v1/hospital/departments").status_code == 401
