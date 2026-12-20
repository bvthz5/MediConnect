"""Tests for Microsoft Graph B2B HospitalAdmin invitations, delivery, OID linking & RBAC."""

from __future__ import annotations

import json
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.database.session import get_db_session
from app.integrations.email import (
    AzureCommunicationServicesEmailProvider,
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
    MicrosoftGraphInvitationProvider,
    MicrosoftGraphMailProvider,
    TransactionalEmailMessage,
    TransactionalEmailProvider,
    TransactionalEmailReceipt,
    render_graph_b2b_custom_message,
    render_hospital_admin_invitation_email,
    render_transactional_notification_email,
)
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import HospitalAdminInvitation, HospitalMembership
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.platform.router import get_invitation_provider
from app.shared.constants.roles import RoleName
from tests.api.test_platform_admin import platform_world  # noqa: F401
from tests.tenant_support import TwoHospitalWorld


class FakeGraphProvider(EntraB2BInvitationProvider):
    """Configurable fake Microsoft Graph B2B invitation provider for API tests."""

    def __init__(self) -> None:
        self.calls: list[GraphInvitationRequest] = []
        self.next_result: GraphInvitationResult | None = None
        self.oid_by_email: dict[str, str] = {}

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        self.calls.append(request)
        if self.next_result is not None:
            res = self.next_result
            self.next_result = None
            return res
        oid = self.oid_by_email.get(request.invited_email, "oid-guest-default-001")
        return GraphInvitationResult(
            outcome="invitation_created",
            http_status=201,
            graph_invitation_id=f"graph-inv-{len(self.calls)}",
            invited_user_oid=oid,
            invite_redeem_url="https://login.microsoftonline.com/redeem?id=123",
            graph_status="PendingAcceptance",
        )


@pytest.fixture()
def graph_world(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],  # noqa: F811
) -> Generator[tuple[TestClient, sessionmaker[Session], FakeGraphProvider], None, None]:
    _world, session_factory = platform_world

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
        invitation_resend_cooldown_seconds=60,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    def _override_identity_repo() -> Generator[SqlIdentityRepository, None, None]:
        with session_factory() as db:
            yield SqlIdentityRepository(session=db)

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_identity_repository] = _override_identity_repo
    app.dependency_overrides[get_invitation_provider] = lambda: fake_graph

    with TestClient(app) as client:
        yield client, session_factory, fake_graph

    app.dependency_overrides.clear()


