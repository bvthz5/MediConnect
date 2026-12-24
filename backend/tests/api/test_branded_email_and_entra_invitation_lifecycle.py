"""Tests for Entra B2B 403 diagnostics, branded email providers, templates, and retries."""

from __future__ import annotations

import json
import smtplib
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
    DisabledEntraDirectoryProvider,
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
    MicrosoftGraphInvitationProvider,
)
from app.integrations.email.microsoft_graph import TENANT_INVITATIONS_BLOCKED_MESSAGE
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import HospitalAdminInvitation
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.notifications import (
    BrevoEmailProvider,
    EmailDeliveryStatusResult,
    EmailPayload,
    EmailProviderVerification,
    EmailSendResult,
    MediConnectEmailService,
    NullEmailProvider,
    ResendEmailProvider,
    SendGridEmailProvider,
    SmtpEmailProvider,
    render_email_template,
)
from app.modules.platform.router import (
    get_directory_provider,
    get_email_service,
    get_invitation_provider,
)
from tests.api.test_platform_admin import platform_world  # noqa: F401
from tests.tenant_support import TwoHospitalWorld


class RecordingEmailProvider:
    """In-memory email provider mock for deterministic API lifecycle testing."""

    provider_name = "resend"

    def __init__(
        self,
        *,
        configured: bool = True,
        sender_address: str = "noreply@mediconnect.health",
    ) -> None:
        self.configured = configured
        self.sender_address = sender_address
        self.sent_messages: list[EmailPayload] = []
        self.next_result: EmailSendResult | None = None

    def verify_provider(self) -> EmailProviderVerification:
        return EmailProviderVerification(
            provider=self.provider_name if self.configured else "none",
            configured=self.configured,
            sender_name="MediConnect",
            sender_address=self.sender_address if self.configured else None,
            connection_status="configured" if self.configured else "not_configured",
            detail=(
                "Mock transactional provider configured."
                if self.configured
                else "No branded email provider configured."
            ),
        )

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        self.sent_messages.append(payload)
        if self.next_result is not None:
            res = self.next_result
            self.next_result = None
            return res
        if not self.configured:
            return EmailSendResult(
                accepted=False,
                status="not_configured",
                provider="none",
                error_code="email_provider_not_configured",
                error_detail="Branded email provider is not configured.",
            )
        return EmailSendResult(
            accepted=True,
            status="sent",
            provider=self.provider_name,
            message_id=f"msg-{len(self.sent_messages)}",
            http_status=200,
        )

    def send_html_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        html_body: str,
        plain_body: str,
        recipient_name: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailSendResult:
        return self.send_email(
            EmailPayload(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                html_body=html_body,
                plain_body=plain_body,
                idempotency_key=idempotency_key,
            )
        )

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult:
        return EmailDeliveryStatusResult(
            provider=self.provider_name,
            message_id=message_id,
            supported=False,
            status="submitted",
        )


class ScriptedGraphProvider(EntraB2BInvitationProvider):
    """Scripted Graph B2B provider simulating 403, 201, and email delivery failures."""

    def __init__(self) -> None:
        self.calls: list[GraphInvitationRequest] = []
        self.next_result: GraphInvitationResult | None = None

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        self.calls.append(request)
        if self.next_result is not None:
            res = self.next_result
            self.next_result = None
            return res
        return GraphInvitationResult(
            outcome="invitation_created",
            http_status=201,
            graph_invitation_id=f"graph-inv-{len(self.calls)}",
            invited_user_oid="11112222-3333-4444-5555-666677778888",
            invite_redeem_url="https://login.microsoftonline.com/redeem?code=REAL_GRAPH_LINK",
            graph_status="PendingAcceptance",
            graph_request_id="req-graph-201",
            graph_correlation_id="corr-graph-201",
            email_delivery_status="sent",
            email_provider="resend",
            email_provider_message_id="msg-graph-1",
            email_delivery_detail="Branded HTML invitation email submitted via resend.",
        )


@pytest.fixture()
def lifecycle_world(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],  # noqa: F811
) -> Generator[
    tuple[
        TestClient,
        sessionmaker[Session],
        ScriptedGraphProvider,
        RecordingEmailProvider,
        TwoHospitalWorld,
    ],
    None,
    None,
]:
    world, session_factory = platform_world
    fake_graph = ScriptedGraphProvider()
    fake_email_provider = RecordingEmailProvider(configured=True)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        db_auto_create=False,
        db_auto_migrate=False,
        db_auto_seed=False,
        email_provider="microsoft_graph",
        email_branded_provider="resend",
        email_api_key="re_test_secret_key_never_logged",
        email_from_address="noreply@mediconnect.health",
        email_from_name="MediConnect",
        email_branded_html_invitations=True,
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        invitation_resend_cooldown_seconds=0,
    )
    email_svc = MediConnectEmailService(settings=settings, provider=fake_email_provider)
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
    app.dependency_overrides[get_email_service] = lambda: email_svc

    with TestClient(app) as client:
        yield client, session_factory, fake_graph, fake_email_provider, world

    app.dependency_overrides.clear()


