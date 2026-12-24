"""End-to-end API & unit tests for HospitalAdmin local auth, Google OAuth, and SMTP onboarding."""

from __future__ import annotations

import smtplib
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.modules.hospital.dependencies import get_hospital_tenant_repository
from app.modules.hospital.models import HospitalMembership
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.hospital_admin_auth_router import get_hospital_admin_auth_service
from app.modules.identity.hospital_admin_auth_service import HospitalAdminAuthService
from app.modules.identity.models import (
    Role,
    UserAccount,
    UserOAuthIdentity,
    UserRole,
)
from app.modules.notifications.email_provider import EmailPayload, SmtpEmailProvider
from app.modules.notifications.email_service import MediConnectEmailService
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld

hospital_ops_world = _hospital_ops_world


def test_smtp_provider_success_auth_error_and_ambiguous_timeout() -> None:
    settings = Settings(
        environment="test",
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="sender@gmail.com",
        smtp_password="app-password",
        email_provider="smtp",
        email_from_address="sender@gmail.com",
    )
    payload = EmailPayload(
        recipient_email="admin@hospital.org",
        subject="MediConnect Activation",
        plain_body="Activate your account.",
        html_body="<p>Activate your account.</p>",
        idempotency_key="smtp-test-1",
    )

    class _FakeSmtpSuccess:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            self.sent = 0

        def __enter__(self) -> _FakeSmtpSuccess:
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def ehlo(self) -> None:
            pass

        def starttls(self, **_kwargs: Any) -> None:
            pass

        def login(self, _u: str, _p: str) -> None:
            pass

        def send_message(self, _msg: Any) -> dict[str, Any]:
            self.sent += 1
            return {}

    res_ok = SmtpEmailProvider(settings, smtp_factory=_FakeSmtpSuccess).send_email(payload)
    assert res_ok.accepted is True
    assert res_ok.status == "sent"
    assert res_ok.message_id == "smtp-test-1"

    class _FakeSmtpAuthFail(_FakeSmtpSuccess):
        def login(self, _u: str, _p: str) -> None:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

    res_auth = SmtpEmailProvider(settings, smtp_factory=_FakeSmtpAuthFail).send_email(payload)
    assert res_auth.accepted is False
    assert res_auth.status == "failed"
    assert res_auth.error_code == "smtp_auth_failed"

    attempts = 0

    class _FakeSmtpTimeout(_FakeSmtpSuccess):
        def send_message(self, _msg: Any) -> dict[str, Any]:
            nonlocal attempts
            attempts += 1
            raise TimeoutError("timed out")

    res_timeout = SmtpEmailProvider(settings, smtp_factory=_FakeSmtpTimeout).send_email(payload)
    assert res_timeout.accepted is False
    assert res_timeout.status == "unknown"
    assert res_timeout.error_code == "provider_timeout"
    assert attempts == 1