def test_graph_provider_token_permissions_redirect_validation_and_http_behaviors() -> None:
    # 1. Secret fields never appear in repr(Settings)
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="client_secret",
        graph_client_secret="SuperSecretGraphValue!999",
        acs_email_connection_string="endpoint=https://acs.local/;accesskey=SecretKey!888",
    )
    assert "SuperSecretGraphValue" not in repr(cfg)
    assert "SecretKey!888" not in repr(cfg)

    # 2. Plain HTTP and localhost redirect URLs fail fast with actionable guidance
    p_local = MicrosoftGraphInvitationProvider(cfg, token_provider=lambda: "mock-graph-token")
    for bad_url in (
        "http://localhost:5175/onboarding/invitation",
        "https://localhost:5175/onboarding/invitation",
        "http://admin.mediconnect.example/onboarding/invitation",
    ):
        bad_res = p_local.send_invitation(
            GraphInvitationRequest(
                invited_email="personal.admin@gmail.com",
                display_name="Personal Admin",
                hospital_name="Alpha Medical",
                hospital_code="MC_ALPHA",
                redirect_url=bad_url,
            )
        )
        assert bad_res.outcome == "delivery_failed"
        assert bad_res.error_code == "invalid_redirect_url"
        assert "https://" in (bad_res.error_detail or "")

    # 3. Token acquisition failure returns safe error without leaking secrets
    def _raise_auth() -> str:
        raise RuntimeError("AADSTS7000215 invalid client secret")

    p_auth_fail = MicrosoftGraphInvitationProvider(cfg, token_provider=_raise_auth)
    auth_fail_res = p_auth_fail.send_invitation(
        GraphInvitationRequest(
            invited_email="personal.admin@gmail.com",
            display_name="Personal Admin",
            hospital_name="Alpha Medical",
            hospital_code="MC_ALPHA",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert auth_fail_res.outcome == "delivery_failed"
    assert auth_fail_res.error_code == "graph_auth_failed"
    assert "SuperSecretGraphValue" not in (auth_fail_res.error_detail or "")

    # 4. Token JWT missing User.Invite.All application permission fails before calling Graph
    token_without_role = jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": ["User.Read.All"]},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    p_no_role = MicrosoftGraphInvitationProvider(cfg, token_provider=lambda: token_without_role)
    no_role_res = p_no_role.send_invitation(
        GraphInvitationRequest(
            invited_email="personal.admin@gmail.com",
            display_name="Personal Admin",
            hospital_name="Alpha Medical",
            hospital_code="MC_ALPHA",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert no_role_res.outcome == "permission_denied"
    assert no_role_res.error_code == "missing_user_invite_all"

    # 5. Graph 201 Created with valid JWT containing User.Invite.All and Gmail external email
    token_with_role = jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": ["User.Invite.All"]},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    captured_payloads: list[dict[str, Any]] = []

    def _ok_handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            201,
            json={
                "id": "graph-inv-abc",
                "status": "PendingAcceptance",
                "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?ticket=1",
                "invitedUser": {"id": "entra-guest-oid-999"},
            },
        )

    provider = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_ok_handler)),
        token_provider=lambda: token_with_role,
    )
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="personal.admin@gmail.com",
            display_name="Personal Admin",
            hospital_name="Alpha Medical",
            hospital_code="MC_ALPHA",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert res.outcome == "invitation_created"
    assert res.http_status == 201
    assert res.graph_invitation_id == "graph-inv-abc"
    assert res.invited_user_oid == "entra-guest-oid-999"
    assert captured_payloads[0]["sendInvitationMessage"] is True
    assert captured_payloads[0]["invitedUserEmailAddress"] == "personal.admin@gmail.com"
    assert captured_payloads[0]["invitedUserDisplayName"] == "Personal Admin"
    assert (
        captured_payloads[0]["inviteRedirectUrl"]
        == "https://admin.mediconnect.example/onboarding/invitation"
    )
    msg_body = captured_payloads[0]["invitedUserMessageInfo"]["customizedMessageBody"].lower()
    assert "password" in msg_body

    # 6. Graph HTTP 403 Authorization_RequestDenied
    p_403 = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    403, json={"error": {"code": "Authorization_RequestDenied"}}
                )
            )
        ),
        token_provider=lambda: token_with_role,
    )
    res_403 = p_403.send_invitation(
        GraphInvitationRequest(
            invited_email="x@hospital.org",
            display_name="X",
            hospital_name="Alpha",
            hospital_code="MC_ALPHA",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert res_403.outcome == "permission_denied"
    assert res_403.http_status == 403
    assert res_403.error_code == "Authorization_RequestDenied"

    # 7. Graph HTTP 400 failure captured safely
    p_400 = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    400,
                    json={
                        "error": {
                            "code": "Request_BadRequest",
                            "message": "External domain blocked by tenant policy.",
                        }
                    },
                )
            )
        ),
        token_provider=lambda: token_with_role,
    )
    res_400 = p_400.send_invitation(
        GraphInvitationRequest(
            invited_email="blocked@example.com",
            display_name="Blocked",
            hospital_name="Alpha",
            hospital_code="MC_ALPHA",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert res_400.outcome == "delivery_failed"
    assert res_400.http_status == 400
    assert "External domain blocked" in (res_400.error_detail or "")

    # 8. Graph throttling (429 with Retry-After -> retries and succeeds)
    attempts = {"count": 0}

    def _throttle_then_ok(_req: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(
            201,
            json={
                "id": "graph-inv-retry",
                "status": "PendingAcceptance",
                "invitedUser": {"id": "oid-after-retry"},
            },
        )

    p_429 = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_throttle_then_ok)),
        token_provider=lambda: token_with_role,
    )
    res_429 = p_429.send_invitation(
        GraphInvitationRequest(
            invited_email="retry@hospital.org",
            display_name="Retry Admin",
            hospital_name="Alpha",
            hospital_code="MC_ALPHA",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert attempts["count"] == 2
    assert res_429.outcome == "invitation_created"

    # 9. ACS Transactional Email Provider (not configured safely returns not_configured)
    acs = AzureCommunicationServicesEmailProvider(
        Settings(_env_file=None, environment="local", auth_mode="entra")  # type: ignore[call-arg]
    )
    acs_res = acs.send_email(
        TransactionalEmailMessage(
            email_type="appointment_confirmation",
            recipient_email="patient@example.com",
            recipient_name="Patient",
            subject="Confirmed",
            plain_body="Your appointment is confirmed.",
        )
    )
    assert acs_res.accepted is False
    assert acs_res.status == "not_configured"


def test_gmail_official_duplicate_failure_resend_cooldown_and_audit_visibility(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],
) -> None:
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # Frontend-supplied arbitrary external_subject_id on invite is strictly rejected (422)
    spoof_oid = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Spoofed OID Admin",
            "email": "spoof@gmail.com",
            "external_subject_id": "11111111-2222-3333-4444-555555555555",
        },
    )
    assert spoof_oid.status_code == 422

    # Personal Gmail invitation -> persists guest OID and masks it safely in API response
    fake_graph.oid_by_email["dr.personal@gmail.com"] = "a1b2c3d4-1111-4222-8333-1234567890ab"
    r1 = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Personal Email Admin",
            "email": "dr.personal@gmail.com",
        },
    )
    assert r1.status_code == 201
    b1 = r1.json()
    assert b1["invitation_status"] == "PendingInvitation"
    assert b1["lifecycle_stage"] == "Invitation Sent"
    assert b1["email_delivery_status"] == "invitation_created"
    assert b1["graph_http_status"] == 201
    assert b1["membership"]["graph_invitation_id"] == "graph-inv-1"
    assert b1["membership"]["role_name"] == "HospitalAdmin"
    assert b1["membership"]["invited_user_entra_oid_masked"] == "a1b2c3d4-****-****-7890ab"
    assert b1["membership"]["graph_redemption_status"] == "PendingAcceptance"

    # User detail drawer MUST include HospitalMembership invitation audit history!
    uid1 = b1["membership"]["user_id"]
    detail = client.get(f"/api/v1/platform/users/{uid1}", headers=sa_headers)
    assert detail.status_code == 200
    assert any(
        ev["event_type"] == "HospitalAdminInvitationCreated"
        for ev in detail.json()["audit_history"]
    )

    # Official email invitation + existing Entra guest already redeemed
    fake_graph.next_result = GraphInvitationResult(
        outcome="already_redeemed",
        http_status=201,
        graph_invitation_id="graph-inv-existing",
        invited_user_oid="b2c3d4e5-1111-4222-8333-abcdef123456",
        graph_status="Completed",
    )
    r2 = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Official Guest Admin",
            "email": "admin@hospital-network.org",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["email_delivery_status"] == "invitation_redeemed"
    assert r2.json()["lifecycle_stage"] == "Invitation Redeemed"
    assert r2.json()["membership"]["is_active"] is False  # Still requires Entra MFA verification

    # Duplicate invitation -> 409 Conflict
    dup = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Personal Email Admin",
            "email": "dr.personal@gmail.com",
        },
    )
    assert dup.status_code == 409

    # Invalid email -> 422
    bad_email = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Bad Email",
            "email": "not-an-email",
        },
    )
    assert bad_email.status_code == 422

    # Immediate resend right after successful send is blocked by cooldown (422)
    m1_id = b1["membership"]["membership_id"]
    too_soon = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m1_id}/resend-invitation",
        headers=sa_headers,
    )
    assert too_soon.status_code == 422
    assert "wait" in too_soon.json()["message"].lower()

    # Once cooldown elapses, resend succeeds and increments send_count to 2
    with session_factory() as db:
        inv_row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m1_id
            )
        ).scalar_one()
        inv_row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        db.commit()
    resend = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m1_id}/resend-invitation",
        headers=sa_headers,
    )
    assert resend.status_code == 200
    assert resend.json()["membership"]["send_count"] == 2

    # Failed Graph submission records Delivery Failed, guidance, and allows immediate retry!
    fake_graph.next_result = GraphInvitationResult(
        outcome="delivery_failed",
        http_status=400,
        error_code="Request_BadRequest",
        error_detail="The invite redirect URL field is invalid",
    )
    fail_inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Failed Delivery Admin",
            "email": "failed.invite@gmail.com",
        },
    )
    assert fail_inv.status_code == 201
    fb = fail_inv.json()
    assert fb["invitation_status"] == "Failed"
    assert fb["lifecycle_stage"] == "Delivery Failed"
    assert fb["email_delivery_status"] == "delivery_failed"
    assert fb["membership"]["send_count"] == 0
    assert "https://" in (fb["membership"]["failure_guidance"] or "")

    # Immediate retry after failure succeeds without cooldown block
    fail_mid = fb["membership"]["membership_id"]
    retry_ok = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{fail_mid}/resend-invitation",
        headers=sa_headers,
    )
    assert retry_ok.status_code == 200
    assert retry_ok.json()["lifecycle_stage"] == "Invitation Sent"
    assert retry_ok.json()["membership"]["send_count"] == 1