def _superadmin_headers() -> dict[str, str]:
    return {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}


def _hospital_admin_headers(hospital_id: int) -> dict[str, str]:
    return {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": str(hospital_id),
    }


def test_graph_403_suspicious_activity_no_retry_and_exact_tenant_block_state() -> None:
    """Graph 403 tenant block must not retry, capture IDs, and never send email."""
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        email_branded_provider="resend",
        email_api_key="re_secret_123",
        email_from_address="noreply@mediconnect.health",
        email_branded_html_invitations=True,
        graph_tenant_id="0fce2308-ea37-48d6-9489-e2f6db9686ca",
        graph_client_id="d567ba58-9dfa-472c-87da-00e47199fb4b",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )
    attempts = 0
    fake_email = RecordingEmailProvider(configured=True)
    email_svc = MediConnectEmailService(settings=cfg, provider=fake_email)

    def _handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(
            403,
            headers={
                "request-id": "req-403-abc",
                "client-request-id": "corr-403-xyz",
            },
            json={
                "error": {
                    "code": "Forbidden",
                    "message": (
                        "Invitations are blocked for this directory due to suspicious activity. "
                        "Please contact Microsoft support for help."
                    ),
                    "innerError": {
                        "request-id": "req-403-abc",
                        "client-request-id": "corr-403-xyz",
                    },
                }
            },
        )

    provider = MicrosoftGraphInvitationProvider(
        cfg,
        token_provider=lambda: "mock-graph-token",
        http_client=httpx.Client(transport=httpx.MockTransport(_handler)),
        email_service=email_svc,
    )
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="trexdinotube@gmail.com",
            display_name="Tiss",
            hospital_name="Mercy Medical Center",
            hospital_code="MC_MERCY",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
    )
    assert attempts == 1  # NEVER retry HTTP 403!
    assert res.outcome == "permission_denied"
    assert res.http_status == 403
    assert res.graph_invitation_id is None
    assert res.tenant_invitations_blocked is True
    assert res.graph_request_id == "req-403-abc"
    assert res.graph_correlation_id == "corr-403-xyz"
    assert res.email_delivery_status == "not_sent"
    assert len(fake_email.sent_messages) == 0


def test_graph_201_sends_branded_html_with_graph_message_disabled() -> None:
    """Graph 201 with branded HTML uses sendInvitationMessage=false and emails real redeem URL."""
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        email_branded_provider="resend",
        email_api_key="re_secret_123",
        email_from_address="noreply@mediconnect.health",
        email_branded_html_invitations=True,
        graph_tenant_id="0fce2308-ea37-48d6-9489-e2f6db9686ca",
        graph_client_id="d567ba58-9dfa-472c-87da-00e47199fb4b",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
    )
    captured_payload: dict[str, Any] = {}
    fake_email = RecordingEmailProvider(configured=True)
    email_svc = MediConnectEmailService(settings=cfg, provider=fake_email)

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.content:
            captured_payload.update(json.loads(request.content))
        return httpx.Response(
            201,
            headers={"request-id": "req-201-ok", "client-request-id": "corr-201-ok"},
            json={
                "id": "graph-inv-real-999",
                "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?code=REAL_TOKEN_ABC",
                "status": "PendingAcceptance",
                "invitedUser": {"id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
            },
        )

    provider = MicrosoftGraphInvitationProvider(
        cfg,
        token_provider=lambda: "mock-graph-token",
        http_client=httpx.Client(transport=httpx.MockTransport(_handler)),
        email_service=email_svc,
    )
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="new.admin@hospital.org",
            display_name="Dr. Priya Menon",
            hospital_name="Apollo Medical Centre",
            hospital_code="MC_APOLLO",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
    )
    assert captured_payload["sendInvitationMessage"] is False
    assert res.outcome == "invitation_created"
    assert res.graph_invitation_id == "graph-inv-real-999"
    assert res.email_delivery_status == "sent"
    assert res.email_provider == "resend"
    assert res.email_provider_message_id == "msg-1"
    assert len(fake_email.sent_messages) == 1
    sent_html = fake_email.sent_messages[0].html_body or ""
    assert "https://login.microsoftonline.com/redeem?code=REAL_TOKEN_ABC" in sent_html
    assert "re_secret_123" not in sent_html


