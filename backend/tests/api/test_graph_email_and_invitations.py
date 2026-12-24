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
    DisabledEntraDirectoryProvider,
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
from app.modules.platform.router import get_directory_provider, get_invitation_provider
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
    app.dependency_overrides[get_directory_provider] = lambda: DisabledEntraDirectoryProvider()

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

    def _forbid_http(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected live HTTP call in test: {request.method} {request.url}")

    # 2. Plain HTTP and localhost redirect URLs fail fast with actionable guidance
    p_local = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_forbid_http)),
        token_provider=lambda: "mock-graph-token",
    )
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

    p_auth_fail = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_forbid_http)),
        token_provider=_raise_auth,
    )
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
    p_no_role = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_forbid_http)),
        token_provider=lambda: token_without_role,
    )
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
    assert f_res.outcome == "email_delivery_failed"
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
    def _forbid_mail_http(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected Graph sendMail HTTP call: {request.url}")

    mail_missing_role = MicrosoftGraphMailProvider(
        graph_mail_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_forbid_mail_http)),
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

    # 9. Empty-body 401 with Mail.Send token reports Exchange Online guidance
    empty_401_provider = MicrosoftGraphMailProvider(
        graph_mail_cfg,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    401,
                    headers={"request-id": "req-401-empty"},
                )
            )
        ),
        token_provider=lambda: token_invite_and_mail,
    )
    empty_401_receipt = empty_401_provider.send_email(
        TransactionalEmailMessage(
            email_type="onboarding_notification",
            recipient_email="binilvincent80@gmail.com",
            recipient_name="Binil Vincent",
            subject="Test",
            plain_body="Plain",
            html_body="<p>HTML</p>",
        )
    )
    assert empty_401_receipt.accepted is False
    assert empty_401_receipt.error_code == "graph_mail_http_401"
    assert empty_401_receipt.provider_message_ref == "req-401-empty"
    assert "Exchange Online" in (empty_401_receipt.error_detail or "")
    assert "Grant Mail.Send" not in (empty_401_receipt.error_detail or "")

    # 10. 403 ErrorAccessDenied reports Exchange Application Access Policy guidance
    policy_403_provider = MicrosoftGraphMailProvider(
        graph_mail_cfg,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    403,
                    headers={"request-id": "req-403-policy"},
                    json={"error": {"code": "ErrorAccessDenied"}},
                )
            )
        ),
        token_provider=lambda: token_invite_and_mail,
    )
    policy_receipt = policy_403_provider.send_email(
        TransactionalEmailMessage(
            email_type="onboarding_notification",
            recipient_email="binilvincent80@gmail.com",
            recipient_name="Binil Vincent",
            subject="MediConnect Email Delivery Test",
            plain_body="Plain test",
            html_body="<p>HTML test</p>",
        )
    )
    assert policy_receipt.accepted is False
    assert policy_receipt.error_code == "ErrorAccessDenied"
    assert "Application Access Policies" in (policy_receipt.error_detail or "")

    # 11. Valid sendMail request with save_to_sent_items=True & invalid recipient rejection
    captured_mail_req: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def _capture_mail_handler(request: httpx.Request) -> httpx.Response:
        captured_mail_req.append(
            (
                str(request.url),
                dict(request.headers),
                json.loads(request.content.decode("utf-8")),
            )
        )
        return httpx.Response(202, headers={"request-id": "req-save-sent-1"})

    save_sent_provider = MicrosoftGraphMailProvider(
        graph_mail_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_capture_mail_handler)),
        token_provider=lambda: token_invite_and_mail,
        save_to_sent_items=True,
    )
    bad_recip = save_sent_provider.send_email(
        TransactionalEmailMessage(
            email_type="onboarding_notification",
            recipient_email="not-an-email",
            recipient_name="Bad",
            subject="Test",
            plain_body="Plain",
            html_body="<p>Test</p>",
        )
    )
    assert bad_recip.accepted is False
    assert bad_recip.error_code == "invalid_recipient_email"
    assert len(captured_mail_req) == 0

    ok_receipt = save_sent_provider.send_email(
        TransactionalEmailMessage(
            email_type="onboarding_notification",
            recipient_email="approved.tester@example.com",
            recipient_name="Approved Tester",
            subject="MediConnect Email Delivery Test",
            plain_body="Simple test message.",
            html_body="<p>Simple test message.</p>",
        )
    )
    assert ok_receipt.accepted is True
    assert len(captured_mail_req) == 1
    req_url, req_headers, req_body = captured_mail_req[0]
    assert req_url.endswith(
        "/users/mediconnect.admin%40obnimmygmail.onmicrosoft.com/sendMail"
    )
    assert req_headers.get("content-type") == "application/json"
    assert req_headers.get("authorization", "").startswith("Bearer ")
    assert req_body["saveToSentItems"] is True
    assert req_body["message"]["subject"] == "MediConnect Email Delivery Test"
    assert req_body["message"]["body"]["contentType"] == "HTML"
    assert req_body["message"]["toRecipients"][0]["emailAddress"]["address"] == (
        "approved.tester@example.com"
    )

    # 12. Platform failure guidance classifies Exchange Online vs Mail.Send accurately
    from app.modules.platform.service import _derive_failure_guidance

    exo_guidance = _derive_failure_guidance(
        "delivery_failed",
        empty_401_receipt.error_detail,
    )
    assert exo_guidance is not None
    assert "Exchange Online" in exo_guidance
    assert "User.Invite.All" not in exo_guidance

    mail_send_guidance = _derive_failure_guidance(
        "delivery_failed",
        "Microsoft Graph app token is missing required application permission 'Mail.Send'",
    )
    assert mail_send_guidance is not None
    assert "Mail.Send" in mail_send_guidance
    assert "User.Invite.All" not in mail_send_guidance