def test_oid_matching_mfa_email_only_rejection_manual_link_block_and_role_governance(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],
) -> None:
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    fake_graph.oid_by_email["oid-verified-invitee-111@mediconnect.local"] = (
        "oid-verified-invitee-111"
    )
    inv_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Outlook HospitalAdmin",
            "email": "oid-verified-invitee-111@mediconnect.local",
        },
    )
    assert inv_resp.status_code == 201
    m_id = inv_resp.json()["membership"]["membership_id"]
    u_id = inv_resp.json()["membership"]["user_id"]

    # 1. Manual arbitrary Entra OID linking is strictly blocked on BOTH membership & user endpoints
    manual_m = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/link-identity",
        headers=sa_headers,
        json={"external_subject_id": "99999999-1111-2222-3333-444444444444"},
    )
    assert manual_m.status_code == 403
    manual_u = client.post(
        f"/api/v1/platform/users/{u_id}/link-identity",
        headers=sa_headers,
        json={"external_subject_id": "99999999-1111-2222-3333-444444444444"},
    )
    assert manual_u.status_code == 403

    # 2. Cannot assign roles to unlinked pending invitation user (422) or assign SuperAdmin (403)
    assert (
        client.post(
            f"/api/v1/platform/users/{u_id}/roles",
            headers=sa_headers,
            json={"role_name": "Doctor"},
        ).status_code
        == 422
    )
    sa_esc = client.post(
        f"/api/v1/platform/users/{u_id}/roles",
        headers=sa_headers,
        json={"role_name": "SuperAdmin"},
    )
    assert sa_esc.status_code == 403

    # 3. Missing MFA on invitation redemption is rejected (403)
    no_mfa = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-verified-invitee-111"},
    )
    assert no_mfa.status_code == 403

    # 4. Patient / ExternalID provider rejected (403)
    ext_resp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:patient:oid-verified-invitee-111:mfa"},
    )
    assert ext_resp.status_code == 403

    # 5. Wrong Entra OID attempting redemption (403 / 404)
    wrong_oid = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-attacker-999:mfa"},
    )
    assert wrong_oid.status_code in (403, 404)

    with session_factory() as db:
        inv_id = db.execute(
            select(HospitalAdminInvitation.invitation_id).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
    wrong_explicit = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-attacker-999:mfa"},
        json={"invitation_id": inv_id},
    )
    assert wrong_explicit.status_code == 403

    # 6. Email-only linking rejected when no Entra guest OID is bound (403)
    fake_graph.next_result = GraphInvitationResult(
        outcome="invitation_created",
        http_status=201,
        graph_invitation_id="graph-inv-no-oid",
        invited_user_oid=None,
        graph_status="PendingAcceptance",
    )
    unbound_inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Email Only Test",
            "email": "oid-emailonly-555@mediconnect.local",
        },
    )
    assert unbound_inv.status_code == 201
    unbound_inv_id = unbound_inv.json()["membership"]["invitation_id"]
    email_only_attempt = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-emailonly-555:mfa"},
        json={"invitation_id": unbound_inv_id},
    )
    assert email_only_attempt.status_code == 403

    # 7. Correct verified Entra OID + MFA redeems and activates ONLY HospitalAdmin
    ok_resp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-verified-invitee-111:mfa"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["invitation_status"] == "Accepted"
    assert body["delivery_status"] == "membership_active"
    assert body["roles"] == ["HospitalAdmin"]
    assert body["already_accepted"] is False

    # Repeat redemption is idempotent (already_accepted=True)
    ok_repeat = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-verified-invitee-111:mfa"},
    )
    assert ok_repeat.status_code == 200
    assert ok_repeat.json()["already_accepted"] is True

    # Invitee accesses Hospital 1 (200), CANNOT access SuperAdmin routes (403),
    # and CANNOT be escalated to SuperAdmin via ordinary role endpoint (403)
    ha_headers = {
        "Authorization": "Bearer dev:hospitaladmin:oid-verified-invitee-111:mfa",
        "X-Hospital-ID": "1",
    }
    assert client.get("/api/v1/hospital/departments", headers=ha_headers).status_code == 200
    assert client.get("/api/v1/platform/dashboard", headers=ha_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/platform/users/{u_id}/roles",
            headers=sa_headers,
            json={"role_name": "SuperAdmin"},
        ).status_code
        == 403
    )

    # SuperAdmin cannot be invited as HospitalAdmin (role separation)
    sa_as_ha = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "SuperAdmin",
            "email": "super@mediconnect.local",
        },
    )
    assert sa_as_ha.status_code == 422

    with session_factory() as db:
        roles = list(
            db.execute(
                select(Role.role_name)
                .join(UserRole, UserRole.role_id == Role.role_id)
                .join(UserAccount, UserAccount.user_id == UserRole.user_id)
                .where(UserAccount.external_subject_id == "oid-verified-invitee-111")
            ).scalars()
        )
        assert roles == [RoleName.HOSPITAL_ADMIN.value]
        audit_types = {e.event_type for e in db.execute(select(AuditEvent)).scalars()}
        assert "HospitalAdminManualLinkBlocked" in audit_types
        assert "PlatformSuperAdminEscalationBlocked" in audit_types
        assert "HospitalAdminInvitationUnbound" in audit_types
        assert "HospitalAdminInvitationAccepted" in audit_types
        assert "HospitalAdminIdentityLinked" in audit_types
        assert "HospitalAdminMembershipActivated" in audit_types

    # 8. Revoked invitation cannot be redeemed or resent
    fake_graph.oid_by_email["revoked@gmail.com"] = "oid-revoked-222"
    rev_inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={"hospital_id": 1, "full_name": "Revoked Admin", "email": "revoked@gmail.com"},
    )
    rev_m_id = rev_inv.json()["membership"]["membership_id"]
    assert (
        client.post(
            f"/api/v1/platform/hospital-admins/memberships/{rev_m_id}/revoke",
            headers=sa_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/platform/hospital-admins/memberships/{rev_m_id}/resend-invitation",
            headers=sa_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/identity/invitations/accept",
            headers={"Authorization": "Bearer dev:hospitaladmin:oid-revoked-222:mfa"},
        ).status_code
        == 403
    )

    # 9. Expired invitation cannot be redeemed
    fake_graph.oid_by_email["expired@gmail.com"] = "oid-expired-333"
    exp_inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={"hospital_id": 1, "full_name": "Expired Admin", "email": "expired@gmail.com"},
    )
    exp_m_id = exp_inv.json()["membership"]["membership_id"]
    with session_factory() as db:
        row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == exp_m_id
            )
        ).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()
    assert (
        client.post(
            "/api/v1/identity/invitations/accept",
            headers={"Authorization": "Bearer dev:hospitaladmin:oid-expired-333:mfa"},
        ).status_code
        == 403
    )
    with session_factory() as db:
        m = db.execute(
            select(HospitalMembership).where(HospitalMembership.membership_id == exp_m_id)
        ).scalar_one()
        assert m.is_active is False


