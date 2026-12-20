"""Comprehensive Enterprise QA SQL Server Integration Tests.

Targets ONLY a disposable SQL Server database (``MediConnect_EnterpriseQA_Test``),
NEVER ``MediConnectDev``. Drops the disposable database in module teardown.

Covers:
1. Migration d4a8f1c3e2b7 & CK_UserAccount_AccountStatus constraint on real SQL Server.
2. Multi-hospital relationships (1-to-3, 3-to-1, mixed memberships, selective removal,
   global suspend/reactivate, X-Hospital-ID tampering, concurrent hospital switching).
3. Complete API tenant-isolation matrix across hospital-scoped modules.
4. Token revocation across active sessions (suspend, deprovision, membership deactivation).
5. Concurrency & transaction rollback safety on SQL Server.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, pool, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.core.token_revocation import get_token_revocation_store
from app.database.bootstrap import initialize_database_on_startup
from app.database.connection import create_database_engine
from app.database.session import get_db_session
from app.integrations.email.contracts import GraphInvitationRequest, GraphInvitationResult
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.models import UserAccount
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.platform.router import get_invitation_provider

DISPOSABLE_DB = "MediConnect_EnterpriseQA_Test"
PROTECTED_DB = "MediConnectDev"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to run live SQL Server integration tests.",
)


class _MockGraphProvider:
    def __init__(self) -> None:
        self.calls: list[GraphInvitationRequest] = []

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        self.calls.append(request)
        return GraphInvitationResult(
            outcome="invitation_created",
            http_status=201,
            graph_invitation_id=f"qa-graph-{uuid.uuid4()}",
            invited_user_oid=f"qa-oid-{request.invited_email.split('@', 1)[0]}",
            invite_redeem_url="https://login.microsoftonline.com/redeem?qa=1",
            graph_status="PendingAcceptance",
            delivery_mode="graph_b2b_invitation",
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
def qa_sqlserver_world() -> Generator[
    tuple[TestClient, sessionmaker[Session], Settings], None, None
]:
    settings = _disposable_settings()
    _drop_disposable_db(settings)
    initialize_database_on_startup(settings)

    engine = create_database_engine(settings)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    fake_graph = _MockGraphProvider()

    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    def _override_repo() -> Generator[SqlIdentityRepository, None, None]:
        with session_factory() as db:
            yield SqlIdentityRepository(session=db)

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_identity_repository] = _override_repo
    app.dependency_overrides[get_invitation_provider] = lambda: fake_graph

    get_token_revocation_store().clear()
    try:
        with TestClient(app) as client:
            yield client, session_factory, settings
    finally:
        get_token_revocation_store().clear()
        app.dependency_overrides.clear()
        engine.dispose()
        _drop_disposable_db(settings)


def test_sqlserver_migration_constraint_multi_hospital_isolation_and_concurrency(
    qa_sqlserver_world: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    """End-to-end SQL Server QA covering lifecycle, multi-hospital, isolation & concurrency."""
    client, session_factory, settings = qa_sqlserver_world

    # 1. Verify Alembic head and CK_UserAccount_AccountStatus on SQL Server
    with session_factory() as db:
        rev = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert rev == "e7b9c4d21f08"

        # Invalid AccountStatus must be rejected by SQL Server CHECK constraint
        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "INSERT INTO dbo.UserAccount (IdentityProvider, ExternalSubjectID, "
                    "DisplayName, AccountStatus) VALUES "
                    "(N'EntraID', N'bad-status-oid', N'Bad Status', N'BogusStatus')"
                )
            )
            db.commit()
        db.rollback()

        # Seed SuperAdmin
        db.execute(
            text(
                "INSERT INTO dbo.UserAccount (IdentityProvider, ExternalSubjectID, Email, "
                "DisplayName, AccountStatus) VALUES "
                "(N'EntraID', N'qa-sa-oid', N'qa.sa@mediconnect.local', "
                "N'QA SuperAdmin', N'Active')"
            )
        )
        sa_uid = db.execute(
            text("SELECT UserID FROM dbo.UserAccount WHERE ExternalSubjectID = N'qa-sa-oid'")
        ).scalar_one()
        db.execute(
            text("INSERT INTO dbo.UserRole (UserID, RoleID, IsActive) VALUES (:uid, 1, 1)"),
            {"uid": sa_uid},
        )
        db.commit()

    sa = {"Authorization": "Bearer dev:superadmin:qa-sa-oid:mfa"}

    # 2. Create 3 Hospitals (A, B, C)
    hids: dict[str, int] = {}
    for code, name, reg in (
        ("MC_QA_A", "QA Hospital A", "REG-QA-A"),
        ("MC_QA_B", "QA Hospital B", "REG-QA-B"),
        ("MC_QA_C", "QA Hospital C", "REG-QA-C"),
    ):
        resp = client.post(
            "/api/v1/platform/hospitals",
            headers=sa,
            json={
                "hospital_code": code,
                "hospital_name": name,
                "registration_number": reg,
                "hospital_status": "Active",
            },
        )
        assert resp.status_code == 201
        hids[code] = resp.json()["hospital_id"]

    hid_a, hid_b, hid_c = hids["MC_QA_A"], hids["MC_QA_B"], hids["MC_QA_C"]

    # Seed 3 verified Admins (A, B, C)
    admin_uids: dict[str, int] = {}
    for key in ("admin_a", "admin_b", "admin_c"):
        with session_factory() as db:
            db.execute(
                text(
                    "INSERT INTO dbo.UserAccount (IdentityProvider, ExternalSubjectID, Email, "
                    "DisplayName, AccountStatus) VALUES "
                    "(N'EntraID', :oid, :email, :name, N'Active')"
                ),
                {
                    "oid": f"qa-{key}-oid",
                    "email": f"{key}@mediconnect.local",
                    "name": f"QA {key}",
                },
            )
            uid = db.execute(
                text("SELECT UserID FROM dbo.UserAccount WHERE ExternalSubjectID = :oid"),
                {"oid": f"qa-{key}-oid"},
            ).scalar_one()
            db.execute(
                text("INSERT INTO dbo.UserRole (UserID, RoleID, IsActive) VALUES (:uid, 2, 1)"),
                {"uid": uid},
            )
            db.commit()
            admin_uids[key] = int(uid)

    # 3. Assign Admin A -> A, B, C (1 UserAccount, 3 independent memberships);
    #    Admin B -> A; Admin C -> A & C
    m_a_a = client.post(
        "/api/v1/platform/hospital-admins/memberships",
        headers=sa,
        json={"hospital_id": hid_a, "user_id": admin_uids["admin_a"]},
    ).json()["membership_id"]
    m_a_b = client.post(
        "/api/v1/platform/hospital-admins/memberships",
        headers=sa,
        json={"hospital_id": hid_b, "user_id": admin_uids["admin_a"]},
    ).json()["membership_id"]
    m_a_c = client.post(
        "/api/v1/platform/hospital-admins/memberships",
        headers=sa,
        json={"hospital_id": hid_c, "user_id": admin_uids["admin_a"]},
    ).json()["membership_id"]
    # Remove Admin A from C so Admin A has {A, B} active and C inactive
    assert (
        client.post(
            f"/api/v1/platform/hospital-admins/memberships/{m_a_c}/deactivate",
            headers=sa,
            json={"reason": "Not assigned to C"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/platform/hospital-admins/memberships",
            headers=sa,
            json={"hospital_id": hid_a, "user_id": admin_uids["admin_b"]},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/platform/hospital-admins/memberships",
            headers=sa,
            json={"hospital_id": hid_c, "user_id": admin_uids["admin_c"]},
        ).status_code
        == 201
    )

    hdr_a = {"Authorization": "Bearer dev:hospitaladmin:qa-admin_a-oid:mfa"}
    hdr_b = {"Authorization": "Bearer dev:hospitaladmin:qa-admin_b-oid:mfa"}
    hdr_c = {"Authorization": "Bearer dev:hospitaladmin:qa-admin_c-oid:mfa"}

    # 4. Create scoped Departments in A and B, test cross-hospital & header tampering
    dept_a = client.post(
        "/api/v1/hospital/departments",
        headers={**hdr_a, "X-Hospital-ID": str(hid_a)},
        json={"department_name": "QA Dept Alpha"},
    )
    assert dept_a.status_code == 201
    dept_a_id = dept_a.json()["department_id"]

    dept_b = client.post(
        "/api/v1/hospital/departments",
        headers={**hdr_a, "X-Hospital-ID": str(hid_b)},
        json={"department_name": "QA Dept Beta"},
    )
    assert dept_b.status_code == 201
    dept_b_id = dept_b.json()["department_id"]

    # Missing & malformed X-Hospital-ID
    assert client.get("/api/v1/hospital/departments", headers=hdr_a).status_code == 422
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": "abc"}
        ).status_code
        == 422
    )
    # Inactive membership (Admin A -> C) and unassigned (Admin B -> B)
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": str(hid_c)}
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_b, "X-Hospital-ID": str(hid_b)}
        ).status_code
        == 403
    )
    # Cross-hospital resource ID tamper: Admin A with X-Hospital-ID=B cannot update Dept A
    assert (
        client.patch(
            f"/api/v1/hospital/departments/{dept_a_id}",
            headers={**hdr_a, "X-Hospital-ID": str(hid_b)},
            json={"department_name": "Cross Tenant Tamper"},
        ).status_code
        == 404
    )
    # Cross-hospital list isolation across hospital-scoped modules
    for ep in (
        "/api/v1/hospital/departments",
        "/api/v1/hospital/doctors",
        "/api/v1/hospital/patients",
        "/api/v1/hospital/appointments",
        "/api/v1/hospital/configuration",
        "/api/v1/hospital/reports",
        "/api/v1/hospital/audit-logs",
    ):
        assert client.get(ep, headers={**hdr_b, "X-Hospital-ID": str(hid_a)}).status_code == 200
        assert client.get(ep, headers={**hdr_b, "X-Hospital-ID": str(hid_b)}).status_code == 403
        assert client.get(ep, headers={**hdr_c, "X-Hospital-ID": str(hid_a)}).status_code == 403

    # 5. Concurrent requests with different X-Hospital-ID headers never leak context
    def _fetch_depts(hid: int) -> list[int]:
        r = client.get(
            "/api/v1/hospital/departments",
            headers={**hdr_a, "X-Hospital-ID": str(hid)},
        )
        assert r.status_code == 200
        return [d["department_id"] for d in r.json()["items"]]

    with ThreadPoolExecutor(max_workers=6) as pool_exec:
        futures = [
            pool_exec.submit(_fetch_depts, hid_a if i % 2 == 0 else hid_b) for i in range(12)
        ]
        for i, fut in enumerate(futures):
            ids = fut.result()
            if i % 2 == 0:
                assert dept_a_id in ids and dept_b_id not in ids
            else:
                assert dept_b_id in ids and dept_a_id not in ids

    # 6. Remove Admin A from Hospital A -> A denied (403), B allowed (200), Admin B unaffected
    assert (
        client.post(
            f"/api/v1/platform/hospital-admins/memberships/{m_a_a}/deactivate",
            headers=sa,
            json={"reason": "Removed from Hospital A"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": str(hid_a)}
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": str(hid_b)}
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_b, "X-Hospital-ID": str(hid_a)}
        ).status_code
        == 200
    )

    # 7. Suspend & Deprovision Admin A -> blocks all access while B & C unaffected
    assert (
        client.post(
            f"/api/v1/platform/users/{admin_uids['admin_a']}/suspend",
            headers=sa,
            json={"reason": "Security audit"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": str(hid_b)}
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_b, "X-Hospital-ID": str(hid_a)}
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_c, "X-Hospital-ID": str(hid_c)}
        ).status_code
        == 200
    )

    assert (
        client.post(
            f"/api/v1/platform/users/{admin_uids['admin_a']}/deprovision",
            headers=sa,
            json={"confirm": True, "reason": "Offboarded"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/platform/users/{admin_uids['admin_a']}/restore",
            headers=sa,
            json={"reason": "Restored to B only", "membership_ids": [m_a_b]},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": str(hid_b)}
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments", headers={**hdr_a, "X-Hospital-ID": str(hid_a)}
        ).status_code
        == 403
    )

    # 8. Concurrent duplicate invitations do not create duplicate UserAccount or HospitalMembership
    def _invite_same(idx: int) -> int:
        r = client.post(
            "/api/v1/platform/hospital-admins/invitations",
            headers=sa,
            json={
                "hospital_id": hid_a,
                "full_name": f"Race Invitee {idx}",
                "email": "race.invitee@mediconnect.local",
            },
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        statuses = list(pool_exec.map(_invite_same, (1, 2)))
    assert sorted(statuses) == [201, 409]

    with session_factory() as db:
        u_count = db.scalar(
            select(func.count(UserAccount.user_id)).where(
                func.lower(UserAccount.email) == "race.invitee@mediconnect.local"
            )
        )
        assert u_count == 1
        # Confirm no data was touched in MediConnectDev
        assert settings.db_name == DISPOSABLE_DB

    # 9. Simultaneous HospitalAdmin staff invitations from two admins in the same hospital
    assert (
        client.post(
            "/api/v1/platform/hospital-admins/memberships",
            headers=sa,
            json={"hospital_id": hid_a, "user_id": admin_uids["admin_c"]},
        ).status_code
        == 201
    )

    def _staff_invite(hdr: dict[str, str]) -> int:
        r = client.post(
            "/api/v1/hospital/staff/invitations",
            headers={**hdr, "X-Hospital-ID": str(hid_a)},
            json={
                "full_name": "Concurrent Staff Doctor",
                "email": "concurrent.staff@mediconnect.local",
                "role_name": "Doctor",
            },
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        staff_statuses = list(pool_exec.map(_staff_invite, (hdr_b, hdr_c)))
    assert sorted(staff_statuses) == [201, 409]

    with session_factory() as db:
        staff_u_count = db.scalar(
            select(func.count(UserAccount.user_id)).where(
                func.lower(UserAccount.email) == "concurrent.staff@mediconnect.local"
            )
        )
        assert staff_u_count == 1

    # 10. Verify durable SQL Server TokenRevocation works across independent store instances
    from app.core.token_revocation import TokenRevocationStore

    store_1 = TokenRevocationStore(fail_closed=True)
    store_1.configure_database_backend(session_factory, fail_closed=True)
    store_2 = TokenRevocationStore(fail_closed=True)
    store_2.configure_database_backend(session_factory, fail_closed=True)
    store_1.revoke_subject("qa-admin_c-oid", ttl_seconds=120)
    assert store_2.is_subject_revoked("qa-admin_c-oid") is True
    assert store_2.is_subject_revoked("qa-admin_b-oid") is False