def test_redirect_url_environment_validation_and_missing_branded_provider() -> None:
    """Verify startup/runtime redirect URL invariants and fail-closed branded email provider."""
    base_prod_kwargs: dict[str, Any] = {
        "_env_file": None,
        "environment": "production",
        "debug": False,
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://@sql-mc-prod.database.windows.net:1433/MediConnectProd"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "entra_managed_identity",
        "azure_client_id": "11111111-2222-3333-4444-555555555555",
        "db_encrypt": True,
        "db_trust_server_certificate": False,
        "auth_mode": "entra",
        "entra_staff_tenant_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "entra_staff_client_id": "22222222-3333-4444-5555-666666666666",
        "entra_staff_audience": "api://mediconnect-api",
        "entra_patient_tenant_id": "ffffffff-1111-2222-3333-444444444444",
        "entra_patient_client_id": "33333333-4444-5555-6666-777777777777",
        "entra_patient_subdomain": "mediconnectpatients",
        "entra_patient_audience": "api://mediconnect-api",
        "email_provider": "microsoft_graph",
        "graph_tenant_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "graph_auth_mode": "managed_identity",
        "cors_origins": ["https://admin.mediconnect.example"],
    }

    # 1. Production rejects temporary Cloudflare / tunnel domains, localhost, and generic fallback
    for bad_prod_url in (
        "https://other-mph-effective-textiles.trycloudflare.com/onboarding/invitation",
        "https://demo-app.ngrok-free.app/onboarding/invitation",
        "https://localhost:5175/onboarding/invitation",
        "https://myapplications.microsoft.com",
        "https://evil.attacker.example/onboarding/invitation",
        "https://admin.mediconnect.example/onboarding/invitation?next=https://evil.example",
        "https://user:pass@admin.mediconnect.example/onboarding/invitation",
        "",
    ):
        with pytest.raises(ValueError):
            Settings(**base_prod_kwargs, mediconnect_invitation_redirect_url=bad_prod_url)

    # 2. Production accepts permanent approved HTTPS MediConnect origin
    valid_prod_cfg = Settings(
        **base_prod_kwargs,
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )
    assert (
        valid_prod_cfg.mediconnect_invitation_redirect_url
        == "https://admin.mediconnect.example/onboarding/invitation"
    )

    # 3. Local dev may use an explicit HTTPS dev URL when needed, never hardcoded
    local_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://dev-tunnel.trycloudflare.com/onboarding/invitation",
    )
    assert local_cfg.mediconnect_invitation_redirect_url.startswith("https://")

    # 4. Branded HTML enabled without ACS or Graph Mail fails closed (no silent fallback)
    missing_provider_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        email_branded_html_invitations=True,
        email_from_address="",
        acs_email_endpoint="",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )
    def _forbid_missing_provider_http(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected HTTP call: {request.url}")

    provider = MicrosoftGraphInvitationProvider(
        missing_provider_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_forbid_missing_provider_http)),
        token_provider=lambda: "mock-token",
    )
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="admin@hospital.org",
            display_name="Hospital Admin",
            hospital_name="Apollo Medical Centre",
            hospital_code="MC_APOLLO",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert res.outcome == "not_configured"
    assert res.error_code == "branded_email_provider_not_configured"
    assert "ACS_EMAIL_ENDPOINT" in (res.error_detail or "")


def test_native_graph_b2b_invitation_works_without_exchange_online_or_mail_send() -> None:
    """Native Graph B2B works with User.Invite.All only, no Mail.Send, no Exchange mailbox."""
    native_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        email_branded_html_invitations=False,
        email_html_transport="auto",
        email_from_address="",
        acs_email_endpoint="",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="client_secret",
        graph_client_secret="test-secret-not-real",
        mediconnect_invitation_redirect_url="https://myapplications.microsoft.com",
    )
    assert native_cfg.is_graph_invitation_configured is True
    assert native_cfg.use_branded_html_invitations is False
    assert native_cfg.resolved_branded_html_transport is None

    # Token has ONLY User.Invite.All — Mail.Send is intentionally absent
    invite_only_token = jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": ["User.Invite.All"]},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    calls: list[tuple[str, dict[str, Any]]] = []

    def _native_graph_handler(request: httpx.Request) -> httpx.Response:
        calls.append((str(request.url), json.loads(request.content.decode("utf-8"))))
        assert "/sendMail" not in str(request.url)
        return httpx.Response(
            201,
            json={
                "id": "graph-inv-native-1",
                "status": "PendingAcceptance",
                "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?rd=native1",
                "invitedUser": {"id": "entra-guest-oid-native-1"},
            },
        )

    provider = MicrosoftGraphInvitationProvider(
        native_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_native_graph_handler)),
        token_provider=lambda: invite_only_token,
    )
    result = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="hospital.admin@example.org",
            display_name="Hospital Admin",
            hospital_name="Apollo Medical Centre, Kottayam",
            hospital_code="MC_APOLLO_KTM",
            redirect_url=native_cfg.mediconnect_invitation_redirect_url,
            from_name=native_cfg.email_from_name,
            role_label="HospitalAdmin",
        )
    )

    assert result.outcome == "invitation_created"
    assert result.delivery_mode == "graph_b2b_invitation"
    assert result.graph_invitation_id == "graph-inv-native-1"
    assert result.invited_user_oid == "entra-guest-oid-native-1"
    assert len(calls) == 1
    assert calls[0][0].endswith("/invitations")
    payload = calls[0][1]
    assert payload["sendInvitationMessage"] is True
    assert payload["inviteRedirectUrl"] == "https://myapplications.microsoft.com"
    msg = payload["invitedUserMessageInfo"]["customizedMessageBody"]
    assert "HospitalAdmin" in msg
    assert "Apollo Medical Centre, Kottayam" in msg
    assert "<html" not in msg.lower()


