"""Regression tests for HospitalAdmin invitation lookup, resend lifecycle, Graph errors & CORS."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.integrations.email import GraphInvitationResult
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.hospital.invitation_selector import (
    acquire_invitation_resend_slot,
    select_current_hospital_admin_invitation,
)
from app.modules.hospital.models import HospitalAdminInvitation, HospitalMembership
from app.modules.identity.models import UserAccount
from tests.api.test_graph_email_and_invitations import (  # noqa: F401
    FakeGraphProvider,
    graph_world,
)
from tests.api.test_platform_admin import platform_world  # noqa: F401


def test_invitation_selector_handles_multiple_historical_and_duplicate_active_rows(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    """Reproduces Membership 2 crash (Revoked + Failed rows) and all selector edge cases."""
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # Create initial invitation, revoke it, then create a failed new invitation
    inv_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Multi History Admin",
            "email": "multi.history@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv_resp.status_code == 201
    m_id = inv_resp.json()["membership"]["membership_id"]
    u_id = inv_resp.json()["membership"]["user_id"]

    assert (
        client.post(
            f"/api/v1/platform/hospital-admins/memberships/{m_id}/revoke",
            headers=sa_headers,
        ).status_code
        == 200
    )

    fake_graph.next_result = GraphInvitationResult(
        outcome="permission_denied",
        http_status=403,
        error_code="Authorization_RequestDenied",
        error_detail="Invitations were blocked due to suspicious activity.",
    )
    recreated = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/new-invitation",
        headers=sa_headers,
    )
    assert recreated.status_code == 201
    assert recreated.json()["invitation_status"] == "Failed"
    assert recreated.json()["graph_http_status"] == 403
    guidance = (recreated.json()["membership"]["failure_guidance"] or "").lower()
    assert "temporarily blocked guest invitations" in guidance
    assert "microsoft support" in guidance

    # Now DB has 2 rows for m_id: #1 Revoked, #2 Failed. Resend must NOT raise MultipleResultsFound!
    resend_ok = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert resend_ok.status_code == 200
    assert resend_ok.json()["email_delivery_status"] == "invitation_created"
    assert resend_ok.json()["membership"]["send_count"] == 1

    # Verify historical Revoked row was preserved untouched and no duplicate membership was created
    with session_factory() as db:
        all_invs = list(
            db.execute(
                select(HospitalAdminInvitation)
                .where(HospitalAdminInvitation.membership_id == m_id)
                .order_by(HospitalAdminInvitation.invitation_id.asc())
            )
            .scalars()
            .all()
        )
        assert len(all_invs) == 2
        assert all_invs[0].invitation_status == "Revoked"
        assert all_invs[1].invitation_status == "Pending"

        # When an extra unexpected Pending row exists, select newest active without deleting
        extra_pending = HospitalAdminInvitation(
            hospital_id=1,
            membership_id=m_id,
            user_id=u_id,
            invited_email="multi.history@gmail.com",
            display_name="Multi History Admin",
            invitation_status="Pending",
            delivery_status="invitation_created",
            redirect_url="https://admin.mediconnect.local/login",
            send_count=1,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        db.add(extra_pending)
        db.commit()
        selected = select_current_hospital_admin_invitation(db, membership_id=m_id)
        assert selected is not None
        assert selected.invitation_id == extra_pending.invitation_id

        # If an Accepted row exists, Accepted takes precedence
        all_invs[0].invitation_status = "Accepted"
        all_invs[0].redeemed_at = datetime.now(UTC)
        db.commit()
        redeemed = select_current_hospital_admin_invitation(db, membership_id=m_id)
        assert redeemed is not None
        assert redeemed.invitation_id == all_invs[0].invitation_id

    # Resending an already-redeemed membership returns 409 Conflict
    redeemed_resend = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert redeemed_resend.status_code == 409


def test_resend_handles_graph_403_401_429_500_concurrency_and_auth_failures(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # Missing membership -> 404
    assert (
        client.post(
            "/api/v1/platform/hospital-admins/memberships/99999/resend-invitation",
            headers=sa_headers,
        ).status_code
        == 404
    )

    # Non-SuperAdmin caller -> 403
    assert (
        client.post(
            "/api/v1/platform/hospital-admins/memberships/1/resend-invitation",
            headers={"Authorization": "Bearer dev:hospitaladmin:ha-001:mfa"},
        ).status_code
        == 403
    )

    inv_resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "Graph Error Admin",
            "email": "graph.errors@gmail.com",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv_resp.status_code == 201
    m_id = inv_resp.json()["membership"]["membership_id"]

    # Backdate cooldown so we can test Graph failure branches
    with session_factory() as db:
        inv = select_current_hospital_admin_invitation(db, membership_id=m_id)
        assert inv is not None
        inv.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
        db.commit()

    # 1. Graph 403 (suspicious activity / tenant_invitations_blocked)
    fake_graph.next_result = GraphInvitationResult(
        outcome="permission_denied",
        http_status=403,
        graph_request_id="req-403-block",
        graph_correlation_id="corr-403-block",
        tenant_invitations_blocked=True,
        error_code="tenant_invitations_blocked",
        graph_error_code="Authorization_RequestDenied",
        error_detail="Invitations blocked due to suspicious activity.",
    )
    r403 = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r403.status_code == 502
    r403_body = r403.json()
    assert r403_body["error"] == "tenant_invitations_blocked"
    assert r403_body["graph_error_code"] == "Authorization_RequestDenied"
    assert r403_body["graph_http_status"] == 403
    assert r403_body["graph_request_id"] == "req-403-block"
    assert r403_body["graph_correlation_id"] == "corr-403-block"
    assert r403_body["retryable"] is False
    assert r403_body["submitted"] is False
    assert r403_body["invitation_id"] is not None
    with session_factory() as db:
        inv_after_403 = select_current_hospital_admin_invitation(db, membership_id=m_id)
        assert inv_after_403 is not None
        assert inv_after_403.send_count == 1  # Not incremented on failure
        assert inv_after_403.graph_error_code == "Authorization_RequestDenied"
        assert inv_after_403.delivery_status == "delivery_failed"

    # Reset local circuit breaker before testing Graph 401
    assert (
        client.post(
            "/api/v1/platform/invitations/circuit-breaker/reset",
            headers=sa_headers,
        ).status_code
        == 200
    )

    # 2. Graph 401
    fake_graph.next_result = GraphInvitationResult(
        outcome="permission_denied",
        http_status=401,
        error_code="InvalidAuthenticationToken",
        graph_error_code="InvalidAuthenticationToken",
        error_detail="Access token validation failed.",
    )
    r401 = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r401.status_code == 502
    assert r401.json()["graph_http_status"] == 401
    assert r401.json()["retryable"] is False

    # 3. Graph 429 throttled
    fake_graph.next_result = GraphInvitationResult(
        outcome="throttled",
        http_status=429,
        error_code="graph_http_429",
        graph_error_code="TooManyRequests",
        error_detail="Microsoft Graph throttled the request.",
        retry_after_seconds=30,
    )
    r429 = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r429.status_code == 502
    assert r429.json()["graph_http_status"] == 429
    assert r429.json()["retryable"] is True

    # 4. Graph 503
    fake_graph.next_result = GraphInvitationResult(
        outcome="delivery_failed",
        http_status=503,
        error_code="graph_http_503",
        graph_error_code="ServiceUnavailable",
        error_detail="Microsoft Graph temporarily unavailable.",
    )
    r503 = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r503.status_code == 502
    assert r503.json()["graph_http_status"] == 503
    assert r503.json()["retryable"] is True

    # 4b. Ambiguous timeout after submission -> 502, retryable=False
    fake_graph.next_result = GraphInvitationResult(
        outcome="delivery_failed",
        error_code="graph_timeout_ambiguous",
        error_detail="Microsoft Graph request timed out (ReadTimeout).",
    )
    r_timeout = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r_timeout.status_code == 502
    assert r_timeout.json()["error"] == "graph_timeout_ambiguous"
    assert r_timeout.json()["retryable"] is False

    # 5. Concurrent in-flight resend rejected with 409 Conflict
    with acquire_invitation_resend_slot(m_id):
        r_conc = client.post(
            f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
            headers=sa_headers,
        )
        assert r_conc.status_code == 409

    # 6. Audit events recorded for failures
    with session_factory() as db:
        events = [
            e.event_type
            for e in db.execute(
                select(AuditEvent).where(AuditEvent.entity_id == str(m_id))
            )
            .scalars()
            .all()
        ]
        assert "HospitalAdminInvitationDeliveryFailed" in events

        # 7. Expired invitation rejected by resend (422 -> directs to Create New Invitation)
        inv = select_current_hospital_admin_invitation(db, membership_id=m_id)
        assert inv is not None
        inv.invitation_status = "Pending"
        inv.expires_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()

    r_exp = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r_exp.status_code == 422

    # 8. Suspended account rejected -> 422
    with session_factory() as db:
        inv = select_current_hospital_admin_invitation(db, membership_id=m_id)
        assert inv is not None
        inv.expires_at = datetime.now(UTC) + timedelta(days=7)
        m = db.execute(
            select(HospitalMembership).where(HospitalMembership.membership_id == m_id)
        ).scalar_one()
        u = db.execute(select(UserAccount).where(UserAccount.user_id == m.user_id)).scalar_one()
        u.account_status = "Suspended"
        db.commit()

    r_susp = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{m_id}/resend-invitation",
        headers=sa_headers,
    )
    assert r_susp.status_code == 422


def test_cors_headers_on_preflight_success_4xx_and_unhandled_500(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    client, _sf, _fg = graph_world
    allowed_origin = "http://localhost:5175"
    disallowed_origin = "https://evil.example.com"
    sa_headers = {
        "Authorization": "Bearer dev:superadmin:sup-001:mfa",
        "Origin": allowed_origin,
    }

    # 1. OPTIONS preflight
    opt = client.options(
        "/api/v1/platform/hospital-admins/memberships/2/resend-invitation",
        headers={
            "Origin": allowed_origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert opt.status_code == 200
    assert opt.headers.get("access-control-allow-origin") == allowed_origin

    # 2. 4xx response preserves CORS headers
    r404 = client.post(
        "/api/v1/platform/hospital-admins/memberships/99999/resend-invitation",
        headers=sa_headers,
    )
    assert r404.status_code == 404
    assert r404.headers.get("access-control-allow-origin") == allowed_origin

    # 3. Disallowed origin never receives Access-Control-Allow-Origin
    r_evil = client.post(
        "/api/v1/platform/hospital-admins/memberships/99999/resend-invitation",
        headers={
            "Authorization": "Bearer dev:superadmin:sup-001:mfa",
            "Origin": disallowed_origin,
        },
    )
    assert r_evil.status_code == 403
    assert r_evil.headers.get("access-control-allow-origin") is None

    # 4. Unhandled 500 exception response STILL receives validated CORS headers
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        db_auto_create=False,
        db_auto_migrate=False,
        db_auto_seed=False,
        cors_origins=[allowed_origin],
    )
    get_settings.cache_clear()
    app = create_app(settings)

    @app.get("/api/v1/_test_boom")
    def _boom() -> dict[str, str]:
        raise RuntimeError("boom")

    boom_client = TestClient(app, raise_server_exceptions=False)
    r500 = boom_client.get("/api/v1/_test_boom", headers={"Origin": allowed_origin})
    assert r500.status_code == 500
    assert r500.headers.get("access-control-allow-origin") == allowed_origin
    assert r500.headers.get("access-control-allow-credentials") == "true"

    r500_evil = boom_client.get("/api/v1/_test_boom", headers={"Origin": disallowed_origin})
    assert r500_evil.status_code == 500
    assert r500_evil.headers.get("access-control-allow-origin") is None
    get_settings.cache_clear()


def test_graph_provider_blocks_non_routable_local_domains_before_token_or_http() -> None:
    """Reserved non-routable domains (.local, .localhost, .invalid) never call live Graph."""
    from app.integrations.email import GraphInvitationRequest, MicrosoftGraphInvitationProvider

    token_called = False
    http_called = False

    def _fail_token() -> str:
        nonlocal token_called
        token_called = True
        raise AssertionError("Token acquisition must not run for non-routable local domains.")

    import httpx

    def _fail_http(_request: httpx.Request) -> httpx.Response:
        nonlocal http_called
        http_called = True
        raise AssertionError("HTTP call must not run for non-routable local domains.")

    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        graph_tenant_id="0fce2308-ea37-48d6-9489-e2f6db9686ca",
        graph_client_id="d567ba58-9dfa-472c-87da-00e47199fb4b",
        graph_auth_mode="managed_identity",
        mediconnect_invitation_redirect_url="https://myapplications.microsoft.com",
    )
    provider = MicrosoftGraphInvitationProvider(
        cfg,
        token_provider=_fail_token,
        http_client=httpx.Client(transport=httpx.MockTransport(_fail_http)),
    )
    for blocked_email in (
        "30dd1c54-a1ba-451f-952c-cb574c20bdae@mediconnect.local",
        "qa@sub.localhost",
        "test@corp.invalid",
        "staff@corp.internal",
    ):
        res = provider.send_invitation(
            GraphInvitationRequest(
                invited_email=blocked_email,
                display_name="Synthetic User",
                hospital_name="Test Hospital",
                hospital_code="MC_TEST",
                redirect_url="https://myapplications.microsoft.com",
            )
        )
        assert res.outcome == "delivery_failed"
        assert res.error_code == "non_routable_recipient_domain"
        assert res.email_delivery_status == "not_sent"

    localhost_res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="dev@localhost",
            display_name="Synthetic User",
            hospital_name="Test Hospital",
            hospital_code="MC_TEST",
            redirect_url="https://myapplications.microsoft.com",
        )
    )
    assert localhost_res.outcome == "delivery_failed"
    assert localhost_res.error_code == "invalid_recipient_email"
    assert token_called is False
    assert http_called is False


def test_resend_platform_membership_supports_pending_doctor_role_without_stuck_lock(
    graph_world: tuple[TestClient, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    """Resending a pending Doctor membership from People & Access succeeds with Doctor role."""
    client, session_factory, fake_graph = graph_world
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    with session_factory() as db:
        from app.modules.identity.models import Role, UserRole

        doc_role = db.execute(select(Role).where(Role.role_name == "Doctor")).scalar_one()
        doc_user = UserAccount(
            identity_provider="EntraID",
            external_subject_id="pending-invite:doc-resend-001",
            email="pending.doctor@hospital.org",
            display_name="Dr. Pending Resend",
            account_status="Pending",
        )
        db.add(doc_user)
        db.flush()
        db.add(UserRole(user_id=doc_user.user_id, role_id=doc_role.role_id, is_active=True))
        membership = HospitalMembership(
            hospital_id=1,
            user_id=doc_user.user_id,
            role_id=doc_role.role_id,
            is_active=False,
        )
        db.add(membership)
        db.flush()
        db.add(
            HospitalAdminInvitation(
                hospital_id=1,
                membership_id=membership.membership_id,
                user_id=doc_user.user_id,
                invited_email="pending.doctor@hospital.org",
                display_name="Dr. Pending Resend",
                invitation_status="Failed",
                delivery_status="delivery_failed",
                redirect_url="https://myapplications.microsoft.com",
                send_count=0,
                expires_at=datetime.now(UTC) + timedelta(days=7),
            )
        )
        db.commit()
        doc_mid = membership.membership_id

    resp = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{doc_mid}/resend-invitation",
        headers=sa_headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["email_delivery_status"] == "invitation_created"
    assert fake_graph.calls[-1].role_label == "Doctor"


def test_check_entra_invitations_support_report_uses_actual_graph_request_id() -> None:
    """Support report emits the actual POST /invitations request-id, never GET /organization."""
    from app.cli.check_entra_invitations import (
        EntraInvitationDiagnosticReport,
        EntraPolicyCheckResult,
        RecordedGraphFailure,
        render_microsoft_support_escalation_report,
    )

    report = EntraInvitationDiagnosticReport(
        checked_at_utc="2026-12-22T20:25:00+00:00",
        tenant_id="0fce2308-ea37-48d6-9489-e2f6db9686ca",
        tenant_domain_hint="obnimmygmail.onmicrosoft.com",
        graph_app_id="d567ba58-9dfa-472c-87da-00e47199fb4b",
        graph_auth_mode="client_secret",
        token_acquired=True,
        granted_app_permissions=["Mail.Send", "User.Invite.All"],
        has_user_invite_all=True,
        has_mail_send=True,
        organization_check=EntraPolicyCheckResult(
            endpoint="organization",
            status="not_verifiable_with_current_permissions",
            http_status=403,
            request_id="wrong-org-req-id",
            correlation_id="wrong-org-corr-id",
        ),
        latest_recorded_failure=RecordedGraphFailure(
            invitation_id=8,
            occurred_at_utc="2026-12-22T20:20:07+00:00",
            delivery_status="delivery_failed",
            error_detail="Graph 403 Forbidden: Invitations are blocked for this directory.",
            correlation_id="api-corr-id",
            graph_request_id="real-invite-req-id-403",
            graph_correlation_id="real-invite-corr-id-403",
            graph_error_code="Forbidden",
            tenant_blocked_detected=True,
        ),
        diagnosis_classification="microsoft_tenant_suspicious_activity_block",
    )
    rendered = render_microsoft_support_escalation_report(report)
    assert "real-invite-req-id-403" in rendered
    assert "real-invite-corr-id-403" in rendered
    assert "wrong-org-req-id" not in rendered
    assert "`Forbidden`" in rendered


def test_platform_router_get_invitation_provider_respects_settings_override() -> None:
    """FastAPI DI for get_invitation_provider respects app.dependency_overrides[get_settings]."""
    from app.integrations.email import GraphInvitationRequest
    from app.modules.platform.router import get_invitation_provider

    isolated_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        email_provider="none",
    )
    provider = get_invitation_provider(isolated_settings)
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="someone@gmail.com",
            display_name="Someone",
            hospital_name="Hospital",
            hospital_code="MC_H",
            redirect_url="https://myapplications.microsoft.com",
        )
    )
    assert res.outcome == "not_configured"