def test_graph_201_email_failure_and_retry_without_duplicate_graph_call(
    lifecycle_world: tuple[
        TestClient,
        sessionmaker[Session],
        ScriptedGraphProvider,
        RecordingEmailProvider,
        TwoHospitalWorld,
    ],
) -> None:
    """Graph 201 + email failure preserves Graph ID & sealed URL; resend-email skips Graph."""
    client, session_factory, fake_graph, fake_email, _world = lifecycle_world

    fake_graph.next_result = GraphInvitationResult(
        outcome="email_delivery_failed",
        http_status=201,
        graph_invitation_id="graph-inv-preserved-777",
        invited_user_oid="99998888-7777-6666-5555-444433332222",
        invite_redeem_url="https://login.microsoftonline.com/redeem?code=PRESERVED_LINK",
        graph_status="PendingAcceptance",
        graph_request_id="req-777",
        graph_correlation_id="corr-777",
        error_code="provider_timeout",
        error_detail="Invitation created - email delivery failed (provider timeout).",
        email_delivery_status="email_failed",
        email_provider="resend",
        email_delivery_detail="Email provider timed out while submitting message.",
    )
    resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=_superadmin_headers(),
        json={
            "hospital_id": 1,
            "full_name": "Kiran Nair",
            "email": "kiran.nair@hospital.org",
        },
    )
    assert resp.status_code == 201, resp.text
    m = resp.json()["membership"]
    membership_id = m["membership_id"]
    assert m["graph_invitation_id"] == "graph-inv-preserved-777"
    assert m["entra_invitation_status"] == "Submitted"
    assert m["email_delivery_state"] == "Failed"
    assert m["can_resend_branded_email"] is True
    assert m["is_active"] is False
    assert len(fake_graph.calls) == 1

    # Verify raw redeem URL is sealed (never plaintext) in DB
    with session_factory() as db:
        inv_row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.membership_id == membership_id
            )
        ).scalar_one()
        assert inv_row.invite_redeem_url_protected is not None
        assert "PRESERVED_LINK" not in inv_row.invite_redeem_url_protected
        assert inv_row.invite_redeem_url_protected.startswith("v1:")

    # Retry branded email ONLY - Graph must NOT be called again
    retry_resp = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{membership_id}/resend-email",
        headers=_superadmin_headers(),
    )
    assert retry_resp.status_code == 200, retry_resp.text
    retry_body = retry_resp.json()
    assert retry_body["email_sent"] is True
    assert retry_body["email_delivery_state"] == "Sent"
    assert retry_body["provider_message_id"] == "msg-1"
    assert retry_body["membership"]["graph_invitation_id"] == "graph-inv-preserved-777"
    assert retry_body["membership"]["is_active"] is False
    assert len(fake_graph.calls) == 1
    assert len(fake_email.sent_messages) == 1
    sent_html = fake_email.sent_messages[0].html_body or ""
    assert "https://login.microsoftonline.com/redeem?code=PRESERVED_LINK" in sent_html


def test_graph_403_api_lifecycle_blocks_email_resend_and_records_audit(
    lifecycle_world: tuple[
        TestClient,
        sessionmaker[Session],
        ScriptedGraphProvider,
        RecordingEmailProvider,
        TwoHospitalWorld,
    ],
) -> None:
    """Graph 403 keeps Graph ID None, rejects resend-email (422), and records audit."""
    client, session_factory, fake_graph, fake_email, _world = lifecycle_world
    fake_graph.next_result = GraphInvitationResult(
        outcome="delivery_failed",
        http_status=403,
        graph_invitation_id=None,
        error_code="Forbidden",
        error_detail=TENANT_INVITATIONS_BLOCKED_MESSAGE,
        graph_request_id="req-blocked-403",
        graph_correlation_id="corr-blocked-403",
        tenant_invitations_blocked=True,
        email_delivery_status="not_sent",
    )

    resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=_superadmin_headers(),
        json={
            "hospital_id": 1,
            "full_name": "Blocked Invitee",
            "email": "blocked.invitee@gmail.com",
        },
    )
    assert resp.status_code == 201, resp.text
    m = resp.json()["membership"]
    membership_id = m["membership_id"]
    assert m["graph_invitation_id"] is None
    assert m["entra_invitation_status"] == "SubmissionFailed"
    assert m["email_delivery_state"] == "NotSent"
    assert m["tenant_invitations_blocked"] is True
    assert m["can_resubmit_entra"] is True
    assert m["can_resend_branded_email"] is False
    assert m["graph_request_id"] == "req-blocked-403"
    assert m["graph_correlation_id"] == "corr-blocked-403"
    assert m["is_active"] is False

    # Attempting resend-email without a real Graph invitation MUST return 422
    bad_email_retry = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{membership_id}/resend-email",
        headers=_superadmin_headers(),
    )
    assert bad_email_retry.status_code == 422
    assert len(fake_email.sent_messages) == 0

    # Duplicate invitation for same user+hospital returns 409 conflict
    dup_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=_superadmin_headers(),
        json={
            "hospital_id": 1,
            "full_name": "Blocked Invitee",
            "email": "blocked.invitee@gmail.com",
        },
    )
    assert dup_resp.status_code == 409

    # Audit event recorded
    with session_factory() as db:
        audit_events = (
            db.execute(
                select(AuditEvent).where(
                    AuditEvent.entity_name == "HospitalMembership",
                    AuditEvent.entity_id == str(membership_id),
                )
            )
            .scalars()
            .all()
        )
        assert any("DeliveryFailed" in ev.event_type for ev in audit_events)