def test_bound_invitation_me_guidance_resend_preservation_and_redemption(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],
) -> None:
    """Verify /identity/me returns INVITATION_ACCEPTANCE_REQUIRED for bound invite OIDs,
    failed secondary resends don't poison live invitations, and bound Failed rows redeem cleanly."""
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}
    fake_graph.oid_by_email["oid-bound-invitee-777@mediconnect.local"] = "oid-bound-invitee-777"

    inv_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Bound Invitee",
            "email": "oid-bound-invitee-777@mediconnect.local",
        },
    )
    assert inv_resp.status_code == 201
    m_id = inv_resp.json()["membership"]["membership_id"]

    # 1. Before redemption, GET /identity/me with matching Entra OID returns 403
    #    INVITATION_ACCEPTANCE_REQUIRED (never auto-provisions on GET)
    me_pending = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-bound-invitee-777:mfa"},
    )
    assert me_pending.status_code == 403
    assert me_pending.json()["error"] == "INVITATION_ACCEPTANCE_REQUIRED"

    # Unrelated account still gets ACCOUNT_NOT_PROVISIONED
    me_other = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-wrong-user-888:mfa"},
    )
    assert me_other.status_code == 403
    assert me_other.json()["error"] == "ACCOUNT_NOT_PROVISIONED"

    # 2. Failed subsequent resend preserves Pending status when Graph OID is already bound
    with session_factory() as db:
        row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
        row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        db.commit()

    fake_graph.next_result = GraphInvitationResult(
        outcome="delivery_failed",
        http_status=201,
        graph_invitation_id="graph-inv-resend-401",
        invited_user_oid="oid-bound-invitee-777",
        error_code="graph_mail_http_401",
        error_detail="Exchange Online rejected sendMail (HTTP 401).",
    )
    resend_fail = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert resend_fail.status_code == 502
    assert resend_fail.json()["error"] == "graph_mail_http_401"
    assert resend_fail.json()["submitted"] is True
    with session_factory() as db:
        row_after = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
        assert row_after.invitation_status == "Pending"
        assert row_after.delivery_status == "delivery_failed"

    # 3. Even if an existing legacy DB row already had InvitationStatus='Failed' with a bound
    #    GraphInvitationID + InvitedUserEntraOID, /identity/me detects it and /invitations/accept
    #    redeems cleanly after MFA + immutable OID verification!
    with session_factory() as db:
        row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
        row.invitation_status = "Failed"
        db.commit()

    me_legacy_failed = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-bound-invitee-777:mfa"},
    )
    assert me_legacy_failed.status_code == 403
    assert me_legacy_failed.json()["error"] == "INVITATION_ACCEPTANCE_REQUIRED"

    accept_resp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-bound-invitee-777:mfa"},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["invitation_status"] == "Accepted"
    assert accept_resp.json()["roles"] == ["HospitalAdmin"]

    # After acceptance, GET /identity/me succeeds with 200 OK and active HospitalAdmin membership
    me_active = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-bound-invitee-777:mfa"},
    )
    assert me_active.status_code == 200
    assert me_active.json()["roles"] == ["HospitalAdmin"]
    assert me_active.json()["account_status"] == "Active"

    # 4. Entra B2B #EXT# guest UPN matches invited email safely; mismatched email still blocked
    from app.core.security import AuthenticatedUser
    from app.modules.identity.service import _token_email_matches_invited_email
    from app.shared.constants.statuses import IdentityProvider

    ext_guest_user = AuthenticatedUser(
        subject_id="4340da2b-a272-47a8-a687-47cfd553b092",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="binilvincent80_gmail.com#EXT#@obnimmygmail.onmicrosoft.com",
        mfa_verified=True,
    )
    assert _token_email_matches_invited_email(ext_guest_user, "binilvincent80@gmail.com") is True
    assert _token_email_matches_invited_email(ext_guest_user, "other.user@gmail.com") is False


