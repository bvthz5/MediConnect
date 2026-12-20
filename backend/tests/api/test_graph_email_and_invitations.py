"""Tests for Microsoft Graph B2B HospitalAdmin invitations, email config, and verification."""

from __future__ import annotations

import json
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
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
    TransactionalEmailMessage,
)
from app.main import create_app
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
            graph_invitation_id=f"graph-inv-{len(self.calls)}",
            invited_user_oid=oid,
            invite_redeem_url="https://login.microsoftonline.com/redeem?id=123",
            graph_status="PendingAcceptance",
        )


@pytest.fixture()
def graph_world(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],  # noqa: F811
) -> Generator[
    tuple[TestClient, sessionmaker[Session], FakeGraphProvider], None, None
]:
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
        mediconnect_invitation_redirect_url="http://localhost:5175/onboarding/invitation",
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


def test_graph_provider_http_behaviors_and_secret_safety() -> None:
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

    # 2. Graph 201 Created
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
        token_provider=lambda: "mock-graph-token",
    )
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="personal.admin@gmail.com",
            display_name="Personal Admin",
            hospital_name="Alpha Medical",
            hospital_code="MC_ALPHA",
            redirect_url="http://localhost:5175/onboarding/invitation",
        )
    )
    assert res.outcome == "invitation_created"
    assert res.graph_invitation_id == "graph-inv-abc"
    assert res.invited_user_oid == "entra-guest-oid-999"
    assert captured_payloads[0]["sendInvitationMessage"] is True
    msg_body = captured_payloads[0]["invitedUserMessageInfo"]["customizedMessageBody"].lower()
    assert "password" in msg_body

    # 3. Missing Graph permissions (403)
    p_403 = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    403, json={"error": {"code": "Authorization_RequestDenied"}}
                )
            )
        ),
        token_provider=lambda: "mock-graph-token",
    )
    res_403 = p_403.send_invitation(
        GraphInvitationRequest(
            invited_email="x@hospital.org",
            display_name="X",
            hospital_name="Alpha",
            hospital_code="MC_ALPHA",
            redirect_url="http://localhost:5175/onboarding/invitation",
        )
    )
    assert res_403.outcome == "permission_denied"
    assert res_403.error_code == "Authorization_RequestDenied"

    # 4. Graph throttling (429 with Retry-After -> retries and succeeds or returns throttled)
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
        token_provider=lambda: "mock-graph-token",
    )
    res_429 = p_429.send_invitation(
        GraphInvitationRequest(
            invited_email="retry@hospital.org",
            display_name="Retry Admin",
            hospital_name="Alpha",
            hospital_code="MC_ALPHA",
            redirect_url="http://localhost:5175/onboarding/invitation",
        )
    )
    assert attempts["count"] == 2
    assert res_429.outcome == "invitation_created"

    # 5. ACS Transactional Email Provider (not configured safely returns not_configured)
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


def test_personal_official_duplicate_invalid_and_existing_guest_invitations(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],
) -> None:
    client, _sf, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # Personal email invitation
    fake_graph.oid_by_email["dr.personal@gmail.com"] = "oid-personal-001"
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
    assert b1["email_delivery_status"] == "invitation_created"
    assert b1["membership"]["graph_invitation_id"] == "graph-inv-1"

    # Official email invitation + existing Entra guest already redeemed
    fake_graph.next_result = GraphInvitationResult(
        outcome="already_redeemed",
        graph_invitation_id="graph-inv-existing",
        invited_user_oid="oid-official-existing",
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
    assert r2.json()["email_delivery_status"] == "invitation_created"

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

    # Resend increments send_count and preserves idempotency
    m1_id = b1["membership"]["membership_id"]
    resend = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m1_id}/resend-invitation",
        headers=sa_headers,
    )
    assert resend.status_code == 200
    assert resend.json()["membership"]["send_count"] == 2


def test_identity_verification_redemption_security_guards_and_audit(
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

    # 1. Patient / ExternalID provider rejected (403)
    ext_resp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:patient:oid-verified-invitee-111"},
    )
    assert ext_resp.status_code == 403

    # 2. Wrong Entra OID attempting redemption (403 / 404)
    wrong_oid = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer dev:hospitaladmin:oid-attacker-999:mfa"},
    )
    assert wrong_oid.status_code in (403, 404)

    # 3. Wrong OID with explicit invitation_id -> 403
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

    # 4. Correct verified Entra OID redeems and activates ONLY HospitalAdmin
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

    # Invitee can now access Hospital 1, and ONLY HospitalAdmin role exists (never SuperAdmin)
    assert (
        client.get(
            "/api/v1/hospital/departments",
            headers={
                "Authorization": "Bearer dev:hospitaladmin:oid-verified-invitee-111:mfa",
                "X-Hospital-ID": "1",
            },
        ).status_code
        == 200
    )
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

    # 5. Revoked invitation cannot be redeemed or resent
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

    # 6. Expired invitation cannot be redeemed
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