def test_hospital_admin_cannot_access_superadmin_invite_or_email_preview_endpoints(
    lifecycle_world: tuple[
        TestClient,
        sessionmaker[Session],
        ScriptedGraphProvider,
        RecordingEmailProvider,
        TwoHospitalWorld,
    ],
) -> None:
    """HospitalAdmin is strictly denied platform invitation & email preview/test endpoints."""
    client, _sf, _fg, _fe, _world = lifecycle_world
    ha_headers = _hospital_admin_headers(1)

    assert client.get("/api/v1/platform/email/status", headers=ha_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/platform/email/preview",
            headers=ha_headers,
            json={"template_key": "hospital_admin_invitation"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/platform/hospital-admins/invitations",
            headers=ha_headers,
            json={
                "hospital_id": 1,
                "full_name": "Unauthorized Attempt",
                "email": "unauth@hospital.org",
            },
        ).status_code
        == 403
    )


def test_admin_template_preview_and_confirmed_test_email_endpoints(
    lifecycle_world: tuple[
        TestClient,
        sessionmaker[Session],
        ScriptedGraphProvider,
        RecordingEmailProvider,
        TwoHospitalWorld,
    ],
) -> None:
    """SuperAdmin previews HTML/plain templates safely and sends confirmed test email."""
    client, _sf, _fg, fake_email, _world = lifecycle_world

    status_resp = client.get("/api/v1/platform/email/status", headers=_superadmin_headers())
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["configured"] is True
    assert status_data["provider"] == "resend"
    assert "re_test_secret_key_never_logged" not in status_resp.text
    assert len(status_data["available_templates"]) == 10

    for key in (
        "hospital_admin_invitation",
        "doctor_invitation",
        "invitation_reminder",
        "welcome",
        "account_suspended",
        "account_activated",
        "invitation_revoked",
    ):
        prev_resp = client.post(
            "/api/v1/platform/email/preview",
            headers=_superadmin_headers(),
            json={"template_key": key},
        )
        assert prev_resp.status_code == 200, prev_resp.text
        pdata = prev_resp.json()
        assert pdata["is_sample_preview"] is True
        assert pdata["rendering_status"] == "rendered"
        assert "MediConnect" in pdata["html_body"]
        assert "MediConnect" in pdata["plain_body"]
    assert len(fake_email.sent_messages) == 0

    # Test send without confirm_send=True is refused without sending
    unconfirmed = client.post(
        "/api/v1/platform/email/test-send",
        headers=_superadmin_headers(),
        json={
            "template_key": "hospital_admin_invitation",
            "recipient_email": "verify@hospital.org",
            "confirm_send": False,
        },
    )
    assert unconfirmed.status_code == 200
    assert unconfirmed.json()["submission_status"] == "failed"
    assert "confirmation" in unconfirmed.json()["detail"].lower()
    assert len(fake_email.sent_messages) == 0

    # Test send with confirm_send=True succeeds and returns provider message ID
    confirmed = client.post(
        "/api/v1/platform/email/test-send",
        headers=_superadmin_headers(),
        json={
            "template_key": "doctor_invitation",
            "recipient_email": "verify@hospital.org",
            "confirm_send": True,
        },
    )
    assert confirmed.status_code == 200
    cdata = confirmed.json()
    assert cdata["submission_status"] == "sent"
    assert cdata["provider_message_id"] == "msg-1"
    assert cdata["provider_configured"] is True
    assert len(fake_email.sent_messages) == 1