def test_graph_provider_reliability_403_429_500_and_ambiguous_timeout() -> None:
    """Verify retry policy, Retry-After, diagnostic IDs, and no-retry on 403/ReadTimeout."""
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )
    token_with_role = jwt.encode(
        {"aud": "https://graph.microsoft.com", "roles": ["User.Invite.All"]},
        "test-signing-key-at-least-32-bytes-long!!",
        algorithm="HS256",
    )
    req = GraphInvitationRequest(
        invited_email="doctor.audit@hospital.org",
        display_name="Dr Audit",
        hospital_name="Alpha Medical",
        hospital_code="MC_ALPHA",
        redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )

    # 1. HTTP 403 tenant_invitations_blocked: never retried, preserves request & correlation IDs
    calls_403 = 0

    def _handler_403(_request: httpx.Request) -> httpx.Response:
        nonlocal calls_403
        calls_403 += 1
        return httpx.Response(
            403,
            headers={
                "request-id": "req-403-001",
                "client-request-id": "corr-403-001",
            },
            json={
                "error": {
                    "code": "Forbidden",
                    "message": (
                        "Invitations are blocked for this directory due to suspicious activity."
                    ),
                }
            },
        )

    res_403 = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler_403)),
        token_provider=lambda: token_with_role,
    ).send_invitation(req)
    assert calls_403 == 1
    assert res_403.outcome == "permission_denied"
    assert res_403.http_status == 403
    assert res_403.tenant_invitations_blocked is True
    assert res_403.error_code == "tenant_invitations_blocked"
    assert res_403.graph_error_code == "Forbidden"
    assert res_403.graph_invitation_id is None
    assert res_403.graph_request_id == "req-403-001"
    assert res_403.graph_correlation_id == "corr-403-001"
    assert res_403.email_delivery_status == "not_sent"

    # 2. HTTP 429 with large Retry-After (>2s): does not sleep/retry, surfaces retry_after_seconds
    calls_429_long = 0

    def _handler_429_long(_request: httpx.Request) -> httpx.Response:
        nonlocal calls_429_long
        calls_429_long += 1
        return httpx.Response(
            429,
            headers={
                "Retry-After": "30",
                "request-id": "req-429-001",
                "client-request-id": "corr-429-001",
            },
            json={"error": {"code": "TooManyRequests", "message": "Throttled"}},
        )

    res_429_long = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler_429_long)),
        token_provider=lambda: token_with_role,
    ).send_invitation(req)
    assert calls_429_long == 1
    assert res_429_long.outcome == "throttled"
    assert res_429_long.http_status == 429
    assert res_429_long.retry_after_seconds == 30
    assert res_429_long.graph_request_id == "req-429-001"
    assert res_429_long.graph_correlation_id == "corr-429-001"

    # 3. HTTP 429 with Retry-After=0: bounded retry succeeds on 2nd attempt
    calls_429_short = 0

    def _handler_429_short(_request: httpx.Request) -> httpx.Response:
        nonlocal calls_429_short
        calls_429_short += 1
        if calls_429_short == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(
            201,
            headers={"request-id": "req-201-after-429", "client-request-id": "corr-201"},
            json={
                "id": "graph-inv-after-429",
                "status": "PendingAcceptance",
                "invitedUser": {"id": "oid-after-429"},
            },
        )

    res_429_short = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler_429_short)),
        token_provider=lambda: token_with_role,
    ).send_invitation(req)
    assert calls_429_short == 2
    assert res_429_short.outcome == "invitation_created"
    assert res_429_short.graph_invitation_id == "graph-inv-after-429"

    # 4. HTTP 500 transient error: bounded to max 2 attempts, preserves request/correlation IDs
    calls_500 = 0

    def _handler_500(_request: httpx.Request) -> httpx.Response:
        nonlocal calls_500
        calls_500 += 1
        return httpx.Response(
            500,
            headers={"request-id": f"req-500-{calls_500}", "client-request-id": "corr-500"},
            json={"error": {"code": "InternalServerError", "message": "Transient error"}},
        )

    res_500 = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler_500)),
        token_provider=lambda: token_with_role,
    ).send_invitation(req)
    assert calls_500 == 2
    assert res_500.outcome == "delivery_failed"
    assert res_500.http_status == 500
    assert res_500.graph_request_id == "req-500-2"
    assert res_500.graph_correlation_id == "corr-500"
    assert res_500.error_code == "InternalServerError"

    # 5. Network ReadTimeout after submission: NEVER auto-retries (at most 1 attempt)
    calls_timeout = 0

    def _handler_read_timeout(request: httpx.Request) -> httpx.Response:
        nonlocal calls_timeout
        calls_timeout += 1
        raise httpx.ReadTimeout("Timed out waiting for Graph response", request=request)

    res_timeout = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler_read_timeout)),
        token_provider=lambda: token_with_role,
    ).send_invitation(req)
    assert calls_timeout == 1
    assert res_timeout.outcome == "delivery_failed"
    assert res_timeout.error_code == "graph_timeout_ambiguous"
    assert res_timeout.email_delivery_status == "not_sent"


def test_invitation_duplicate_prevention_403_resubmission_and_staff_safeguards(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],
) -> None:
    """Verify duplicate prevention, 403 block -> authorized resubmit, and staff safeguards."""
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # 1. Initial invite blocked by Graph 403 tenant_invitations_blocked
    fake_graph.next_result = GraphInvitationResult(
        outcome="permission_denied",
        http_status=403,
        graph_request_id="req-blocked-1",
        graph_correlation_id="corr-blocked-1",
        tenant_invitations_blocked=True,
        email_delivery_status="not_sent",
        error_code="tenant_invitations_blocked",
        error_detail="Invitations are blocked for this directory due to suspicious activity.",
    )
    invite_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Blocked Admin",
            "email": "oid-unblocked-001@mediconnect.local",
        },
    )
    assert invite_resp.status_code == 201
    body = invite_resp.json()
    m_id = body["membership"]["membership_id"]
    assert body["invitation_status"] == "Failed"
    assert body["email_delivery_status"] == "delivery_failed"
    assert body["membership"]["tenant_invitations_blocked"] is True
    assert body["membership"]["can_resubmit_entra"] is True
    assert len(fake_graph.calls) == 1

    # Duplicate invitation POST for same pending email/hospital is rejected (409)
    dup_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Blocked Admin",
            "email": "oid-unblocked-001@mediconnect.local",
        },
    )
    assert dup_resp.status_code == 409
    assert len(fake_graph.calls) == 1

    # Without resetting the local circuit breaker, resend is blocked (0 extra Graph calls)
    blocked_resubmit = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert blocked_resubmit.status_code == 502
    assert blocked_resubmit.json()["error"] == "tenant_invitations_blocked"
    assert len(fake_graph.calls) == 1

    # 2. SuperAdmin resets local circuit breaker after restriction is lifted, then retry succeeds
    reset_resp = client.post(
        "/api/v1/platform/invitations/circuit-breaker/reset",
        headers=sa_headers,
    )
    assert reset_resp.status_code == 200
    assert reset_resp.json()["state"] == "CLOSED"

    fake_graph.oid_by_email["oid-unblocked-001@mediconnect.local"] = "oid-unblocked-001"
    resubmit_resp = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert resubmit_resp.status_code == 200
    resubmit_body = resubmit_resp.json()
    assert resubmit_body["invitation_status"] == "PendingInvitation"
    assert resubmit_body["email_delivery_status"] == "invitation_created"
    assert resubmit_body["membership"]["redemption_status"] == "Pending"
    assert resubmit_body["membership"]["is_active"] is False
    assert len(fake_graph.calls) == 2

    # Immediate repeat resend is blocked by cooldown (no duplicate Graph call)
    cooldown_resp = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert cooldown_resp.status_code in (400, 422)
    assert len(fake_graph.calls) == 2

    # 3. Activate the unblocked HospitalAdmin via MFA redemption, then test staff invite
    accept_resp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-unblocked-001:mfa"},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["invitation_status"] == "Accepted"

    ha_headers = {
        "Authorization": "Bearer dev:hospitaladmin:oid-unblocked-001:mfa",
        "X-Hospital-ID": "1",
    }
    fake_graph.next_result = GraphInvitationResult(
        outcome="invitation_created",
        http_status=201,
        graph_invitation_id="graph-staff-inv-1",
        invited_user_oid="oid-staff-001",
        invite_redeem_url="https://login.microsoftonline.com/redeem?id=staff1",
        graph_status="PendingAcceptance",
        graph_request_id="req-staff-1",
        graph_correlation_id="corr-staff-1",
        delivery_mode="graph_b2b_invitation",
        email_delivery_status="graph_native",
    )
    staff_inv = client.post(
        "/api/v1/hospital/staff/invitations",
        headers=ha_headers,
        json={
            "full_name": "Dr Staff Audit",
            "email": "dr.staff.audit@hospital.org",
            "role_name": "Doctor",
        },
    )
    assert staff_inv.status_code == 201
    staff_m_id = staff_inv.json()["member"]["membership_id"]
    with session_factory() as db:
        row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == staff_m_id
            )
        ).scalar_one()
        assert row.graph_request_id == "req-staff-1"
        assert row.graph_correlation_id == "corr-staff-1"
        assert row.invite_redeem_url_protected is not None
        assert "redeem?id=staff1" not in row.invite_redeem_url_protected

    staff_cooldown = client.post(
        f"/api/v1/hospital/staff/{staff_m_id}/resend-invitation",
        headers=ha_headers,
    )
    assert staff_cooldown.status_code in (400, 422)
    assert len(fake_graph.calls) == 3


