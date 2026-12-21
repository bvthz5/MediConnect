"""Real Microsoft SQL Server integration acceptance tests for SuperAdmin & Clinical Directory.

Targets ONLY a disposable SQL Server database (``MediConnect_SuperAdmin_ValTest``) on the
configured SQL Server instance, NEVER ``MediConnectDev``. Drops the disposable database in
module teardown so zero test databases or artifacts remain.

Covers Section 3 & Section 5 acceptance criteria:
- Hospital creation, update, activation, suspension, reactivation, deactivation, dependency guard
- Department creation, update, activation, archival, dependency-aware deletion
- Doctor creation, update, multi-hospital affiliations, department & specialization assignments
- Doctor lifecycle (suspend, block login, restore with linked OID)
- User role assignment & removal, last-SuperAdmin protection, self-modification block
- Identity linking, account activation, suspension & blocking
- Append-only audit event creation in SQL Server
- Cross-hospital access isolation (HospitalAdmin cannot access another hospital's data)
- SuperAdmin clinical directory access without bypassing patient-data privacy controls
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, pool, select, text
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.database.bootstrap import initialize_database_on_startup
from app.database.connection import create_database_engine
from app.database.session import get_db_session
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import Role, UserAccount, UserRole
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

DISPOSABLE_DB = "MediConnect_SuperAdmin_ValTest"
PROTECTED_DB = "MediConnectDev"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to run live SQL Server integration tests.",
)


def _disposable_settings() -> Settings:
    base = get_settings()
    assert DISPOSABLE_DB != PROTECTED_DB
    return base.model_copy(
        update={
            "db_name": DISPOSABLE_DB,
            "environment": "local",
            "auth_mode": "dev_mock",
            "dev_auth_allow_insecure_local": True,
            "db_auto_create": True,
            "db_auto_migrate": True,
            "db_auto_seed": True,
            "mediconnect_bootstrap_admin_enabled": False,
        }
    )


def _drop_disposable_db(settings: Settings) -> None:
    assert settings.db_name == DISPOSABLE_DB
    assert settings.db_name != PROTECTED_DB
    odbc_str = settings.build_bootstrap_odbc_connection_string(database="master")
    from urllib.parse import quote_plus

    engine = create_engine(
        f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}",
        isolation_level="AUTOCOMMIT",
        poolclass=pool.NullPool,
        future=True,
    )
    try:
        safe = DISPOSABLE_DB.replace("]", "]]")
        with engine.connect() as conn:
            conn.execute(
                text(
                    f"IF DB_ID('{DISPOSABLE_DB}') IS NOT NULL "
                    f"BEGIN "
                    f"ALTER DATABASE [{safe}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                    f"DROP DATABASE [{safe}]; "
                    f"END"
                )
            )
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def sqlserver_env() -> Generator[tuple[Settings, sessionmaker[Session]], None, None]:
    settings = _disposable_settings()
    _drop_disposable_db(settings)
    init_status = initialize_database_on_startup(settings)
    assert init_status.status == "ready"
    assert init_status.database_exists is True
    assert init_status.database_online is True

    engine = create_database_engine(settings)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    try:
        with session_factory() as db:
            row = db.execute(text("SELECT DB_NAME(), version_num FROM dbo.alembic_version")).one()
            assert str(row[0]) == DISPOSABLE_DB
            assert str(row[0]) != PROTECTED_DB
        yield settings, session_factory
    finally:
        engine.dispose()
        _drop_disposable_db(settings)


def _seed_superadmin(
    session_factory: sessionmaker[Session], *, oid: str, email: str, name: str
) -> int:
    with session_factory() as db:
        existing = db.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                UserAccount.external_subject_id == oid,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return int(existing.user_id)
        role_id = db.execute(
            select(Role.role_id).where(Role.role_name == RoleName.SUPER_ADMIN.value)
        ).scalar_one()
        user = UserAccount(
            identity_provider=IdentityProvider.ENTRA_ID.value,
            external_subject_id=oid,
            email=email,
            display_name=name,
            account_status=AccountStatus.ACTIVE.value,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.user_id, role_id=role_id, is_active=True))
        db.commit()
        return int(user.user_id)


def test_sqlserver_superadmin_acceptance_and_clinical_isolation(
    sqlserver_env: tuple[Settings, sessionmaker[Session]],
) -> None:
    settings, session_factory = sqlserver_env
    sa_oid = str(uuid.uuid4())
    sa_user_id = _seed_superadmin(
        session_factory,
        oid=sa_oid,
        email="superadmin.val@mediconnect.local",
        name="SQL Validation SuperAdmin",
    )

    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = _override_db

    sa_headers = {"Authorization": f"Bearer dev:superadmin:{sa_oid}:mfa"}

    with TestClient(app) as client:
        # 0. System Health against live SQL Server
        health = client.get("/api/v1/platform/system-health", headers=sa_headers)
        assert health.status_code == 200
        h_body = health.json()
        assert h_body["database_status"] == "connected"
        assert h_body["overall_status"] == "healthy"
        assert h_body["alembic_revision"] == h_body["alembic_head"]
        assert h_body["migration_status"] == "healthy"

        # 1. Hospital creation, update, activation, suspension, reactivation, deactivation
        h1_resp = client.post(
            "/api/v1/platform/hospitals",
            headers=sa_headers,
            json={
                "hospital_code": "SQL_H1",
                "hospital_name": "SQL Server General Hospital",
                "registration_number": "REG-SQL-001",
            },
        )
        assert h1_resp.status_code == 201
        h1_id = h1_resp.json()["hospital_id"]

        h2_resp = client.post(
            "/api/v1/platform/hospitals",
            headers=sa_headers,
            json={
                "hospital_code": "SQL_H2",
                "hospital_name": "SQL Server Metro Clinic",
                "registration_number": "REG-SQL-002",
            },
        )
        assert h2_resp.status_code == 201
        h2_id = h2_resp.json()["hospital_id"]

        upd = client.patch(
            f"/api/v1/platform/hospitals/{h1_id}",
            headers=sa_headers,
            json={"hospital_name": "SQL Server General Medical Center"},
        )
        assert upd.status_code == 200
        assert upd.json()["hospital_name"] == "SQL Server General Medical Center"

        assert (
            client.post(f"/api/v1/platform/hospitals/{h1_id}/activate", headers=sa_headers)
            .json()["hospital_status"]
            == "Active"
        )
        assert (
            client.post(f"/api/v1/platform/hospitals/{h2_id}/activate", headers=sa_headers)
            .json()["hospital_status"]
            == "Active"
        )
        assert (
            client.post(f"/api/v1/platform/hospitals/{h1_id}/suspend", headers=sa_headers)
            .json()["hospital_status"]
            == "Suspended"
        )
        assert (
            client.post(f"/api/v1/platform/hospitals/{h1_id}/reactivate", headers=sa_headers)
            .json()["hospital_status"]
            == "Active"
        )
        assert (
            client.post(f"/api/v1/platform/hospitals/{h2_id}/deactivate", headers=sa_headers)
            .json()["hospital_status"]
            == "Inactive"
        )
        assert (
            client.post(f"/api/v1/platform/hospitals/{h2_id}/reactivate", headers=sa_headers)
            .json()["hospital_status"]
            == "Active"
        )

        # 2. Department creation, update, activation, archival, dependency-aware deletion
        dept_resp = client.post(
            "/api/v1/platform/clinical/departments",
            headers=sa_headers,
            json={
                "hospital_id": h1_id,
                "department_name": "Cardiology",
                "description": "Heart & vascular care",
            },
        )
        assert dept_resp.status_code == 201
        dept_id = dept_resp.json()["department_id"]

        dept_temp = client.post(
            "/api/v1/platform/clinical/departments",
            headers=sa_headers,
            json={"hospital_id": h1_id, "department_name": "Temp Unit", "description": "Temp"},
        )
        assert dept_temp.status_code == 201
        temp_dept_id = dept_temp.json()["department_id"]

        assert (
            client.patch(
                f"/api/v1/platform/clinical/departments/{dept_id}",
                headers=sa_headers,
                json={"description": "Updated cardiology unit"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/platform/clinical/departments/{dept_id}/archive", headers=sa_headers
            ).json()["is_active"]
            is False
        )
        assert (
            client.post(
                f"/api/v1/platform/clinical/departments/{dept_id}/activate", headers=sa_headers
            ).json()["is_active"]
            is True
        )

        # 3. Specialization creation & hospital adoption
        spec_resp = client.post(
            "/api/v1/platform/specializations",
            headers=sa_headers,
            json={"specialization_name": "Interventional Cardiology"},
        )
        assert spec_resp.status_code == 201
        spec_id = spec_resp.json()["specialization_id"]

        adopt = client.post(
            f"/api/v1/platform/clinical/hospitals/{h1_id}/specializations/{spec_id}/adopt",
            headers=sa_headers,
        )
        assert adopt.status_code == 200

        # 4. Doctor creation, update, affiliations, department & specialization assignments
        doc_oid = str(uuid.uuid4())
        doc_resp = client.post(
            "/api/v1/platform/clinical/doctors",
            headers=sa_headers,
            json={
                "first_name": "Meera",
                "last_name": "Rao",
                "professional_registration_no": "MCI-SQL-101",
                "work_email": "meera.rao@sqlmed.local",
                "hospital_id": h1_id,
                "department_ids": [dept_id],
                "specialization_ids": [spec_id],
                "is_online_enabled": True,
            },
        )
        assert doc_resp.status_code == 201
        doc_id = doc_resp.json()["doctor_id"]
        doc_user_id = doc_resp.json()["user_id"]

        # Dependency-aware deletion check on department with assigned doctor -> 409 Conflict
        del_busy_dept = client.delete(
            f"/api/v1/platform/clinical/departments/{dept_id}",
            headers=sa_headers,
        )
        assert del_busy_dept.status_code == 409

        # Empty department deletes cleanly -> 204
        del_empty_dept = client.delete(
            f"/api/v1/platform/clinical/departments/{temp_dept_id}",
            headers=sa_headers,
        )
        assert del_empty_dept.status_code == 204

        # Update doctor & add second hospital affiliation without duplicating doctor
        assert (
            client.patch(
                f"/api/v1/platform/clinical/doctors/{doc_id}",
                headers=sa_headers,
                json={"profile_summary": "Senior interventional cardiologist"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/platform/clinical/doctors/{doc_id}/affiliations",
                headers=sa_headers,
                json={"hospital_id": h2_id, "doctor_status": "Active", "is_online_enabled": True},
            ).status_code
            == 201
        )
        assert (
            client.put(
                f"/api/v1/platform/clinical/doctors/{doc_id}/specializations",
                headers=sa_headers,
                json={"specialization_ids": [spec_id]},
            ).status_code
            == 200
        )
        assert (
            client.put(
                f"/api/v1/platform/clinical/doctors/{doc_id}/hospitals/{h1_id}/departments",
                headers=sa_headers,
                json={"department_ids": [dept_id]},
            ).status_code
            == 200
        )

        # Doctor suspend, block-login, link identity, restore
        assert (
            client.post(
                f"/api/v1/platform/clinical/doctors/{doc_id}/suspend", headers=sa_headers
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/platform/clinical/doctors/{doc_id}/block-login", headers=sa_headers
            ).status_code
            == 200
        )
        # Restore requires linked Entra OID
        assert (
            client.post(
                f"/api/v1/platform/clinical/doctors/{doc_id}/restore", headers=sa_headers
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/platform/users/{doc_user_id}/link-identity",
                headers=sa_headers,
                json={"external_subject_id": doc_oid},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/platform/clinical/doctors/{doc_id}/restore", headers=sa_headers
            ).status_code
            == 200
        )

        # 5. User role assignment & removal, last-SuperAdmin protection, account block/activate
        admin_oid = str(uuid.uuid4())
        invite = client.post(
            "/api/v1/platform/hospital-admins/invitations",
            headers=sa_headers,
            json={
                "hospital_id": h1_id,
                "full_name": "H1 Admin",
                "work_email": f"{admin_oid}@mediconnect.local",
            },
        )
        assert invite.status_code == 201
        admin_user_id = invite.json()["membership"]["user_id"]
        admin_membership_id = invite.json()["membership"]["membership_id"]

        # Manual frontend OID linking is blocked (403); simulate Graph-persisted guest OID
        # and verify automatic Entra OID-matched redemption via /api/v1/identity/invitations/accept
        assert (
            client.post(
                f"/api/v1/platform/hospital-admins/memberships/{admin_membership_id}/link-identity",
                headers=sa_headers,
                json={"external_subject_id": admin_oid},
            ).status_code
            == 403
        )
        from app.modules.hospital.models import HospitalAdminInvitation

        with session_factory() as db:
            inv_row = db.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.membership_id == admin_membership_id
                )
            ).scalar_one()
            inv_row.invited_user_entra_oid = admin_oid
            inv_row.invitation_status = "Pending"
            inv_row.delivery_status = "invitation_created"
            db.commit()

        accept_res = client.post(
            "/api/v1/identity/invitations/accept",
            headers={"Authorization": f"Bearer dev:hospitaladmin:{admin_oid}:mfa"},
        )
        assert accept_res.status_code == 200
        assert accept_res.json()["invitation_status"] == "Accepted"

        # Assign & remove Doctor role on admin user; SuperAdmin escalation is blocked (403)
        assert (
            client.post(
                f"/api/v1/platform/users/{admin_user_id}/roles",
                headers=sa_headers,
                json={"role_name": "SuperAdmin"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/platform/users/{admin_user_id}/roles",
                headers=sa_headers,
                json={"role_name": "Doctor"},
            ).status_code
            == 200
        )
        assert (
            client.delete(
                f"/api/v1/platform/users/{admin_user_id}/roles/Doctor",
                headers=sa_headers,
            ).status_code
            == 200
        )

        # Self-modification / last-SuperAdmin protection
        assert (
            client.delete(
                f"/api/v1/platform/users/{sa_user_id}/roles/SuperAdmin",
                headers=sa_headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/platform/users/{sa_user_id}/deactivate",
                headers=sa_headers,
            ).status_code
            == 422
        )

        # Cross-hospital isolation: H1 HospitalAdmin can read H1 departments, NOT H2!
        h1_admin_headers = {
            "Authorization": f"Bearer dev:hospitaladmin:{admin_oid}:mfa",
            "X-Hospital-ID": str(h1_id),
        }
        assert (
            client.get("/api/v1/hospital/departments", headers=h1_admin_headers).status_code == 200
        )
        h2_cross = client.get(
            "/api/v1/hospital/departments",
            headers={
                "Authorization": f"Bearer dev:hospitaladmin:{admin_oid}:mfa",
                "X-Hospital-ID": str(h2_id),
            },
        )
        assert h2_cross.status_code == 403

        # SuperAdmin cannot call HospitalAdmin tenant endpoints or patient PHI endpoints
        assert (
            client.get(
                "/api/v1/hospital/departments",
                headers={**sa_headers, "X-Hospital-ID": str(h1_id)},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/patients/me", headers=sa_headers).status_code == 403

        # Block & reactivate user
        assert (
            client.post(
                f"/api/v1/platform/users/{admin_user_id}/block", headers=sa_headers
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/platform/users/{admin_user_id}/activate", headers=sa_headers
            ).status_code
            == 200
        )

        # Verify audit events persisted in SQL Server dbo.AuditEvent
        audit_resp = client.get("/api/v1/platform/audit-logs?page_size=100", headers=sa_headers)
        assert audit_resp.status_code == 200
        event_types = {e["event_type"] for e in audit_resp.json()["items"]}
        assert "PlatformHospitalCreated" in event_types
        assert "PlatformDepartmentCreated" in event_types
        assert "PlatformDoctorCreated" in event_types
        assert "PlatformUserRoleAssigned" in event_types
        assert "PlatformUserBlocked" in event_types

    with session_factory() as db:
        total_audits = db.execute(select(AuditEvent)).scalars().all()
        assert len(total_audits) >= 10