def test_template_renderer_html_escaping_expiry_omission_and_https_validation() -> None:
    """Renderer escapes untrusted input, omits expiry when None, rejects non-HTTPS CTA URLs."""
    rendered = render_email_template(
        "hospital_admin_invitation",
        {
            "recipient_name": "<script>alert(1)</script> Priya",
            "recipient_email": "priya@hospital.org",
            "hospital_name": "St. Mary & <Sons> Hospital",
            "hospital_code": "MC_STMARY",
            "role_name": "HospitalAdmin",
            "inviter_name": "Super Admin",
            "cta_url": "https://login.microsoftonline.com/redeem?id=123",
            "expires_at": None,
        },
    )
    assert "<script>" not in rendered.html_body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered.html_body
    assert "Expires" not in rendered.html_body
    assert "https://login.microsoftonline.com/redeem?id=123" in rendered.html_body
    assert "https://login.microsoftonline.com/redeem?id=123" in rendered.plain_body

    with pytest.raises(ValueError, match="https://"):
        render_email_template(
            "hospital_admin_invitation",
            {
                "recipient_name": "Priya",
                "hospital_name": "St. Mary",
                "cta_url": "javascript:alert(1)",
            },
        )


def test_email_providers_missing_config_invalid_recipient_timeout_and_auth_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cover Null provider, invalid recipient, timeout, API 401, SendGrid 202, and SMTP 535."""
    msg = EmailPayload(
        recipient_email="doctor@hospital.org",
        subject="Test Subject",
        html_body="<p>Hello</p>",
        plain_body="Hello",
    )

    # 1. Missing provider configuration
    base_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
    )
    null_provider = NullEmailProvider(base_cfg)
    assert null_provider.verify_provider().configured is False
    assert null_provider.send_email(msg).status == "not_configured"

    # 2. Invalid recipient validation
    svc = MediConnectEmailService(
        settings=base_cfg,
        provider=RecordingEmailProvider(configured=True),
    )
    invalid_res = svc.send_html_email(
        recipient_email="not-an-email",
        subject="Test",
        html_body="<p>Hi</p>",
        plain_body="Hi",
    )
    assert invalid_res.status == "failed"
    assert invalid_res.error_code == "invalid_recipient"

    # 3. Resend timeout
    def _timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("connect timed out")

    resend_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        email_branded_provider="resend",
        email_api_key="re_key",
        email_from_address="noreply@mediconnect.health",
    )
    resend_timeout = ResendEmailProvider(
        resend_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_timeout_handler)),
    )
    t_res = resend_timeout.send_email(msg)
    assert t_res.status == "failed"
    assert t_res.error_code == "provider_timeout"

    # 4. Brevo 401 authentication failure
    def _auth_fail_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Unauthorized API key"})

    brevo_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        email_branded_provider="brevo",
        email_api_key="xkeysib-bad",
        email_from_address="noreply@mediconnect.health",
    )
    brevo_fail = BrevoEmailProvider(
        brevo_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_auth_fail_handler)),
    )
    b_res = brevo_fail.send_email(msg)
    assert b_res.status == "failed"
    assert b_res.error_code == "api_auth_failed"
    assert b_res.http_status == 401

    # 5. SendGrid 202 success + message id header
    def _sg_ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(202, headers={"X-Message-Id": "sg-msg-12345"})

    sg_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        email_branded_provider="sendgrid",
        email_api_key="SG.valid",
        email_from_address="noreply@mediconnect.health",
    )
    sg_ok = SendGridEmailProvider(
        sg_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_sg_ok_handler)),
    )
    sg_res = sg_ok.send_email(msg)
    assert sg_res.accepted is True
    assert sg_res.message_id == "sg-msg-12345"

    # 6. SMTP authentication failure (never leaks password)
    class _FakeSmtpAuthFail:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> _FakeSmtpAuthFail:
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def ehlo(self) -> None:
            return None

        def starttls(self, **_kwargs: Any) -> None:
            return None

        def login(self, _user: str, _pwd: str) -> None:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed")

    monkeypatch.setattr(smtplib, "SMTP", _FakeSmtpAuthFail)
    smtp_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        email_branded_provider="smtp",
        smtp_host="smtp.example.org",
        smtp_port=587,
        smtp_username="user",
        smtp_password="wrong-password",
        smtp_use_tls=True,
        email_from_address="noreply@mediconnect.health",
    )
    smtp_provider = SmtpEmailProvider(smtp_cfg, smtp_factory=_FakeSmtpAuthFail)
    smtp_res = smtp_provider.send_email(msg)
    assert smtp_res.status == "failed"
    assert smtp_res.error_code == "smtp_auth_failed"
    assert "wrong-password" not in (smtp_res.error_detail or "")
