"""Enterprise User Lifecycle, Deprovisioning, Reinvitation & Read-Model Separation Tests.

Covers all 17 lifecycle invariants using an isolated disposable SQLite database
(never touches MediConnectDev or live Microsoft Graph/Entra).
"""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.token_revocation import get_token_revocation_store
from app.database.session import get_db_session
from app.integrations.email import DisabledEntraDirectoryProvider
from app.integrations.email.contracts import GraphInvitationRequest, GraphInvitationResult
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import Hospital, HospitalAdminInvitation, HospitalMembership
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.platform.router import get_directory_provider, get_invitation_provider


class FakeGraphProvider:
    """In-memory Microsoft Graph B2B stub for deterministic lifecycle testing."""

    def __init__(self) -> None:
        self.requests: list[GraphInvitationRequest] = []
        self.oid_by_email: dict[str, str] = {}

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        self.requests.append(request)
        oid = self.oid_by_email.get(
            request.invited_email.lower(),
            f"oid-guest-{len(self.requests)}",
        )
        return GraphInvitationResult(
            outcome="invitation_created",
            http_status=201,
            graph_invitation_id=f"graph-inv-{len(self.requests)}",
            invited_user_oid=oid,
            invite_redeem_url=f"https://login.microsoftonline.com/redeem?n={len(self.requests)}",
            graph_status="PendingAcceptance",
            delivery_mode="graph_b2b_invitation",
        )