def test_professional_email_templates_xss_safety_and_branded_html_dispatch() -> None:
    # 1. Graph plain-text custom message stays concise (<= 250 chars) even with long hospital names
    short_msg = render_graph_b2b_custom_message(
        display_name="Binil Vincent",
        hospital_name="Apollo Medical Centre, Kottayam",
        hospital_code="MC_APOLLO_KTM",
    )
    assert len(short_msg) <= 250
    assert "Binil Vincent" in short_msg
    assert "HospitalAdmin" in short_msg
    assert "MC_APOLLO_KTM" in short_msg
    assert "password" in short_msg.lower()

    long_msg = render_graph_b2b_custom_message(
        display_name="Dr. Very Long Administrator Full Name",
        hospital_name=(
            "International Super Specialty Multi-Campus Academic Medical Research Hospital Center"
        ),
        hospital_code="MC_LONG_HOSP_001",
    )
    assert len(long_msg) <= 250
    assert "HospitalAdmin" in long_msg

    # 2. Branded HTML template escapes XSS payloads and blocks non-HTTPS CTA URLs
    rendered = render_hospital_admin_invitation_email(
        display_name='<script>alert("xss")</script> Binil',
        invited_email="binilvincent80@gmail.com",
        hospital_name="Apollo & Care <Hospital>",
        hospital_code="MC_APOLLO_KTM",
        redeem_url="https://login.microsoftonline.com/redeem?rd=abc123",
        expires_at=datetime(2026, 12, 27, 14, 41, tzinfo=UTC),
    )
    assert "<script>" not in rendered.html_body
    assert "&lt;script&gt;" in rendered.html_body
    assert "Apollo &amp; Care &lt;Hospital&gt;" in rendered.html_body
    assert "HospitalAdmin (Fixed)" in rendered.html_body
    assert "December 27, 2026 at 14:41 UTC" in rendered.html_body
    assert "https://login.microsoftonline.com/redeem?rd=abc123" in rendered.html_body
    assert "never generates, stores, or emails passwords" in rendered.html_body.lower()

    with pytest.raises(ValueError, match="https://"):
        render_hospital_admin_invitation_email(
            display_name="Test",
            invited_email="test@gmail.com",
            hospital_name="Alpha",
            hospital_code="MC_ALPHA",
            redeem_url="javascript:alert(1)",
        )

    # 3. Reusable transactional email template renders cleanly
    tx_email = render_transactional_notification_email(
        subject="Appointment Confirmed",
        eyebrow="Patient Care",
        heading="Your appointment is confirmed",
        recipient_name="Asha Menon",
        summary_lines=["Your consultation has been scheduled."],
        details=[("Hospital", "Apollo Medical Centre"), ("Department", "Cardiology")],
        cta_label="View Appointment",
        cta_url="https://patient.mediconnect.example/appointments/42",
    )
    assert "Asha Menon" in tx_email.html_body
    assert "Cardiology" in tx_email.plain_body

    # 4. Branded HTML mode: Graph runs with sendInvitationMessage=False and dispatches via ACS
    class FakeTransactionalEmail(TransactionalEmailProvider):
        def __init__(self, *, succeed: bool = True) -> None:
            self.succeed = succeed
            self.messages: list[TransactionalEmailMessage] = []

        def send_email(self, message: TransactionalEmailMessage) -> TransactionalEmailReceipt:
            self.messages.append(message)
            if not self.succeed:
                return TransactionalEmailReceipt(
                    accepted=False,
                    provider="azure_communication_services",
                    status="failed",
                    error_code="acs_send_failed",
                    error_detail="ACS rejected sender domain.",
                )
            return TransactionalEmailReceipt(
                accepted=True,
                provider="azure_communication_services",
                provider_message_ref="acs-msg-001",
                status="accepted",
            )

    branded_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        email_branded_html_invitations=True,
        email_from_address="donotreply@mediconnect.example",
        acs_email_endpoint="https://acs-mediconnect.communication.azure.com",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="client_secret",
        graph_client_secret="test-secret-not-real",
    )
    graph_payloads: list[dict[str, Any]] = []

    def _branded_graph_handler(request: httpx.Request) -> httpx.Response:
        graph_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            201,
            json={
                "id": "graph-inv-branded-1",
                "status": "PendingAcceptance",
                "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?rd=branded",
                "invitedUser": {"id": "entra-guest-oid-branded-1"},
            },
        )

    fake_acs = FakeTransactionalEmail(succeed=True)
    branded_provider = MicrosoftGraphInvitationProvider(
        branded_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_branded_graph_handler)),
        token_provider=lambda: "mock-token",
        transactional_email_provider=fake_acs,
    )
    b_res = branded_provider.send_invitation(
        GraphInvitationRequest(
            invited_email="binilvincent80@gmail.com",
            display_name="Binil Vincent",
            hospital_name="Apollo Medical Centre, Kottayam",
            hospital_code="MC_APOLLO_KTM",
            redirect_url="https://myapplications.microsoft.com",
        )
    )
    assert b_res.outcome == "invitation_created"
    assert b_res.invited_user_oid == "entra-guest-oid-branded-1"
    assert graph_payloads[0]["sendInvitationMessage"] is False
    assert len(fake_acs.messages) == 1
    assert fake_acs.messages[0].html_body is not None
    assert "Accept Invitation &amp; Sign In" in fake_acs.messages[0].html_body
    assert "https://login.microsoftonline.com/redeem?rd=branded" in fake_acs.messages[0].html_body

    # When ACS fails, Graph guest OID is still preserved and delivery_failed is honestly returned
    failing_acs = FakeTransactionalEmail(succeed=False)
    failing_provider = MicrosoftGraphInvitationProvider(
        branded_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_branded_graph_handler)),
        token_provider=lambda: "mock-token",
        transactional_email_provider=failing_acs,
    )
    f_res = failing_provider.send_invitation(
        GraphInvitationRequest(
            invited_email="binilvincent80@gmail.com",
            display_name="Binil Vincent",
            hospital_name="Apollo Medical Centre, Kottayam",
            hospital_code="MC_APOLLO_KTM",
            redirect_url="https://myapplications.microsoft.com",
        )
    )
    assert f_res.outcome == "delivery_failed"
    assert f_res.invited_user_oid == "entra-guest-oid-branded-1"
    assert f_res.error_code == "acs_send_failed"

    # 5. Role-aware rendering (Doctor vs HospitalAdmin) + Outlook VML bulletproof CTA button
    assert "v:roundrect" in rendered.html_body
    assert "#0F766E" in rendered.html_body
    assert "#080F23" in rendered.html_body
    assert rendered.subject == "Invitation to administer Apollo & Care <Hospital> on MediConnect"

    doctor_rendered = render_hospital_admin_invitation_email(
        display_name="Dr. Meera Nair",
        invited_email="meera.nair@hospital.org",
        hospital_name="Apollo Medical Centre, Kottayam",
        hospital_code="MC_APOLLO_KTM",
        redeem_url="https://login.microsoftonline.com/redeem?rd=doc456",
        role_label="Doctor",
    )
    assert doctor_rendered.subject == (
        "Invitation to join Apollo Medical Centre, Kottayam as Doctor on MediConnect"
    )
    assert "Clinical Invitation" in doctor_rendered.html_body
    assert "HospitalAdmin (Fixed)" not in doctor_rendered.html_body
    assert ">Doctor<" in doctor_rendered.html_body.replace("\n", "").replace(" ", "")

    # 6. MicrosoftGraphMailProvider: missing Mail.Send rejected before HTTP call
    graph_mail_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        email_from_address="mediconnect.admin@obnimmygmail.onmicrosoft.com",
        email_branded_html_invitations=True,
        email_html_transport="graph_mail",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="client_secret",
        graph_client_secret="test-secret-not-real",
    )
    assert graph_mail_cfg.resolved_branded_html_transport == "graph_mail"
    assert graph_mail_cfg.use_branded_html_invitations is True

    token_invite_only = jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": ["User.Invite.All"]},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    mail_missing_role = MicrosoftGraphMailProvider(
        graph_mail_cfg,
        token_provider=lambda: token_invite_only,
    )
    missing_role_receipt = mail_missing_role.send_email(
        TransactionalEmailMessage(
            email_type="onboarding_notification",
            recipient_email="binilvincent80@gmail.com",
            recipient_name="Binil Vincent",
            subject=rendered.subject,
            plain_body=rendered.plain_body,
            html_body=rendered.html_body,
        )
    )
    assert missing_role_receipt.accepted is False
    assert missing_role_receipt.error_code == "missing_mail_send"
    assert "Mail.Send" in (missing_role_receipt.error_detail or "")

    # 7. End-to-end Graph B2B (sendInvitationMessage=False) + Graph sendMail (202 Accepted)
    token_invite_and_mail = jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": ["User.Invite.All", "Mail.Send"]},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    e2e_calls: list[tuple[str, dict[str, Any]]] = []

    def _e2e_graph_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        e2e_calls.append((str(request.url), body))
        if str(request.url).endswith("/invitations"):
            return httpx.Response(
                201,
                json={
                    "id": "graph-inv-mail-1",
                    "status": "PendingAcceptance",
                    "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?rd=graphmail",
                    "invitedUser": {"id": "entra-guest-oid-mail-1"},
                },
            )
        if "/sendMail" in str(request.url):
            return httpx.Response(202, headers={"request-id": "graph-mail-req-1"})
        return httpx.Response(404)

    graph_mail_inv_provider = MicrosoftGraphInvitationProvider(
        graph_mail_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_e2e_graph_handler)),
        token_provider=lambda: token_invite_and_mail,
    )
    gm_res = graph_mail_inv_provider.send_invitation(
        GraphInvitationRequest(
            invited_email="binilvincent80@gmail.com",
            display_name="Binil Vincent",
            hospital_name="Apollo Medical Centre, Kottayam",
            hospital_code="MC_APOLLO_KTM",
            redirect_url="https://myapplications.microsoft.com",
            role_label="Doctor",
        )
    )
    assert gm_res.outcome == "invitation_created"
    assert gm_res.invited_user_oid == "entra-guest-oid-mail-1"
    assert len(e2e_calls) == 2
    assert e2e_calls[0][1]["sendInvitationMessage"] is False
    assert "/users/mediconnect.admin%40obnimmygmail.onmicrosoft.com/sendMail" in e2e_calls[1][0]
    sent_msg = e2e_calls[1][1]["message"]
    assert sent_msg["subject"] == (
        "Invitation to join Apollo Medical Centre, Kottayam as Doctor on MediConnect"
    )
    assert sent_msg["body"]["contentType"] == "HTML"
    assert "https://login.microsoftonline.com/redeem?rd=graphmail" in sent_msg["body"]["content"]
    assert "v:roundrect" in sent_msg["body"]["content"]

    # 8. MailboxNotEnabledForRESTAPI returns clear Exchange Online guidance
    mailbox_err_provider = MicrosoftGraphMailProvider(
        graph_mail_cfg,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    404,
                    json={
                        "error": {
                            "code": "MailboxNotEnabledForRESTAPI",
                            "message": (
                                "The mailbox is either inactive, soft-deleted, "
                                "or hosted on-premise."
                            ),
                        }
                    },
                )
            )
        ),
        token_provider=lambda: token_invite_and_mail,
    )
    mb_receipt = mailbox_err_provider.send_email(
        TransactionalEmailMessage(
            email_type="onboarding_notification",
            recipient_email="binilvincent80@gmail.com",
            recipient_name="Binil Vincent",
            subject="Test",
            plain_body="Plain",
            html_body="<p>HTML</p>",
        )
    )
    assert mb_receipt.accepted is False
    assert mb_receipt.error_code == "MailboxNotEnabledForRESTAPI"
    assert "Exchange Online" in (mb_receipt.error_detail or "")