def test_hospital_admin_onboarding_activation_login_lockout_and_reset(
    hospital_ops_world: tuple[TwoHospitalWorld, Any, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world, _session_local, _graph_provider = hospital_ops_world
    test_settings = Settings(
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        local_password_auth_enabled=True,
        local_jwt_signing_key="test-local-jwt-signing-key-at-least-32-chars",
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="noreply@mediconnect.test",
        smtp_password="app-password-secret",
        email_provider="smtp",
        email_from_address="noreply@mediconnect.test",
        app_base_url="http://localhost:5175",
        auth_login_max_attempts=3,
        auth_login_lockout_minutes=15,
    )
    world.client.app.dependency_overrides[get_settings] = lambda: test_settings
    monkeypatch.setattr("app.modules.platform.service.get_settings", lambda: test_settings)

    sent_emails: list[dict[str, Any]] = []

    def _capture_send(
        self: MediConnectEmailService,
        *,
        template_key: str,
        recipient_email: str,
        context: dict[str, Any],
        **_kwargs: Any,
    ) -> tuple[Any, Any]:
        sent_emails.append(
            {
                "template_key": template_key,
                "recipient_email": recipient_email,
                "cta_url": context.get("cta_url"),
            }
        )
        from app.modules.notifications.email_provider import EmailSendResult

        return None, EmailSendResult(
            accepted=True,
            provider="smtp",
            status="sent",
            message_id=f"msg-{len(sent_emails)}",
        )

    monkeypatch.setattr(MediConnectEmailService, "send_template_email", _capture_send)

    # 1. SuperAdmin invites HospitalAdmin (defaults to local_password_google)
    resp = world.client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers={"Authorization": "Bearer dev:SuperAdmin:sup-001:mfa"},
        json={
            "hospital_id": HOSPITAL_A,
            "full_name": "Alice Admin",
            "email": "  ALICE.Admin@Hospital.org ",
            "phone_number": "+919876543210",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["invitation_status"] == "PendingInvitation"
    assert body["email_delivery_status"] == "local_activation_sent"
    assert len(sent_emails) == 1
    assert sent_emails[0]["template_key"] == "hospital_admin_local_activation"
    assert sent_emails[0]["recipient_email"] == "alice.admin@hospital.org"
    activation_url = str(sent_emails[0]["cta_url"])
    raw_token = activation_url.split("token=", 1)[1]

    # 2. Case-insensitive duplicate email rejected
    dup_resp = world.client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers={"Authorization": "Bearer dev:SuperAdmin:sup-001:mfa"},
        json={
            "hospital_id": HOSPITAL_A,
            "full_name": "Alice Duplicate",
            "email": "alice.admin@hospital.org",
        },
    )
    assert dup_resp.status_code == 409

    # 3. Activation status check (does not consume token)
    status_resp = world.client.get(
        "/api/v1/auth/hospital-admin/activation-status",
        params={"token": raw_token},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "valid"

    # 4. Activate account with Argon2id password
    act_resp = world.client.post(
        "/api/v1/auth/hospital-admin/activate",
        json={
            "token": raw_token,
            "password": "StrongAdminPassword!2026",
            "confirm_password": "StrongAdminPassword!2026",
            "accept_terms": True,
        },
    )
    assert act_resp.status_code == 200, act_resp.text
    assert act_resp.json()["status"] == "activated"

    # 5. Token replay rejected
    replay_resp = world.client.post(
        "/api/v1/auth/hospital-admin/activate",
        json={
            "token": raw_token,
            "password": "AnotherPassword!2026",
            "confirm_password": "AnotherPassword!2026",
            "accept_terms": True,
        },
    )
    assert replay_resp.status_code in (400, 422)

    # 6. Login succeeds and enforces Hospital A vs Hospital B isolation
    login_resp = world.client.post(
        "/api/v1/auth/hospital-admin/login",
        json={"email": "ALICE.ADMIN@hospital.org", "password": "StrongAdminPassword!2026"},
    )
    assert login_resp.status_code == 200, login_resp.text
    jwt_token = login_resp.json()["access_token"]
    assert login_resp.json()["auth_method"] == "local_password"

    # Switch identity & tenant resolution to SQLite so the newly activated HospitalAdmin resolves
    world.client.app.dependency_overrides.pop(get_identity_repository, None)
    world.client.app.dependency_overrides.pop(get_hospital_tenant_repository, None)

    me_resp = world.client.get(
        "/api/v1/identity/me",
        headers={"Authorization": f"Bearer {jwt_token}"},
    )
    assert me_resp.status_code == 200
    assert "HospitalAdmin" in me_resp.json()["roles"]

    h1_resp = world.client.get(
        "/api/v1/hospital/departments",
        headers={"Authorization": f"Bearer {jwt_token}", "X-Hospital-ID": str(HOSPITAL_A)},
    )
    assert h1_resp.status_code == 200
    h2_resp = world.client.get(
        "/api/v1/hospital/departments",
        headers={"Authorization": f"Bearer {jwt_token}", "X-Hospital-ID": str(HOSPITAL_B)},
    )
    assert h2_resp.status_code == 403

    # 7. Wrong password lockout after 3 attempts
    for _ in range(3):
        bad = world.client.post(
            "/api/v1/auth/hospital-admin/login",
            json={"email": "alice.admin@hospital.org", "password": "WrongPassword!999"},
        )
        assert bad.status_code == 401
    locked = world.client.post(
        "/api/v1/auth/hospital-admin/login",
        json={"email": "alice.admin@hospital.org", "password": "StrongAdminPassword!2026"},
    )
    assert locked.status_code == 401
    assert "locked" in locked.json()["message"].lower()

    # 8. Forgot + Reset password revokes existing JWT session
    forgot_resp = world.client.post(
        "/api/v1/auth/hospital-admin/forgot-password",
        json={"email": "alice.admin@hospital.org"},
    )
    assert forgot_resp.status_code == 200
    reset_url = str(sent_emails[-1]["cta_url"])
    reset_token = reset_url.split("token=", 1)[1]

    reset_resp = world.client.post(
        "/api/v1/auth/hospital-admin/reset-password",
        json={
            "token": reset_token,
            "new_password": "UpdatedAdminPassword!2026",
            "confirm_password": "UpdatedAdminPassword!2026",
        },
    )
    assert reset_resp.status_code == 200

    revoked_me = world.client.get(
        "/api/v1/identity/me",
        headers={"Authorization": f"Bearer {jwt_token}"},
    )
    assert revoked_me.status_code == 401


def test_google_oauth_authorize_callback_linking_and_security_guards(
    hospital_ops_world: tuple[TwoHospitalWorld, Any, Any],
) -> None:
    world, session_local, _graph_provider = hospital_ops_world
    test_settings = Settings(
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        local_password_auth_enabled=True,
        local_jwt_signing_key="test-local-jwt-signing-key-at-least-32-chars",
        google_client_id="google-test-client-id.apps.googleusercontent.com",
        google_client_secret="google-test-client-secret",
        google_redirect_uri="http://localhost:5175/auth/google/callback",
    )
    world.client.app.dependency_overrides[get_settings] = lambda: test_settings
    world.client.app.dependency_overrides.pop(get_identity_repository, None)

    # Provision an active HospitalAdmin in the test DB
    with session_local() as session:
        ha_role = session.execute(
            select(Role).where(Role.role_name == "HospitalAdmin")
        ).scalar_one()
        u = UserAccount(
            identity_provider="EntraID",
            external_subject_id="pending-invite:google-user-1",
            email="google.admin@hospital.org",
            display_name="Google Admin",
            account_status="Active",
        )
        session.add(u)
        session.flush()
        session.add(UserRole(user_id=u.user_id, role_id=ha_role.role_id, is_active=True))
        session.add(
            HospitalMembership(
                hospital_id=HOSPITAL_A,
                user_id=u.user_id,
                role_id=ha_role.role_id,
                is_active=True,
            )
        )
        session.commit()

    cfg_resp = world.client.get("/api/v1/auth/hospital-admin/google/config")
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["enabled"] is True

    auth_resp = world.client.get("/api/v1/auth/hospital-admin/google/authorize")
    assert auth_resp.status_code == 200
    state = auth_resp.json()["state"]
    state_claims = jwt.decode(
        state,
        key=test_settings.local_jwt_signing_key,
        algorithms=["HS256"],
        options={"verify_signature": True},
    )
    nonce = state_claims["nonce"]

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _FakeSigningKey:
        key = public_key

    class _FakeJwksClient:
        def get_signing_key_from_jwt(self, _token: str) -> _FakeSigningKey:
            return _FakeSigningKey()

    def _make_google_id_token(
        *,
        sub: str = "google-sub-12345",
        email: str = "google.admin@hospital.org",
        email_verified: bool = True,
        aud: str = test_settings.google_client_id,
        token_nonce: str = nonce,
    ) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "iss": "https://accounts.google.com",
                "aud": aud,
                "sub": sub,
                "email": email,
                "email_verified": email_verified,
                "nonce": token_nonce,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=5)).timestamp()),
            },
            private_key,
            algorithm="RS256",
        )

    current_id_token = _make_google_id_token()

    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id_token": current_id_token, "access_token": "ga"})

    fake_http = httpx.Client(transport=httpx.MockTransport(_handler))

    def _override_ha_service():
        with session_local() as s:
            yield HospitalAdminAuthService(
                session=s,
                settings=test_settings,
                http_client=fake_http,
                jwks_client=_FakeJwksClient(),  # type: ignore[arg-type]
            )

    world.client.app.dependency_overrides[get_hospital_admin_auth_service] = _override_ha_service

    # 1. Valid Google callback links UserOAuthIdentity and issues HospitalAdmin JWT
    cb_resp = world.client.post(
        "/api/v1/auth/hospital-admin/google/callback",
        json={"code": "valid-auth-code", "state": state},
    )
    assert cb_resp.status_code == 200, cb_resp.text
    assert cb_resp.json()["auth_method"] == "google_oauth"
    assert cb_resp.json()["email"] == "google.admin@hospital.org"

    with session_local() as s:
        link = s.execute(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.provider_subject == "google-sub-12345"
            )
        ).scalar_one_or_none()
        assert link is not None

    # 2. Replaying same state is rejected
    replay_state = world.client.post(
        "/api/v1/auth/hospital-admin/google/callback",
        json={"code": "valid-auth-code", "state": state},
    )
    assert replay_state.status_code == 401

    # 3. Unverified Google email is rejected
    auth_resp2 = world.client.get("/api/v1/auth/hospital-admin/google/authorize")
    state2 = auth_resp2.json()["state"]
    nonce2 = jwt.decode(
        state2,
        key=test_settings.local_jwt_signing_key,
        algorithms=["HS256"],
    )["nonce"]
    current_id_token = _make_google_id_token(
        sub="google-sub-unverified",
        email_verified=False,
        token_nonce=nonce2,
    )
    unverified_resp = world.client.post(
        "/api/v1/auth/hospital-admin/google/callback",
        json={"code": "code2", "state": state2},
    )
    assert unverified_resp.status_code == 401

    # 4. Wrong audience is rejected
    auth_resp3 = world.client.get("/api/v1/auth/hospital-admin/google/authorize")
    state3 = auth_resp3.json()["state"]
    nonce3 = jwt.decode(
        state3,
        key=test_settings.local_jwt_signing_key,
        algorithms=["HS256"],
    )["nonce"]
    current_id_token = _make_google_id_token(
        aud="wrong-audience.apps.googleusercontent.com",
        token_nonce=nonce3,
    )
    bad_aud_resp = world.client.post(
        "/api/v1/auth/hospital-admin/google/callback",
        json={"code": "code3", "state": state3},
    )
    assert bad_aud_resp.status_code == 401