def test_multi_worker_db_backed_invitation_concurrency_and_lease_recovery(
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate two independent Uvicorn workers sharing a DB with in-process locks bypassed."""
    import threading
    from contextlib import nullcontext
    from pathlib import Path

    from sqlalchemy import create_engine, func, text

    from app.core.exceptions import ConflictError
    from app.modules.hospital import invitation_selector
    from app.modules.hospital.context import HospitalContext
    from app.modules.hospital.operations_schemas import HospitalStaffInviteRequest
    from app.modules.hospital.operations_service import HospitalOperationsService
    from app.modules.identity.schemas import AuthenticatedPrincipal
    from app.modules.platform import service as platform_service_mod
    from app.modules.platform.schemas import PlatformHospitalAdminInviteRequest
    from app.modules.platform.service import PlatformRepository, PlatformService
    from app.shared.constants.statuses import AccountStatus, IdentityProvider

    db_file = Path(tmp_path) / "shared_workers.db"
    db_url = f"sqlite:///{db_file}"
    # Two independent SQLAlchemy engines/pools to simulate separate worker processes
    engine_w1 = create_engine(
        db_url, connect_args={"check_same_thread": False, "timeout": 30}, future=True
    )
    engine_w2 = create_engine(
        db_url, connect_args={"check_same_thread": False, "timeout": 30}, future=True
    )

    with engine_w1.begin() as conn:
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
                AssignedAt TEXT NOT NULL DEFAULT (datetime('now')),
                IsActive INTEGER NOT NULL DEFAULT 1,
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
            CREATE TABLE AuditEvent (
                AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
                ActorUserID INTEGER NULL,
                EventType TEXT NOT NULL,
                EntityName TEXT NOT NULL,
                EntityID TEXT NULL,
                EventSummary TEXT NOT NULL,
                CorrelationID TEXT NULL,
                OccurredAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NULL
            )
            """,
        ):
            conn.execute(text(ddl))

        conn.execute(
            text(
                "INSERT INTO Role (RoleID, RoleName) VALUES "
                "(1, 'SuperAdmin'), (2, 'HospitalAdmin'), (3, 'Doctor')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO Hospital (HospitalID, HospitalCode, HospitalName, RegistrationNumber) "
                "VALUES (1, 'MC_ALPHA', 'Alpha Medical', 'REG-ALPHA-1')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, ExternalSubjectID, IdentityProvider, Email, DisplayName, AccountStatus) "
                "VALUES (1, 'sup-001', 'EntraID', 'super@mediconnect.local', 'Super Admin', "
                "'Active')"
            )
        )

    # Bypass all in-process locks so ONLY DB-backed atomic reservation protects workers
    monkeypatch.setattr(platform_service_mod, "_get_invite_email_lock", lambda _e: nullcontext())
    monkeypatch.setattr(
        platform_service_mod, "acquire_invitation_resend_slot", lambda _m: nullcontext()
    )
    from app.modules.hospital import operations_service as ops_service_mod

    monkeypatch.setattr(ops_service_mod, "_get_staff_invite_email_lock", lambda _e: nullcontext())
    monkeypatch.setattr(
        ops_service_mod, "acquire_invitation_resend_slot", lambda _m: nullcontext()
    )

    sa_principal = AuthenticatedPrincipal(
        user_id=1,
        subject_id="sup-001",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset({RoleName.SUPER_ADMIN.value}),
        account_status=AccountStatus.ACTIVE.value,
        email="super@mediconnect.local",
        display_name="Super Admin",
        mfa_verified=True,
    )
    ha_context = HospitalContext(
        hospital_id=1,
        hospital_code="MC_ALPHA",
        user_id=1,
        effective_role=RoleName.HOSPITAL_ADMIN,
        hospital_name="Alpha Medical",
    )

    # 1. Two independent workers race on initial invite_hospital_admin for a brand-new email
    class _SlowGraphProvider(EntraB2BInvitationProvider):
        def __init__(self) -> None:
            self.calls: list[GraphInvitationRequest] = []
            self.lock = threading.Lock()
            self.entered = threading.Event()
            self.release = threading.Event()
            self.hold_first = False

        def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
            with self.lock:
                self.calls.append(request)
                idx = len(self.calls)
            if self.hold_first and idx == 1:
                self.entered.set()
                self.release.wait(timeout=5)
            return GraphInvitationResult(
                outcome="invitation_created",
                http_status=201,
                graph_invitation_id=f"graph-mw-{idx}",
                invited_user_oid=f"oid-mw-{idx}",
                invite_redeem_url="https://login.microsoftonline.com/redeem?id=mw",
                graph_status="PendingAcceptance",
                delivery_mode="graph_b2b_invitation",
                email_delivery_status="graph_native",
            )

    shared_graph = _SlowGraphProvider()
    barrier_1 = threading.Barrier(2)
    results_1: list[str] = []

    def _run_admin_invite(eng: Any) -> None:
        with Session(eng, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=shared_graph)
            barrier_1.wait(timeout=5)
            try:
                svc.invite_hospital_admin(
                    sa_principal,
                    PlatformHospitalAdminInviteRequest(
                        hospital_id=1,
                        full_name="Concurrent Admin",
                        email="concurrent.admin@hospital.org",
                    ),
                    correlation_id="corr-mw-1",
                )
                results_1.append("ok")
            except ConflictError:
                results_1.append("conflict")

    t1 = threading.Thread(target=_run_admin_invite, args=(engine_w1,))
    t2 = threading.Thread(target=_run_admin_invite, args=(engine_w2,))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert sorted(results_1) == ["conflict", "ok"]
    assert len(shared_graph.calls) == 1

    with Session(engine_w1, future=True) as s:
        user_cnt = s.execute(
            select(func.count(UserAccount.user_id)).where(
                UserAccount.email == "concurrent.admin@hospital.org"
            )
        ).scalar_one()
        assert user_cnt == 1
        m_id = s.execute(
            select(HospitalMembership.membership_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .where(UserAccount.email == "concurrent.admin@hospital.org")
        ).scalar_one()

    # 2. Two independent workers race on initial invite_staff for a brand-new email
    shared_graph_staff = _SlowGraphProvider()
    barrier_2 = threading.Barrier(2)
    results_2: list[str] = []

    def _run_staff_invite(eng: Any) -> None:
        with Session(eng, future=True) as s:
            svc = HospitalOperationsService(s, invitation_provider=shared_graph_staff)
            barrier_2.wait(timeout=5)
            try:
                svc.invite_staff(
                    ha_context,
                    HospitalStaffInviteRequest(
                        full_name="Concurrent Doctor",
                        email="concurrent.doctor@hospital.org",
                        role_name="Doctor",
                    ),
                    correlation_id="corr-mw-staff",
                )
                results_2.append("ok")
            except ConflictError:
                results_2.append("conflict")

    t3 = threading.Thread(target=_run_staff_invite, args=(engine_w1,))
    t4 = threading.Thread(target=_run_staff_invite, args=(engine_w2,))
    t3.start()
    t4.start()
    t3.join(timeout=10)
    t4.join(timeout=10)
    assert sorted(results_2) == ["conflict", "ok"]
    assert len(shared_graph_staff.calls) == 1

    # 3. Two independent workers race on resend_hospital_admin_invitation while W1 is in-flight
    with Session(engine_w1, future=True) as s:
        inv_row = s.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
        inv_row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        s.commit()

    resend_graph = _SlowGraphProvider()
    resend_graph.hold_first = True
    results_3: list[str] = []

    def _run_resend_w1() -> None:
        with Session(engine_w1, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=resend_graph)
            svc.resend_hospital_admin_invitation(sa_principal, m_id, "corr-resend-w1")
            results_3.append("w1_ok")

    def _run_resend_w2() -> None:
        assert resend_graph.entered.wait(timeout=5)
        with Session(engine_w2, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=resend_graph)
            try:
                svc.resend_hospital_admin_invitation(sa_principal, m_id, "corr-resend-w2")
                results_3.append("w2_ok")
            except ConflictError:
                results_3.append("w2_conflict")
            finally:
                resend_graph.release.set()

    tw1 = threading.Thread(target=_run_resend_w1)
    tw2 = threading.Thread(target=_run_resend_w2)
    tw1.start()
    tw2.start()
    tw1.join(timeout=10)
    tw2.join(timeout=10)
    assert sorted(results_3) == ["w1_ok", "w2_conflict"]
    assert len(resend_graph.calls) == 1

    # 4. Reservation expiry / crash recovery: stale DB lease is reclaimed, fresh lease is rejected
    with Session(engine_w1, future=True) as s:
        inv_row = s.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
        inv_row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        inv_row.delivery_detail = invitation_selector.make_dispatch_lock_detail("crashed-worker")
        inv_row.updated_at = datetime.now(UTC) - timedelta(seconds=10)
        s.commit()

    with Session(engine_w2, future=True) as s:
        svc = PlatformService(PlatformRepository(s), invitation_provider=resend_graph)
        with pytest.raises(ConflictError):
            svc.resend_hospital_admin_invitation(sa_principal, m_id, "corr-fresh-lease")

    with Session(engine_w1, future=True) as s:
        inv_row = s.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == m_id
            )
        ).scalar_one()
        inv_row.updated_at = datetime.now(UTC) - timedelta(
            seconds=invitation_selector.DISPATCH_LEASE_TTL_SECONDS + 30
        )
        s.commit()

    with Session(engine_w2, future=True) as s:
        svc = PlatformService(PlatformRepository(s), invitation_provider=resend_graph)
        reclaimed = svc.resend_hospital_admin_invitation(sa_principal, m_id, "corr-expired-lease")
        assert reclaimed.email_delivery_status == "invitation_created"
        assert len(resend_graph.calls) == 2

    engine_w1.dispose()
    engine_w2.dispose()