def _init_disposable_db(db_path: Path) -> sessionmaker[Session]:
    engine = create_engine(f"sqlite:///{db_path}", future=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE Hospital (
                    HospitalID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalCode VARCHAR(40) NOT NULL UNIQUE,
                    HospitalName VARCHAR(150) NOT NULL,
                    RegistrationNumber VARCHAR(80) NOT NULL,
                    HospitalStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE Role (
                    RoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                    RoleName VARCHAR(40) NOT NULL UNIQUE,
                    Description VARCHAR(250) NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE UserAccount (
                    UserID INTEGER PRIMARY KEY AUTOINCREMENT,
                    IdentityProvider VARCHAR(30) NOT NULL DEFAULT 'EntraID',
                    ExternalSubjectID VARCHAR(200) NOT NULL,
                    Email VARCHAR(254) NULL,
                    DisplayName VARCHAR(150) NOT NULL,
                    AccountStatus VARCHAR(20) NOT NULL DEFAULT 'Active'
                        CHECK (
                            AccountStatus IN (
                                'Active','Disabled','Pending','Suspended','Deprovisioned'
                            )
                        ),
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE UserRole (
                    UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL REFERENCES UserAccount(UserID),
                    RoleID INTEGER NOT NULL REFERENCES Role(RoleID),
                    AssignedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    IsActive INTEGER NOT NULL DEFAULT 1
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE HospitalMembership (
                    MembershipID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL REFERENCES Hospital(HospitalID),
                    UserID INTEGER NOT NULL REFERENCES UserAccount(UserID),
                    RoleID INTEGER NOT NULL REFERENCES Role(RoleID),
                    IsActive INTEGER NOT NULL DEFAULT 1,
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE HospitalAdminInvitation (
                    InvitationID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL REFERENCES Hospital(HospitalID),
                    MembershipID INTEGER NOT NULL REFERENCES HospitalMembership(MembershipID),
                    UserID INTEGER NOT NULL REFERENCES UserAccount(UserID),
                    InvitedEmail VARCHAR(254) NOT NULL,
                    DisplayName VARCHAR(150) NOT NULL,
                    InvitationStatus VARCHAR(30) NOT NULL DEFAULT 'Pending',
                    DeliveryStatus VARCHAR(40) NOT NULL DEFAULT 'not_configured',
                    DeliveryDetail VARCHAR(500) NULL,
                    GraphInvitationID VARCHAR(120) NULL,
                    GraphRequestID VARCHAR(120) NULL,
                    GraphCorrelationID VARCHAR(120) NULL,
                    GraphErrorCode VARCHAR(120) NULL,
                    InviteRedeemUrlProtected VARCHAR(2000) NULL,
                    EmailDeliveryStatus VARCHAR(40) NULL,
                    EmailProvider VARCHAR(40) NULL,
                    EmailProviderMessageID VARCHAR(200) NULL,
                    EmailDeliveryDetail VARCHAR(500) NULL,
                    EmailLastAttemptAt DATETIME NULL,
                    InvitedUserEntraOID VARCHAR(120) NULL,
                    RedirectURL VARCHAR(500) NULL,
                    SendCount INTEGER NOT NULL DEFAULT 0,
                    LastSentAt DATETIME NULL,
                    ExpiresAt DATETIME NOT NULL,
                    RedeemedAt DATETIME NULL,
                    RevokedAt DATETIME NULL,
                    InvitedByUserID INTEGER NULL,
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE AuditEvent (
                    AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
                    ActorUserID INTEGER NULL,
                    EventType VARCHAR(80) NOT NULL,
                    EntityName VARCHAR(80) NOT NULL,
                    EntityID VARCHAR(64) NULL,
                    EventSummary VARCHAR(500) NOT NULL,
                    OccurredAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CorrelationID VARCHAR(64) NULL,
                    HospitalID INTEGER NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE Doctor (
                    DoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL UNIQUE,
                    FirstName VARCHAR(80) NOT NULL DEFAULT 'Doc',
                    LastName VARCHAR(80) NOT NULL DEFAULT 'User',
                    LicenseNumber VARCHAR(80) NOT NULL DEFAULT 'LIC-0',
                    DoctorStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
                    HospitalID INTEGER NULL,
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE Patient (
                    PatientID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL UNIQUE,
                    FirstName VARCHAR(80) NOT NULL DEFAULT 'Pat',
                    LastName VARCHAR(80) NOT NULL DEFAULT 'User',
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE Appointment (
                    AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL,
                    PatientID INTEGER NOT NULL,
                    DoctorID INTEGER NOT NULL,
                    CreatedByUserID INTEGER NOT NULL REFERENCES UserAccount(UserID)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE Department (
                    DepartmentID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL,
                    DepartmentName VARCHAR(100) NOT NULL,
                    IsActive INTEGER NOT NULL DEFAULT 1
                )
                """
            )
        )

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        db.add_all(
            [
                Role(role_id=1, role_name="SuperAdmin"),
                Role(role_id=2, role_name="HospitalAdmin"),
                Role(role_id=3, role_name="Doctor"),
                Role(role_id=4, role_name="Patient"),
                Hospital(
                    hospital_id=1,
                    hospital_code="MC_ALPHA",
                    hospital_name="Alpha Hospital",
                    registration_number="REG-001",
                    hospital_status="Active",
                ),
                Hospital(
                    hospital_id=2,
                    hospital_code="MC_BETA",
                    hospital_name="Beta Hospital",
                    registration_number="REG-002",
                    hospital_status="Active",
                ),
                Hospital(
                    hospital_id=3,
                    hospital_code="MC_SUSP",
                    hospital_name="Suspended Hospital",
                    registration_number="REG-003",
                    hospital_status="Suspended",
                ),
                UserAccount(
                    user_id=1,
                    identity_provider="EntraID",
                    external_subject_id="sup-001",
                    email="super@mediconnect.local",
                    display_name="Platform SuperAdmin",
                    account_status="Active",
                ),
                UserRole(user_id=1, role_id=1, is_active=True),
            ]
        )
        db.commit()
    return factory


@pytest.fixture()
def lifecycle_world(
    tmp_path: Path,
) -> Generator[tuple[TestClient, sessionmaker[Session], FakeGraphProvider], None, None]:
    session_factory = _init_disposable_db(tmp_path / "lifecycle_test.db")
    fake_graph = FakeGraphProvider()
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
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )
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
    app.dependency_overrides[get_directory_provider] = lambda: DisabledEntraDirectoryProvider()

    get_token_revocation_store().clear()
    with TestClient(app) as client:
        yield client, session_factory, fake_graph

    get_token_revocation_store().clear()
    app.dependency_overrides.clear()


def test_enterprise_user_lifecycle_deprovisioning_restoration_and_separation(
    lifecycle_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],
) -> None:
    """Comprehensive verification of all 17 enterprise lifecycle & security invariants."""
    client, session_factory, fake_graph = lifecycle_world
    sa = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # --- 1 & 14. Revoke pending invitation & Create New Invitation preserving history ---
    fake_graph.oid_by_email["pending.user@mediconnect.local"] = "oid-pending-1"
    inv1 = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa,
        json={
            "hospital_id": 1,
            "full_name": "Pending Admin",
            "email": "pending.user@mediconnect.local",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv1.status_code == 201
    m_pending = inv1.json()["membership"]["membership_id"]
    first_inv_id = inv1.json()["membership"]["invitation_id"]

    rev_pending = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_pending}/revoke",
        headers=sa,
    )
    assert rev_pending.status_code == 200
    assert rev_pending.json()["invitation_record_status"] == "Revoked"
    assert rev_pending.json()["is_active"] is False

    # Creating a new invitation preserves old Revoked row and appends a new Pending row
    recreate = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_pending}/new-invitation",
        headers=sa,
    )
    assert recreate.status_code == 201
    second_inv_id = recreate.json()["membership"]["invitation_id"]
    assert second_inv_id != first_inv_id
    assert recreate.json()["membership"]["invitation_record_status"] == "Pending"
    with session_factory() as db:
        invs = list(
            db.scalars(
                select(HospitalAdminInvitation)
                .where(HospitalAdminInvitation.membership_id == m_pending)
                .order_by(HospitalAdminInvitation.invitation_id.asc())
            )
        )
        assert len(invs) == 2
        assert invs[0].invitation_status == "Revoked"
        assert invs[1].invitation_status == "Pending"

    # --- 2, 11, 12, 13. Redeem invitation, block revoking accepted invite, add 2nd hospital ---
    fake_graph.oid_by_email["oid-admin-100@mediconnect.local"] = "oid-admin-100"
    inv_active = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa,
        json={
            "hospital_id": 1,
            "full_name": "Binil Admin",
            "email": "oid-admin-100@mediconnect.local",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv_active.status_code == 201
    m1_id = inv_active.json()["membership"]["membership_id"]
    u_id = inv_active.json()["membership"]["user_id"]
    graph_calls_before_redeem = len(fake_graph.requests)

    # 12. Reject OID mismatch on redemption
    bad_oid_accept = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-attacker:mfa"},
        json={"invitation_id": inv_active.json()["membership"]["invitation_id"]},
    )
    assert bad_oid_accept.status_code == 403

    # Redeem with verified immutable Entra OID + MFA
    ha_headers = {"Authorization": "Bearer dev:hospitaladmin:oid-admin-100:mfa"}
    accept = client.post("/api/v1/identity/invitations/accept", headers=ha_headers)
    assert accept.status_code == 200
    assert accept.json()["invitation_status"] == "Accepted"

    # 2. Prevent revoking an already accepted invitation (422) — active account/membership intact!
    revoke_accepted = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m1_id}/revoke",
        headers=sa,
    )
    assert revoke_accepted.status_code == 422
    assert "already been redeemed" in revoke_accepted.json()["message"].lower()
    assert client.get("/api/v1/identity/me", headers=ha_headers).status_code == 200

    # 11. Invite already-active verified Entra guest to Hospital 2 -> NO duplicate UserAccount,
    #     NO duplicate Entra guest / Graph invitation call!
    inv_h2 = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa,
        json={
            "hospital_id": 2,
            "full_name": "Binil Admin",
            "email": "oid-admin-100@mediconnect.local",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv_h2.status_code == 201
    m2_id = inv_h2.json()["membership"]["membership_id"]
    assert inv_h2.json()["membership"]["user_id"] == u_id
    assert inv_h2.json()["membership"]["is_active"] is True
    assert len(fake_graph.requests) == graph_calls_before_redeem

    # 16. Unauthorized HospitalAdmin cannot suspend, deprovision, restore, or grant SuperAdmin
    for method, url, body in (
        ("post", f"/api/v1/platform/users/{u_id}/suspend", {"reason": "Unauthorized"}),
        (
            "post",
            f"/api/v1/platform/users/{u_id}/deprovision",
            {"confirm": True, "reason": "Unauthorized"},
        ),
        (
            "post",
            f"/api/v1/platform/users/{u_id}/restore",
            {"reason": "Unauthorized", "membership_ids": [m1_id]},
        ),
        ("post", f"/api/v1/platform/users/{u_id}/roles", {"role_name": "SuperAdmin"}),
    ):
        resp = getattr(client, method)(url, headers=ha_headers, json=body)
        assert resp.status_code == 403

    # --- 6. Remove Hospital 2 membership without affecting Hospital 1 or UserAccount ---
    remove_h2 = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m2_id}/deactivate",
        headers=sa,
        json={"reason": "Reassigned exclusively to Alpha Hospital"},
    )
    assert remove_h2.status_code == 200
    assert remove_h2.json()["is_active"] is False
    assert remove_h2.json()["membership_status"] == "Inactive"
    assert remove_h2.json()["account_status"] == "Active"

    me_after_h2_removal = client.get("/api/v1/identity/me", headers=ha_headers)
    assert me_after_h2_removal.status_code == 200
    active_hospitals = {
        m["hospital_id"]
        for m in me_after_h2_removal.json()["hospital_memberships"]
        if m["is_active"]
    }
    assert active_hospitals == {1}

    # --- 3, 4, 5. Suspend active account, block login & revoke sessions, reactivate ---
    susp = client.post(
        f"/api/v1/platform/users/{u_id}/suspend",
        headers=sa,
        json={"reason": "Compliance review"},
    )
    assert susp.status_code == 200
    assert susp.json()["account_status"] == "Suspended"
    assert get_token_revocation_store().is_subject_revoked("oid-admin-100") is True

    me_suspended = client.get("/api/v1/identity/me", headers=ha_headers)
    assert me_suspended.status_code == 403
    assert "suspended" in me_suspended.json()["message"].lower()

    # Inviting a suspended user is blocked until explicit Reactivate Account
    inv_while_susp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa,
        json={
            "hospital_id": 2,
            "full_name": "Binil Admin",
            "email": "oid-admin-100@mediconnect.local",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv_while_susp.status_code == 422

    react = client.post(
        f"/api/v1/platform/users/{u_id}/reactivate",
        headers=sa,
        json={"reason": "Compliance review cleared"},
    )
    assert react.status_code == 200
    assert react.json()["account_status"] == "Active"
    assert client.get("/api/v1/identity/me", headers=ha_headers).status_code == 200

    # --- 7 & 8. Controlled soft-deprovisioning preserves business records & blocks hard delete ---
    # Seed a protected historical Appointment referencing UserAccount.UserID
    with session_factory() as db:
        db.execute(
            text(
                "INSERT INTO Appointment (HospitalID, PatientID, DoctorID, CreatedByUserID) "
                "VALUES (1, 1, 1, :uid)"
            ),
            {"uid": u_id},
        )
        db.commit()

    # No unrestricted hard delete route exists on /api/v1/platform/users/{id}
    hard_del = client.delete(f"/api/v1/platform/users/{u_id}", headers=sa)
    assert hard_del.status_code in (404, 405)

    # Missing confirmation or missing reason is rejected (422)
    assert (
        client.post(
            f"/api/v1/platform/users/{u_id}/deprovision",
            headers=sa,
            json={"confirm": False, "reason": "Leaving org"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/platform/users/{u_id}/deprovision",
            headers=sa,
            json={"confirm": True, "reason": "x"},
        ).status_code
        == 422
    )

    deprov = client.post(
        f"/api/v1/platform/users/{u_id}/deprovision",
        headers=sa,
        json={"confirm": True, "reason": "Offboarded from hospital administration"},
    )
    assert deprov.status_code == 200
    assert deprov.json()["account_status"] == "Deprovisioned"
    assert deprov.json()["is_active"] is False

    # Deprovisioned user cannot log in (403) and cannot be reactivated via /reactivate (422)
    me_deprov = client.get("/api/v1/identity/me", headers=ha_headers)
    assert me_deprov.status_code == 403
    assert "deprovisioned" in me_deprov.json()["message"].lower()
    assert (
        client.post(f"/api/v1/platform/users/{u_id}/reactivate", headers=sa).status_code == 422
    )

    # All memberships deactivated, yet Entra OID, invitation history, and Appointment preserved!
    with session_factory() as db:
        user_row = db.get(UserAccount, u_id)
        assert user_row is not None
        assert user_row.external_subject_id == "oid-admin-100"
        active_ms = db.scalar(
            select(func.count(HospitalMembership.membership_id)).where(
                HospitalMembership.user_id == u_id,
                HospitalMembership.is_active == True,  # noqa: E712
            )
        )
        assert active_ms == 0
        appt_count = db.execute(
            text("SELECT COUNT(*) FROM Appointment WHERE CreatedByUserID = :uid"),
            {"uid": u_id},
        ).scalar_one()
        assert appt_count == 1
        accepted_invs = db.scalar(
            select(func.count(HospitalAdminInvitation.invitation_id)).where(
                HospitalAdminInvitation.user_id == u_id,
                HospitalAdminInvitation.invitation_status == "Accepted",
            )
        )
        assert accepted_invs == 2

    # --- 9 & 10. Restore deprovisioned user: reuses same UserAccount & restores ONLY selected ---
    # Cannot restore a membership at Suspended Hospital 3
    with session_factory() as db:
        m3 = HospitalMembership(hospital_id=3, user_id=u_id, role_id=2, is_active=False)
        db.add(m3)
        db.commit()
        m3_id = m3.membership_id

    bad_restore = client.post(
        f"/api/v1/platform/users/{u_id}/restore",
        headers=sa,
        json={"reason": "Attempt suspended hospital", "membership_ids": [m3_id]},
    )
    assert bad_restore.status_code == 422

    # Explicitly restore ONLY Hospital 1 membership (m1_id); Hospital 2 (m2_id) stays inactive!
    restore_ok = client.post(
        f"/api/v1/platform/users/{u_id}/restore",
        headers=sa,
        json={"reason": "Rehired for Alpha Hospital only", "membership_ids": [m1_id]},
    )
    assert restore_ok.status_code == 200
    assert restore_ok.json()["user_id"] == u_id
    assert restore_ok.json()["account_status"] == "Active"

    with session_factory() as db:
        assert db.scalar(select(func.count(UserAccount.user_id)).where(
            UserAccount.external_subject_id == "oid-admin-100"
        )) == 1
        m1_row = db.get(HospitalMembership, m1_id)
        m2_row = db.get(HospitalMembership, m2_id)
        assert m1_row is not None and m1_row.is_active is True
        assert m2_row is not None and m2_row.is_active is False

    # --- 13. Email-only identity matching rejected when invitation has no Entra OID ---
    with session_factory() as db:
        u_unbound = UserAccount(
            identity_provider="EntraID",
            external_subject_id="pending-invite:unbound-test",
            email="oid-unbound-999@mediconnect.local",
            display_name="Unbound User",
            account_status="Pending",
        )
        db.add(u_unbound)
        db.flush()
        m_unbound = HospitalMembership(
            hospital_id=1, user_id=u_unbound.user_id, role_id=2, is_active=False
        )
        db.add(m_unbound)
        db.flush()
        inv_unbound = HospitalAdminInvitation(
            hospital_id=1,
            membership_id=m_unbound.membership_id,
            user_id=u_unbound.user_id,
            invited_email="oid-unbound-999@mediconnect.local",
            display_name="Unbound User",
            invitation_status="Pending",
            delivery_status="not_configured",
            invited_user_entra_oid=None,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        db.add(inv_unbound)
        db.commit()
        unbound_inv_id = inv_unbound.invitation_id

    email_only = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-unbound-999:mfa"},
        json={"invitation_id": unbound_inv_id},
    )
    assert email_only.status_code == 403

    # --- 17. Legacy inconsistency: Revoked invitation row + Active membership / Active account ---
    with session_factory() as db:
        inv_row = db.execute(
            select(HospitalAdminInvitation)
            .where(HospitalAdminInvitation.membership_id == m1_id)
            .order_by(HospitalAdminInvitation.invitation_id.desc())
        ).scalar_one()
        inv_row.invitation_status = "Revoked"
        inv_row.revoked_at = datetime.now(UTC)
        db.commit()

    admins_list = client.get("/api/v1/platform/hospital-admins", headers=sa)
    assert admins_list.status_code == 200
    m1_view: dict[str, Any] = next(
        item for item in admins_list.json()["items"] if item["membership_id"] == m1_id
    )
    assert m1_view["account_status"] == "Active"
    assert m1_view["membership_status"] == "Active"
    assert m1_view["entra_identity_status"] == "Verified"
    assert m1_view["invitation_record_status"] == "Revoked"
    assert m1_view["lifecycle_stage"] == "Membership Active"
    assert m1_view["graph_redemption_status"] == "Completed"

    # --- 15. Audit history preserved across all lifecycle transitions ---
    with session_factory() as db:
        audit_types = set(db.scalars(select(AuditEvent.event_type)))
    for expected_evt in (
        "HospitalAdminInvitationRevoked",
        "HospitalAdminInvitationRecreated",
        "HospitalAdminMembershipDeactivated",
        "PlatformUserSuspended",
        "PlatformUserReactivated",
        "PlatformUserDeprovisioned",
        "PlatformUserRestored",
        "HospitalMembershipRestored",
    ):
        assert expected_evt in audit_types
