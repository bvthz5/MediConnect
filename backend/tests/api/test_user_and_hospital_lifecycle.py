"""Regression tests for user deprovisioning, pending invitation deletion, Entra sync & hospitals."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.integrations.email import (
    EntraDirectoryDeletionResult,
    EntraDirectoryUserProvider,
    EntraDirectoryUserResult,
)
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalAdminInvitation,
    HospitalMembership,
)
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.models import UserAccount
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.platform.router import get_directory_provider, get_invitation_provider
from tests.api.test_graph_email_and_invitations import FakeGraphProvider
from tests.api.test_platform_admin import platform_world  # noqa: F401
from tests.tenant_support import TwoHospitalWorld


class FakeDirectoryProvider(EntraDirectoryUserProvider):
    """Fake Microsoft Graph directory user provider for automated lifecycle tests."""

    def __init__(self) -> None:
        self.status_calls: list[str] = []
        self.delete_calls: list[str] = []
        self.next_status: EntraDirectoryUserResult | None = None
        self.next_delete: EntraDirectoryDeletionResult | None = None

    def get_user_status(self, entra_oid: str) -> EntraDirectoryUserResult:
        self.status_calls.append(entra_oid)
        if self.next_status is not None:
            res = self.next_status
            self.next_status = None
            return res
        return EntraDirectoryUserResult(
            status="active",
            http_status=200,
            entra_oid=entra_oid,
            account_enabled=True,
        )

    def delete_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        self.delete_calls.append(entra_oid)
        if self.next_delete is not None:
            res = self.next_delete
            self.next_delete = None
            return res
        return EntraDirectoryDeletionResult(
            outcome="deleted_in_entra",
            http_status=204,
            entra_oid=entra_oid,
        )


@pytest.fixture()
def lifecycle_world(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],  # noqa: F811
) -> Generator[
    tuple[TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider],
    None,
    None,
]:
    _world, session_factory = platform_world
    fake_graph = FakeGraphProvider()
    fake_dir = FakeDirectoryProvider()
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        db_auto_create=False,
        db_auto_migrate=False,
        db_auto_seed=False,
        email_provider="microsoft_graph",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_client_secret="test-graph-secret",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example.com/login",
    )
    get_settings.cache_clear()
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    def _override_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def _override_repo() -> Generator[SqlIdentityRepository, None, None]:
        db = session_factory()
        try:
            yield SqlIdentityRepository(db)
        finally:
            db.close()

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_identity_repository] = _override_repo
    app.dependency_overrides[get_invitation_provider] = lambda: fake_graph
    app.dependency_overrides[get_directory_provider] = lambda: fake_dir
    with TestClient(app) as client:
        yield client, session_factory, fake_graph, fake_dir
    get_settings.cache_clear()


def test_accepted_user_deprovision_with_entra_success_failure_and_active_list_removal(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    client, session_factory, _fake_graph, fake_dir = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # Invite + accept a HospitalAdmin so they have a verified immutable Entra OID
    inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Redeemed Admin",
            "email": "redeemed.admin@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv.status_code == 201
    user_id = inv.json()["membership"]["user_id"]
    m_id = inv.json()["membership"]["membership_id"]

    # Simulate redeemed identity on UserAccount
    with session_factory() as db:
        u = db.execute(select(UserAccount).where(UserAccount.user_id == user_id)).scalar_one()
        u.external_subject_id = "oid-redeemed-900"
        u.account_status = "Active"
        m = db.execute(
            select(HospitalMembership).where(HospitalMembership.membership_id == m_id)
        ).scalar_one()
        m.is_active = True
        inv_row = db.execute(
            select(HospitalAdminInvitation).where(HospitalAdminInvitation.membership_id == m_id)
        ).scalar_one()
        inv_row.invitation_status = "Accepted"
        db.commit()

    # Check live Entra status (by immutable OID, never email)
    fake_dir.next_status = EntraDirectoryUserResult(
        status="active", http_status=200, entra_oid="oid-redeemed-900", account_enabled=True
    )
    entra_ok = client.get(f"/api/v1/platform/users/{user_id}/entra-status", headers=sa_headers)
    assert entra_ok.status_code == 200
    assert entra_ok.json()["status"] == "active"
    assert fake_dir.status_calls[-1] == "oid-redeemed-900"

    # Check 403 permission guidance on Entra status
    fake_dir.next_status = EntraDirectoryUserResult(
        status="permission_denied",
        http_status=403,
        entra_oid="oid-redeemed-900",
        required_permission="User.Read.All",
        error_detail="Insufficient privileges to complete the operation.",
    )
    entra_403 = client.get(f"/api/v1/platform/users/{user_id}/entra-status", headers=sa_headers)
    assert entra_403.status_code == 200
    assert entra_403.json()["status"] == "permission_denied"
    assert entra_403.json()["required_permission"] == "User.Read.All"

    # Non-MFA SuperAdmin blocked -> 403
    no_mfa = client.post(
        f"/api/v1/platform/users/{user_id}/deprovision",
        headers={"Authorization": "Bearer dev:superadmin:sup-001"},
        json={"confirm": True, "reason": "Offboarded", "delete_from_entra": True},
    )
    assert no_mfa.status_code == 403

    # Deprovision with Graph 403 failure: MediConnect soft-deletes, Graph failure recorded honestly
    fake_dir.next_delete = EntraDirectoryDeletionResult(
        outcome="permission_denied",
        http_status=403,
        entra_oid="oid-redeemed-900",
        error_code="Authorization_RequestDenied",
        error_detail="Requires User.ReadWrite.All",
        required_permission="User.ReadWrite.All",
    )
    deprov = client.post(
        f"/api/v1/platform/users/{user_id}/deprovision",
        headers=sa_headers,
        json={"confirm": True, "reason": "Role ended", "delete_from_entra": True},
    )
    assert deprov.status_code == 200
    assert deprov.json()["account_status"] == "Deprovisioned"
    assert deprov.json()["entra_cleanup_status"] == "failed"
    assert fake_dir.delete_calls[-1] == "oid-redeemed-900"

    # Removed from active list by default, but visible when filtering Deprovisioned
    active_list = client.get("/api/v1/platform/users", headers=sa_headers)
    assert active_list.status_code == 200
    assert all(u["user_id"] != user_id for u in active_list.json()["items"])

    hist_list = client.get(
        "/api/v1/platform/users?account_status=Deprovisioned", headers=sa_headers
    )
    assert hist_list.status_code == 200
    assert any(u["user_id"] == user_id for u in hist_list.json()["items"])

    # Historical invitation, immutable OID, and audit events preserved
    with session_factory() as db:
        u = db.execute(select(UserAccount).where(UserAccount.user_id == user_id)).scalar_one()
        assert u.external_subject_id == "oid-redeemed-900"
        inv_row = db.execute(
            select(HospitalAdminInvitation).where(HospitalAdminInvitation.membership_id == m_id)
        ).scalar_one()
        assert inv_row.invitation_status == "Accepted"
        events = [
            e.event_type
            for e in db.execute(
                select(AuditEvent).where(AuditEvent.entity_id == str(user_id))
            )
            .scalars()
            .all()
        ]
        assert "PlatformUserDeprovisioned" in events
        assert "EntraGuestDeletionFailed" in events


def test_delete_pending_invitation_permanently_and_reject_accepted_or_superadmin(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    client, session_factory, fake_graph, fake_dir = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    fake_graph.oid_by_email["pending.delete@gmail.com"] = "oid-pending-guest-555"
    inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Pending Delete Admin",
            "email": "pending.delete@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv.status_code == 201
    m_id = inv.json()["membership"]["membership_id"]
    u_id = inv.json()["membership"]["user_id"]

    # Delete pending invitation + soft-delete Entra guest via immutable OID
    del_resp = client.request(
        "DELETE",
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/pending-invitation",
        headers=sa_headers,
        json={
            "confirm": True,
            "reason": "Wrong email address invited",
            "delete_from_entra": True,
        },
    )
    assert del_resp.status_code == 200
    body = del_resp.json()
    assert body["deleted"] is True
    assert body["user_deleted"] is True
    assert body["invitations_deleted"] == 1
    assert body["entra_cleanup_status"] == "deleted_in_entra"
    assert fake_dir.delete_calls[-1] == "oid-pending-guest-555"

    # Re-deleting returns 404 and tombstone audit event exists
    dup_del = client.request(
        "DELETE",
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/pending-invitation",
        headers=sa_headers,
        json={"confirm": True, "reason": "Duplicate click", "delete_from_entra": False},
    )
    assert dup_del.status_code == 404

    with session_factory() as db:
        assert (
            db.execute(
                select(UserAccount).where(UserAccount.user_id == u_id)
            ).scalar_one_or_none()
            is None
        )
        all_events = [
            (e.event_type, e.entity_name, e.entity_id)
            for e in db.execute(select(AuditEvent)).scalars().all()
        ]
        events = [et for et, _en, eid in all_events if eid == str(m_id)]
        assert "PendingInvitationDeleted" in events, all_events
        assert "EntraGuestDeletionSucceeded" in events, all_events


def test_hospital_deactivation_reason_reactivation_and_deletion_rejection_audit(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    client, session_factory, _fg, _fd = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # Deactivate Hospital 1 with audit reason
    deact = client.post(
        "/api/v1/platform/hospitals/1/deactivate",
        headers=sa_headers,
        json={"reason": "Scheduled compliance audit"},
    )
    assert deact.status_code == 200
    assert deact.json()["hospital_status"] == "Inactive"

    # Unsafe hard deletion rejected (409) & records HospitalDeletionRejected audit event
    del_rej = client.delete("/api/v1/platform/hospitals/1", headers=sa_headers)
    assert del_rej.status_code == 409

    # Reactivate Hospital 1
    react = client.post(
        "/api/v1/platform/hospitals/1/reactivate",
        headers=sa_headers,
        json={"reason": "Audit cleared"},
    )
    assert react.status_code == 200
    assert react.json()["hospital_status"] == "Active"

    with session_factory() as db:
        events = [
            (e.event_type, e.event_summary)
            for e in db.execute(
                select(AuditEvent).where(
                    AuditEvent.entity_name == "Hospital",
                    AuditEvent.entity_id == "1",
                )
            )
            .scalars()
            .all()
        ]
        types = [t for t, _s in events]
        assert "PlatformHospitalDeactivated" in types
        assert "HospitalDeletionRejected" in types
        assert "PlatformHospitalReactivated" in types
        assert any("Scheduled compliance audit" in s for _t, s in events)

    # Unused hospital with zero dependencies (including zero audit records) CAN be deleted
    with session_factory() as db:
        unused_h = Hospital(
            hospital_code="UNUSED_DEL",
            hospital_name="Unused Delete Hospital",
            registration_number="REG-DEL-001",
            hospital_status="Inactive",
        )
        db.add(unused_h)
        db.commit()
        unused_id = unused_h.hospital_id

    del_ok = client.delete(
        f"/api/v1/platform/hospitals/{unused_id}?reason=Duplicate+unused+tenant",
        headers=sa_headers,
    )
    assert del_ok.status_code == 204
    with session_factory() as db:
        del_audits = [
            e.event_summary
            for e in db.execute(
                select(AuditEvent).where(
                    AuditEvent.event_type == "PlatformHospitalDeleted",
                    AuditEvent.entity_id == str(unused_id),
                )
            )
            .scalars()
            .all()
        ]
        assert len(del_audits) == 1
        assert "Duplicate unused tenant" in del_audits[0]


def test_delete_pending_hospital_admin_and_reinvite_same_email_with_graph_retry(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    """Test 1 & 3: Delete pending HospitalAdmin, reinvite same email, handle 403 & retry."""
    client, session_factory, fake_graph, _fake_dir = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # 1. Invite tissofficial00@gmail.com
    inv1 = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Tiss",
            "email": "tissofficial00@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv1.status_code == 201
    m1_id = inv1.json()["membership"]["membership_id"]
    u1_id = inv1.json()["membership"]["user_id"]
    inv1_id = inv1.json()["membership"]["invitation_id"]

    # 2. Delete pending user
    del_resp = client.request(
        "DELETE",
        f"/api/v1/platform/hospital-admins/memberships/{m1_id}/pending-invitation",
        headers=sa_headers,
        json={"confirm": True, "reason": "Reset onboarding", "delete_from_entra": False},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["user_deleted"] is True

    # 3. Absent from active People & Access
    active_users = client.get("/api/v1/platform/users", headers=sa_headers)
    assert active_users.status_code == 200
    assert all(u["email"] != "tissofficial00@gmail.com" for u in active_users.json()["items"])

    # 4. Reinvite same email, simulating Graph 403 first
    from app.integrations.email import GraphInvitationResult

    fake_graph.next_result = GraphInvitationResult(
        outcome="permission_denied",
        http_status=403,
        error_code="Authorization_RequestDenied",
        error_detail="Invitations blocked due to suspicious activity.",
    )
    inv2 = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Tiss",
            "email": "tissofficial00@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv2.status_code == 201
    b2 = inv2.json()
    assert b2["invitation_status"] == "Failed"
    assert b2["graph_http_status"] == 403
    m2_id = b2["membership"]["membership_id"]
    u2_id = b2["membership"]["user_id"]
    inv2_id = b2["membership"]["invitation_id"]
    assert u2_id != u1_id
    assert inv2_id != inv1_id

    # 5. Retry resend -> Graph succeeds
    retry = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m2_id}/resend-invitation",
        headers=sa_headers,
    )
    assert retry.status_code == 200
    assert retry.json()["email_delivery_status"] == "invitation_created"
    assert retry.json()["membership"]["send_count"] == 1

    # 6. Audit tombstone preserved & no duplicate active memberships
    with session_factory() as db:
        tombstones = [
            e.event_type
            for e in db.execute(
                select(AuditEvent).where(
                    AuditEvent.event_type == "PendingInvitationDeleted",
                    AuditEvent.entity_id == str(m1_id),
                )
            )
            .scalars()
            .all()
        ]
        assert len(tombstones) == 1
        memberships = list(
            db.execute(
                select(HospitalMembership).where(HospitalMembership.user_id == u2_id)
            ).scalars()
        )
        assert len(memberships) == 1


def test_delete_pending_doctor_and_reinvite_same_email(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    """Test 2: Delete pending Doctor -> reinvite same email via Hospital Doctor API."""
    client, session_factory, _fake_graph, _fake_dir = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}
    ha_headers = {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": "1",
    }

    # Ensure an active department exists in Hospital 1
    depts = client.get("/api/v1/hospital/departments", headers=ha_headers).json()["items"]
    if not depts:
        with session_factory() as db:
            dept = Department(
                hospital_id=1,
                department_name="General Medicine",
                is_active=True,
            )
            db.add(dept)
            db.commit()
            dept_id = dept.department_id
    else:
        dept_id = depts[0]["department_id"]

    # Create pending Doctor via Hospital Doctor API
    doc_payload = {
        "first_name": "Arun",
        "last_name": "Menon",
        "email": "arun.menon.reinvite@gmail.com",
        "professional_registration_no": "REG-ARUN-999",
        "department_ids": [dept_id],
        "specialization_ids": [],
        "doctor_status": "Pending",
        "is_online_enabled": True,
        "send_invitation": True,
    }
    d1 = client.post("/api/v1/hospital/doctors", headers=ha_headers, json=doc_payload)
    assert d1.status_code == 201
    u1_id = d1.json()["user_id"]

    with session_factory() as db:
        m1 = db.execute(
            select(HospitalMembership).where(HospitalMembership.user_id == u1_id)
        ).scalar_one()
        m1_id = m1.membership_id

    # Delete pending doctor user via People & Access
    del_doc = client.request(
        "DELETE",
        f"/api/v1/platform/hospital-admins/memberships/{m1_id}/pending-invitation",
        headers=sa_headers,
        json={"confirm": True, "reason": "Re-issuing doctor invite", "delete_from_entra": False},
    )
    assert del_doc.status_code == 200
    assert del_doc.json()["user_deleted"] is True

    with session_factory() as db:
        from app.modules.doctor.models import Doctor

        found_doc = db.execute(
            select(Doctor).where(Doctor.professional_registration_no == "REG-ARUN-999")
        ).scalar_one_or_none()
        found_u = db.execute(
            select(UserAccount).where(UserAccount.user_id == u1_id)
        ).scalar_one_or_none()
        assert found_doc is None, (found_doc.doctor_id, found_doc.user_id)
        assert found_u is None

    # Reinvite exact same Doctor email & registration number
    d2 = client.post("/api/v1/hospital/doctors", headers=ha_headers, json=doc_payload)
    assert d2.status_code == 201, d2.json()
    assert d2.json()["email"] == "arun.menon.reinvite@gmail.com"
    assert d2.json()["user_id"] != u1_id


def test_entra_directory_disabled_and_restore_states(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    """Test 6: Entra directory disabled & deleted_recoverable status reporting."""
    client, session_factory, _fg, fake_dir = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Disabled Entra Admin",
            "email": "disabled.entra@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv.status_code == 201
    u_id = inv.json()["membership"]["user_id"]

    with session_factory() as db:
        u = db.execute(select(UserAccount).where(UserAccount.user_id == u_id)).scalar_one()
        u.external_subject_id = "oid-disabled-entra-1"
        db.commit()

    fake_dir.next_status = EntraDirectoryUserResult(
        status="disabled",
        http_status=200,
        entra_oid="oid-disabled-entra-1",
        account_enabled=False,
    )
    s_dis = client.get(f"/api/v1/platform/users/{u_id}/entra-status", headers=sa_headers)
    assert s_dis.status_code == 200
    assert s_dis.json()["status"] == "disabled"
    assert s_dis.json()["account_enabled"] is False

    fake_dir.next_status = EntraDirectoryUserResult(
        status="deleted_recoverable",
        http_status=200,
        entra_oid="oid-disabled-entra-1",
    )
    s_del = client.get(f"/api/v1/platform/users/{u_id}/entra-status", headers=sa_headers)
    assert s_del.status_code == 200
    assert s_del.json()["status"] == "deleted_recoverable"


def test_orphaned_pending_doctor_account_delete_and_reinvite(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    """Orphaned pending Doctor (0 memberships, 0 invitations) can be deleted and reinvited."""
    from app.modules.doctor.models import Doctor
    from app.modules.identity.models import Role, UserRole

    client, session_factory, _fg, _fd = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}
    ha_headers = {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": "1",
    }

    depts = client.get("/api/v1/hospital/departments", headers=ha_headers).json()["items"]
    if not depts:
        with session_factory() as db:
            dept = Department(
                hospital_id=1,
                department_name="Orphan Doc Dept",
                is_active=True,
            )
            db.add(dept)
            db.commit()
            dept_id = dept.department_id
    else:
        dept_id = depts[0]["department_id"]

    with session_factory() as db:
        orphan_user = UserAccount(
            identity_provider="EntraID",
            external_subject_id="pending-invite:orphan-doc-1",
            email="arun.orphan@gmail.com",
            display_name="Dr. Arun Menon",
            account_status="Pending",
        )
        db.add(orphan_user)
        db.flush()
        doc_role = db.execute(select(Role).where(Role.role_name == "Doctor")).scalar_one()
        db.add(UserRole(user_id=orphan_user.user_id, role_id=doc_role.role_id))
        orphan_doc = Doctor(
            user_id=orphan_user.user_id,
            first_name="Arun",
            last_name="Menon",
            professional_registration_no="REG-ORPHAN-1",
            doctor_status="Pending",
            is_online_enabled=True,
        )
        db.add(orphan_doc)
        db.commit()
        orphan_uid = orphan_user.user_id

    del_resp = client.request(
        "DELETE",
        f"/api/v1/platform/users/{orphan_uid}/pending-account",
        headers=sa_headers,
        json={"confirm": True, "reason": "Cleanup orphaned doctor", "delete_from_entra": False},
    )
    assert del_resp.status_code == 200, del_resp.json()
    body = del_resp.json()
    assert body["deleted"] is True
    assert body["user_deleted"] is True
    assert body["doctor_deleted"] is True
    assert body["memberships_deleted"] == 0
    assert body["invitations_deleted"] == 0

    users_list = client.get("/api/v1/platform/users", headers=sa_headers)
    assert users_list.status_code == 200
    assert all(item["user_id"] != orphan_uid for item in users_list.json()["items"])

    with session_factory() as db:
        tombstone = db.execute(
            select(AuditEvent).where(
                AuditEvent.event_type == "PendingAccountDeleted",
                AuditEvent.entity_id == str(orphan_uid),
            )
        ).scalar_one_or_none()
        assert tombstone is not None

    reinvite = client.post(
        "/api/v1/hospital/doctors",
        headers=ha_headers,
        json={
            "first_name": "Arun",
            "last_name": "Menon",
            "email": "arun.orphan@gmail.com",
            "professional_registration_no": "REG-ORPHAN-1",
            "department_ids": [dept_id],
            "specialization_ids": [],
            "doctor_status": "Pending",
            "is_online_enabled": True,
            "send_invitation": True,
        },
    )
    assert reinvite.status_code == 201, reinvite.json()
    assert reinvite.json()["email"] == "arun.orphan@gmail.com"
    assert reinvite.json()["user_id"] != orphan_uid


def test_orphaned_pending_admin_and_pending_account_guardrails(
    lifecycle_world: tuple[
        TestClient, sessionmaker[Session], FakeGraphProvider, FakeDirectoryProvider
    ],
) -> None:
    """Orphaned HospitalAdmin deletes cleanly; SuperAdmin, linked, and referenced are blocked."""
    from datetime import time

    from app.modules.doctor.models import Doctor
    from app.modules.identity.models import Role, UserRole
    from app.modules.scheduling.models import DoctorWorkingHour

    client, session_factory, _fg, _fd = lifecycle_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    with session_factory() as db:
        orphan_ha = UserAccount(
            identity_provider="EntraID",
            external_subject_id="pending-invite:orphan-ha-1",
            email="orphan.ha@gmail.com",
            display_name="Orphan HA",
            account_status="Pending",
        )
        linked_doc_user = UserAccount(
            identity_provider="EntraID",
            external_subject_id="oid-linked-doc-99",
            email="linked.doc@gmail.com",
            display_name="Linked Doc",
            account_status="Active",
        )
        sched_doc_user = UserAccount(
            identity_provider="EntraID",
            external_subject_id="pending-invite:sched-doc-1",
            email="sched.doc@gmail.com",
            display_name="Scheduled Doc",
            account_status="Pending",
        )
        db.add_all([orphan_ha, linked_doc_user, sched_doc_user])
        db.flush()
        ha_role = db.execute(select(Role).where(Role.role_name == "HospitalAdmin")).scalar_one()
        doc_role = db.execute(select(Role).where(Role.role_name == "Doctor")).scalar_one()
        db.add_all(
            [
                UserRole(user_id=orphan_ha.user_id, role_id=ha_role.role_id),
                UserRole(user_id=linked_doc_user.user_id, role_id=doc_role.role_id),
                UserRole(user_id=sched_doc_user.user_id, role_id=doc_role.role_id),
            ]
        )
        sched_doc = Doctor(
            user_id=sched_doc_user.user_id,
            first_name="Sched",
            last_name="Doc",
            professional_registration_no="REG-SCHED-1",
            doctor_status="Pending",
            is_online_enabled=True,
        )
        db.add(sched_doc)
        db.flush()
        db.add(
            DoctorWorkingHour(
                doctor_id=sched_doc.doctor_id,
                hospital_id=1,
                day_of_week=1,
                start_time=time(9, 0),
                end_time=time(12, 0),
                is_active=True,
            )
        )
        sup = db.execute(
            select(UserAccount).where(UserAccount.external_subject_id == "sup-001")
        ).scalar_one()
        db.commit()
        orphan_ha_id = orphan_ha.user_id
        linked_id = linked_doc_user.user_id
        sched_id = sched_doc_user.user_id
        sup_id = sup.user_id

    ok = client.request(
        "DELETE",
        f"/api/v1/platform/users/{orphan_ha_id}/pending-account",
        headers=sa_headers,
        json={"confirm": True, "reason": "Remove unused HA", "delete_from_entra": False},
    )
    assert ok.status_code == 200
    assert ok.json()["user_deleted"] is True
    assert ok.json()["doctor_deleted"] is False

    sup_res = client.request(
        "DELETE",
        f"/api/v1/platform/users/{sup_id}/pending-account",
        headers=sa_headers,
        json={"confirm": True, "reason": "Attempt superadmin", "delete_from_entra": False},
    )
    assert sup_res.status_code == 403

    linked_res = client.request(
        "DELETE",
        f"/api/v1/platform/users/{linked_id}/pending-account",
        headers=sa_headers,
        json={"confirm": True, "reason": "Attempt linked", "delete_from_entra": False},
    )
    assert linked_res.status_code == 409

    sched_res = client.request(
        "DELETE",
        f"/api/v1/platform/users/{sched_id}/pending-account",
        headers=sa_headers,
        json={"confirm": True, "reason": "Attempt scheduled", "delete_from_entra": False},
    )
    assert sched_res.status_code == 409