def test_cross_workflow_identity_and_membership_concurrency(
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify global identity lock + membership uniqueness across concurrent workflows."""
    import threading
    from contextlib import nullcontext
    from pathlib import Path

    from sqlalchemy import create_engine, func, text

    from app.core.exceptions import ConflictError
    from app.modules.hospital import operations_service as ops_service_mod
    from app.modules.hospital.context import HospitalContext
    from app.modules.hospital.operations_schemas import (
        HospitalDoctorCreateRequest,
        HospitalStaffInviteRequest,
    )
    from app.modules.hospital.operations_service import HospitalOperationsService
    from app.modules.identity.schemas import AuthenticatedPrincipal
    from app.modules.platform import service as platform_service_mod
    from app.modules.platform.schemas import PlatformHospitalAdminInviteRequest
    from app.modules.platform.service import PlatformRepository, PlatformService
    from app.shared.constants.statuses import AccountStatus, IdentityProvider

    db_file = Path(tmp_path) / "cross_workflow_workers.db"
    db_url = f"sqlite:///{db_file}"
    engine_w1 = create_engine(
        db_url, connect_args={"check_same_thread": False, "timeout": 30}, future=True
    )
    engine_w2 = create_engine(
        db_url, connect_args={"check_same_thread": False, "timeout": 30}, future=True
    )

    with engine_w1.begin() as conn:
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
                AssignedAt TEXT NOT NULL DEFAULT (datetime('now')),
                IsActive INTEGER NOT NULL DEFAULT 1,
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
            CREATE TABLE Doctor (
                DoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL UNIQUE,
                FirstName TEXT NOT NULL,
                LastName TEXT NOT NULL,
                ProfessionalRegistrationNo TEXT NOT NULL UNIQUE,
                ProfileSummary TEXT NULL,
                IsOnlineEnabled INTEGER NOT NULL DEFAULT 1,
                DoctorStatus TEXT NOT NULL DEFAULT 'Active',
                ActivatedAt TEXT NULL,
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE HospitalDoctor (
                HospitalDoctorID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                DoctorStatus TEXT NOT NULL DEFAULT 'Active',
                IsOnlineEnabled INTEGER NOT NULL DEFAULT 1,
                JoinedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (HospitalID, DoctorID)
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
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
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
            CREATE TABLE DoctorWorkingHour (
                WorkingHourID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1
            )
            """,
            """
            CREATE TABLE AppointmentSlot (
                SlotID INTEGER PRIMARY KEY AUTOINCREMENT,
                StartAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE Appointment (
                AppointmentID INTEGER PRIMARY KEY AUTOINCREMENT,
                HospitalID INTEGER NOT NULL,
                DoctorID INTEGER NOT NULL,
                SlotID INTEGER NOT NULL DEFAULT 1,
                AppointmentStatus TEXT NOT NULL DEFAULT 'Scheduled'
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
            CREATE TABLE AuditEvent (
                AuditEventID INTEGER PRIMARY KEY AUTOINCREMENT,
                ActorUserID INTEGER NULL,
                EventType TEXT NOT NULL,
                EntityName TEXT NOT NULL,
                EntityID TEXT NULL,
                EventSummary TEXT NOT NULL,
                CorrelationID TEXT NULL,
                OccurredAt TEXT NOT NULL DEFAULT (datetime('now')),
                HospitalID INTEGER NULL
            )
            """,
        ):
            conn.execute(text(ddl))

        conn.execute(
            text(
                "INSERT INTO Role (RoleID, RoleName) VALUES "
                "(1, 'SuperAdmin'), (2, 'HospitalAdmin'), (3, 'Doctor')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO Hospital (HospitalID, HospitalCode, HospitalName, RegistrationNumber) "
                "VALUES "
                "(1, 'MC_ALPHA', 'Alpha Medical', 'REG-ALPHA-1'), "
                "(2, 'MC_BETA', 'Beta Medical', 'REG-BETA-2')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO UserAccount "
                "(UserID, ExternalSubjectID, IdentityProvider, Email, DisplayName, AccountStatus) "
                "VALUES "
                "(1, 'sup-001', 'EntraID', 'super@mediconnect.local', 'Super Admin', 'Active'), "
                "(2, 'oid-linked-multi-1', 'EntraID', 'linked.admin@hospital.org', "
                "'Linked Admin', 'Active')"
            )
        )

    monkeypatch.setattr(platform_service_mod, "_get_invite_email_lock", lambda _e: nullcontext())
    monkeypatch.setattr(
        platform_service_mod, "acquire_invitation_resend_slot", lambda _m: nullcontext()
    )
    monkeypatch.setattr(ops_service_mod, "_get_staff_invite_email_lock", lambda _e: nullcontext())
    monkeypatch.setattr(
        ops_service_mod, "acquire_invitation_resend_slot", lambda _m: nullcontext()
    )

    sa_principal = AuthenticatedPrincipal(
        user_id=1,
        subject_id="sup-001",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset({RoleName.SUPER_ADMIN.value}),
        account_status=AccountStatus.ACTIVE.value,
        email="super@mediconnect.local",
        display_name="Super Admin",
        mfa_verified=True,
    )
    ha_ctx_1 = HospitalContext(
        hospital_id=1,
        hospital_code="MC_ALPHA",
        user_id=1,
        effective_role=RoleName.HOSPITAL_ADMIN,
        hospital_name="Alpha Medical",
    )

    class _CountingGraph(EntraB2BInvitationProvider):
        def __init__(self) -> None:
            self.calls: list[GraphInvitationRequest] = []
            self.lock = threading.Lock()

        def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
            with self.lock:
                self.calls.append(request)
                idx = len(self.calls)
            return GraphInvitationResult(
                outcome="invitation_created",
                http_status=201,
                graph_invitation_id=f"graph-cw-{idx}",
                invited_user_oid=f"oid-cw-{idx}",
                invite_redeem_url="https://login.microsoftonline.com/redeem?id=cw",
                graph_status="PendingAcceptance",
                delivery_mode="graph_b2b_invitation",
                email_delivery_status="graph_native",
            )

    graph = _CountingGraph()

    # 1. Doctor (send_invitation=True) and HospitalAdmin concurrently using the same email
    b1 = threading.Barrier(2)
    r1: list[str] = []

    def _cw_doctor() -> None:
        with Session(engine_w1, future=True) as s:
            svc = HospitalOperationsService(s, invitation_provider=graph)
            b1.wait(timeout=5)
            svc.create_doctor(
                ha_ctx_1,
                HospitalDoctorCreateRequest(
                    first_name="Maya",
                    last_name="Rao",
                    email="maya.rao@hospital.org",
                    professional_registration_no="REG-CW-101",
                    send_invitation=True,
                ),
                correlation_id="cw-doc-1",
            )
            r1.append("doctor_ok")

    def _cw_admin() -> None:
        with Session(engine_w2, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=graph)
            b1.wait(timeout=5)
            svc.invite_hospital_admin(
                sa_principal,
                PlatformHospitalAdminInviteRequest(
                    hospital_id=1,
                    full_name="Maya Rao",
                    email="maya.rao@hospital.org",
                ),
                correlation_id="cw-adm-1",
            )
            r1.append("admin_ok")

    t1 = threading.Thread(target=_cw_doctor)
    t2 = threading.Thread(target=_cw_admin)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert sorted(r1) == ["admin_ok", "doctor_ok"]
    with Session(engine_w1, future=True) as s:
        assert (
            s.execute(
                select(func.count(UserAccount.user_id)).where(
                    UserAccount.email == "maya.rao@hospital.org"
                )
            ).scalar_one()
            == 1
        )
        assert (
            s.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .where(UserAccount.email == "maya.rao@hospital.org")
            ).scalar_one()
            == 2
        )

    # 2. Doctor (send_invitation=False) and Hospital Staff concurrently using the same email
    b2 = threading.Barrier(2)
    r2: list[str] = []

    def _cw_doc_no_inv() -> None:
        with Session(engine_w1, future=True) as s:
            svc = HospitalOperationsService(s, invitation_provider=graph)
            b2.wait(timeout=5)
            try:
                svc.create_doctor(
                    ha_ctx_1,
                    HospitalDoctorCreateRequest(
                        first_name="Arun",
                        last_name="Nair",
                        email="arun.nair@hospital.org",
                        professional_registration_no="REG-CW-102",
                        send_invitation=False,
                    ),
                    correlation_id="cw-doc-2",
                )
                r2.append("doc_ok")
            except ConflictError:
                r2.append("doc_conflict")

    def _cw_staff() -> None:
        with Session(engine_w2, future=True) as s:
            svc = HospitalOperationsService(s, invitation_provider=graph)
            b2.wait(timeout=5)
            try:
                svc.invite_staff(
                    ha_ctx_1,
                    HospitalStaffInviteRequest(
                        full_name="Arun Nair",
                        email="arun.nair@hospital.org",
                        role_name="Doctor",
                    ),
                    correlation_id="cw-staff-2",
                )
                r2.append("staff_ok")
            except ConflictError:
                r2.append("staff_conflict")

    t3 = threading.Thread(target=_cw_doc_no_inv)
    t4 = threading.Thread(target=_cw_staff)
    t3.start()
    t4.start()
    t3.join(timeout=10)
    t4.join(timeout=10)
    # Either invite_staff runs first (create_doctor attaches Doctor profile) or create_doctor
    # runs first (invite_staff raises ConflictError); in all cases: 1 UserAccount, 1 membership.
    assert sorted(r2) in (
        ["doc_ok", "staff_conflict"],
        ["doc_ok", "staff_ok"],
    )
    with Session(engine_w1, future=True) as s:
        assert (
            s.execute(
                select(func.count(UserAccount.user_id)).where(
                    UserAccount.email == "arun.nair@hospital.org"
                )
            ).scalar_one()
            == 1
        )
        assert (
            s.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .where(UserAccount.email == "arun.nair@hospital.org")
            ).scalar_one()
            == 1
        )

    # 3. Same email invited to two different hospitals concurrently -> 1 UserAccount, 2 memberships
    b3 = threading.Barrier(2)
    r3: list[str] = []

    def _cw_diff_hosp(hid: int) -> None:
        with Session(engine_w1 if hid == 1 else engine_w2, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=graph)
            b3.wait(timeout=5)
            svc.invite_hospital_admin(
                sa_principal,
                PlatformHospitalAdminInviteRequest(
                    hospital_id=hid,
                    full_name="Multi Hosp Admin",
                    email="multi.hosp@hospital.org",
                ),
                correlation_id=f"cw-mh-{hid}",
            )
            r3.append(f"h{hid}_ok")

    t5 = threading.Thread(target=_cw_diff_hosp, args=(1,))
    t6 = threading.Thread(target=_cw_diff_hosp, args=(2,))
    t5.start()
    t6.start()
    t5.join(timeout=10)
    t6.join(timeout=10)
    assert sorted(r3) == ["h1_ok", "h2_ok"]
    with Session(engine_w1, future=True) as s:
        assert (
            s.execute(
                select(func.count(UserAccount.user_id)).where(
                    UserAccount.email == "multi.hosp@hospital.org"
                )
            ).scalar_one()
            == 1
        )
        assert (
            s.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .where(UserAccount.email == "multi.hosp@hospital.org")
            ).scalar_one()
            == 2
        )

    # 4. Existing verified identity linked to Hospital 1 & Hospital 2 concurrently (no Graph calls)
    b4 = threading.Barrier(2)
    r4: list[str] = []
    calls_before_linked = len(graph.calls)

    def _cw_linked(hid: int) -> None:
        with Session(engine_w1 if hid == 1 else engine_w2, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=graph)
            b4.wait(timeout=5)
            svc.invite_hospital_admin(
                sa_principal,
                PlatformHospitalAdminInviteRequest(
                    hospital_id=hid,
                    full_name="Linked Admin",
                    email="linked.admin@hospital.org",
                ),
                correlation_id=f"cw-linked-{hid}",
            )
            r4.append(f"linked_h{hid}_ok")

    t7 = threading.Thread(target=_cw_linked, args=(1,))
    t8 = threading.Thread(target=_cw_linked, args=(2,))
    t7.start()
    t8.start()
    t7.join(timeout=10)
    t8.join(timeout=10)
    assert sorted(r4) == ["linked_h1_ok", "linked_h2_ok"]
    assert len(graph.calls) == calls_before_linked

    engine_w1.dispose()
    engine_w2.dispose()






