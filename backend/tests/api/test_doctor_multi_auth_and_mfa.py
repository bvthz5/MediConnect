"""API & unit tests for Doctor multi-auth onboarding, Google OAuth, TOTP MFA, and M3.7 SQL."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from alembic import command as alembic_command
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.mfa_totp import compute_totp_code, encrypt_totp_secret
from app.database.bootstrap import _build_alembic_config
from app.database.session import get_db_session
from app.main import create_app
from app.modules.hospital.models import Hospital, HospitalAdminInvitation, HospitalMembership
from app.modules.identity.doctor_auth_schemas import DoctorGoogleOAuthCallbackRequest
from app.modules.identity.doctor_auth_service import (
    DoctorAuthService,
    clear_doctor_auth_rate_limits,
)
from app.modules.identity.models import (
    DoctorInvitationAuthMethod,
    Role,
    UserAccount,
    UserRole,
)
from tests.api.test_hospital_operations import _create_sqlite_schema


class _FakeSigningKey:
    def __init__(self, key: object) -> None:
        self.key = key


class _FakeJwksClient:
    def __init__(self, public_key: object) -> None:
        self._key = public_key

    def get_signing_key_from_jwt(self, _token: str) -> _FakeSigningKey:
        return _FakeSigningKey(self._key)


def _setup_world(*, doctor_mfa_required: bool = False):
    clear_doctor_auth_rate_limits()
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session, sessionmaker
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    _create_sqlite_schema(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS DoctorInvitationAuthMethod (
                    InvitationAuthMethodID INTEGER PRIMARY KEY AUTOINCREMENT,
                    InvitationID INTEGER NOT NULL,
                    AuthMethod TEXT NOT NULL,
                    IsEnabled BOOLEAN NOT NULL DEFAULT 1
                );
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS MFAFactor (
                    MFAFactorID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    FactorType TEXT NOT NULL DEFAULT 'TOTP',
                    EncryptedSecret TEXT NOT NULL,
                    Status TEXT NOT NULL DEFAULT 'Pending',
                    VerifiedAt TEXT NULL,
                    CreatedAt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS MFARecoveryCode (
                    RecoveryCodeID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    CodeHash TEXT NOT NULL,
                    UsedAt TEXT NULL,
                    CreatedAt TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
        )
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with session_local() as db:
        db.add(
            Hospital(
                hospital_id=1,
                hospital_code="MEDICONNECT_A",
                hospital_name="MediConnect Test Hospital A",
                registration_number="REG-A-001",
                hospital_status="Active",
            )
        )
        db.add_all(
            [
                Role(role_id=1, role_name="SuperAdmin"),
                Role(role_id=2, role_name="HospitalAdmin"),
                Role(role_id=3, role_name="Doctor"),
                Role(role_id=4, role_name="Patient"),
            ]
        )
        db.add(
            UserAccount(
                user_id=3,
                identity_provider="EntraID",
                external_subject_id="admin-a-oid",
                email="admin-a@hosp-a.org",
                display_name="Admin Alpha",
                account_status="Active",
            )
        )
        db.add(UserRole(user_id=3, role_id=2))
        db.add(
            HospitalMembership(
                user_id=3,
                hospital_id=1,
                role_id=2,
                is_active=True,
            )
        )
        db.commit()
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        database_url="mssql+pyodbc://test-sql.database.windows.net:1433/MediConnect?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no",
        local_jwt_signing_key="test-doctor-multi-auth-signing-key-32-chars",
        google_client_id="google-client-id-123",
        google_client_secret="google-client-secret-xyz",
        google_redirect_uri="http://localhost:5175/auth/google/callback",
        google_doctor_redirect_uri="http://localhost:5174/auth/google/callback",
        doctor_portal_base_url="http://localhost:5174",
        doctor_mfa_required=doctor_mfa_required,
        doctor_mfa_totp_enabled=True,
        email_provider="none",
    )

    app = create_app(settings)

    def _override_db() -> Session:  # type: ignore[misc]
        with session_local() as s:
            yield s

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    return app, session_local, settings, private_key, public_key


def test_doctor_multi_auth_google_onboarding_and_totp_mfa(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, session_local, settings, private_key, public_key = _setup_world(
        doctor_mfa_required=True
    )
    monkeypatch.setattr("app.modules.identity.service.get_settings", lambda: settings)
    monkeypatch.setattr("app.modules.hospital.context.get_settings", lambda: settings)
    client = TestClient(app)
    admin_headers = {
        "Authorization": "Bearer dev:hospitaladmin:admin-a-oid:mfa",
        "X-Hospital-ID": "1",
    }

    # 1. Empty auth_methods rejected when send_invitation=True
    bad_resp = client.post(
        "/api/v1/hospital/doctors",
        headers=admin_headers,
        json={
            "first_name": "Arjun",
            "last_name": "Mehta",
            "professional_registration_no": "REG-9001",
            "email": "dr.arjun@gmail.com",
            "send_invitation": True,
            "auth_methods": [],
        },
    )
    assert bad_resp.status_code == 422

    # 2. Create doctor with multi-auth: local_password + google_oauth
    create_resp = client.post(
        "/api/v1/hospital/doctors",
        headers=admin_headers,
        json={
            "first_name": "Arjun",
            "last_name": "Mehta",
            "professional_registration_no": "REG-9001",
            "email": "dr.arjun@gmail.com",
            "send_invitation": True,
            "auth_methods": ["local_password", "google_oauth"],
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    doctor_id = create_resp.json()["doctor_id"]

    with session_local() as db:
        inv = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.invited_email == "dr.arjun@gmail.com"
            )
        ).scalar_one()
        methods = set(
            db.execute(
                select(DoctorInvitationAuthMethod.auth_method).where(
                    DoctorInvitationAuthMethod.invitation_id == inv.invitation_id
                )
            )
            .scalars()
            .all()
        )
        assert methods == {"local_password", "google_oauth"}
        assert inv.invitation_status == "Pending"

    # 3. Doctor Google OAuth authorize URL uses GOOGLE_DOCTOR_REDIRECT_URI
    auth_url_resp = client.get("/api/v1/auth/doctor/google/authorize")
    assert auth_url_resp.status_code == 200
    parsed = urlparse(auth_url_resp.json()["authorize_url"])
    qs = parse_qs(parsed.query)
    assert qs["redirect_uri"] == ["http://localhost:5174/auth/google/callback"]
    state = auth_url_resp.json()["state"]
    state_claims = jwt.decode(state, options={"verify_signature": False})
    nonce = state_claims["nonce"]

    # 4. Complete Google OAuth callback via mocked token exchange + JWKS
    id_token = jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": "google-client-id-123",
            "sub": "google-sub-arjun-001",
            "email": "dr.arjun@gmail.com",
            "email_verified": True,
            "nonce": nonce,
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"id_token": id_token})
    )
    with session_local() as db:
        svc = DoctorAuthService(
            db,
            settings=settings,
            http_client=httpx.Client(transport=transport),
            jwks_client=_FakeJwksClient(public_key),  # type: ignore[arg-type]
        )
        login_res = svc.handle_google_callback(
            DoctorGoogleOAuthCallbackRequest(code="code-1", state=state)
        )
    assert login_res.auth_method == "google_oauth"
    assert login_res.mfa_required is True
    assert login_res.mfa_verified is False

    # 5. Before MFA verification, /api/v1/identity/me rejects with 403 when doctor_mfa_required=True
    doc_headers = {"Authorization": f"Bearer {login_res.access_token}"}
    me_blocked = client.get("/api/v1/identity/me", headers=doc_headers)
    assert me_blocked.status_code == 403

    # 6. Enroll TOTP MFA, verify code, receive 8 recovery codes + mfa_verified=True JWT
    enroll_resp = client.post("/api/v1/auth/doctor/mfa/enroll", headers=doc_headers)
    assert enroll_resp.status_code == 200
    secret = enroll_resp.json()["secret"]
    totp_code = compute_totp_code(secret)

    bad_mfa = client.post(
        "/api/v1/auth/doctor/mfa/verify",
        headers=doc_headers,
        json={"code": "000000" if totp_code != "000000" else "111111"},
    )
    assert bad_mfa.status_code == 401

    verify_resp = client.post(
        "/api/v1/auth/doctor/mfa/verify",
        headers=doc_headers,
        json={"code": totp_code},
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["mfa_verified"] is True
    recovery_codes = verify_resp.json()["recovery_codes"]
    assert len(recovery_codes) == 8

    # TOTP replay in the same time step must be rejected
    totp_replay = client.post(
        "/api/v1/auth/doctor/mfa/verify",
        headers=doc_headers,
        json={"code": totp_code},
    )
    assert totp_replay.status_code == 401

    # OAuth state replay must be rejected
    with session_local() as db:
        svc = DoctorAuthService(
            db,
            settings=settings,
            http_client=httpx.Client(transport=transport),
            jwks_client=_FakeJwksClient(public_key),  # type: ignore[arg-type]
        )
        with pytest.raises(AuthenticationError, match="already been consumed"):
            svc.handle_google_callback(
                DoctorGoogleOAuthCallbackRequest(code="code-1", state=state)
            )

    # 7. With mfa_verified=True JWT, /api/v1/identity/me succeeds and shows hospital_memberships
    mfa_headers = {"Authorization": f"Bearer {verify_resp.json()['access_token']}"}
    me_ok = client.get("/api/v1/identity/me", headers=mfa_headers)
    assert me_ok.status_code == 200
    assert me_ok.json()["mfa_verified"] is True
    assert me_ok.json()["auth_method"] == "google_oauth"
    assert len(me_ok.json()["hospital_memberships"]) == 1

    # 8. Recovery code works once and cannot be replayed
    rec_ok = client.post(
        "/api/v1/auth/doctor/mfa/recovery",
        headers=doc_headers,
        json={"recovery_code": recovery_codes[0]},
    )
    assert rec_ok.status_code == 200
    rec_replay = client.post(
        "/api/v1/auth/doctor/mfa/recovery",
        headers=doc_headers,
        json={"recovery_code": recovery_codes[0]},
    )
    assert rec_replay.status_code == 401

    # Regenerate recovery codes (requires mfa_verified=True) & invalidate prior unused codes
    regen_resp = client.post(
        "/api/v1/auth/doctor/mfa/recovery/regenerate",
        headers=mfa_headers,
    )
    assert regen_resp.status_code == 200
    new_codes = regen_resp.json()["recovery_codes"]
    assert len(new_codes) == 8
    old_unused = client.post(
        "/api/v1/auth/doctor/mfa/recovery",
        headers=doc_headers,
        json={"recovery_code": recovery_codes[1]},
    )
    assert old_unused.status_code == 401

    # Cross-hospital admin cannot revoke Hospital A's doctor
    other_admin_headers = {
        "Authorization": "Bearer dev:hospitaladmin:admin-b-oid:mfa",
        "X-Hospital-ID": "2",
    }
    cross_revoke = client.post(
        f"/api/v1/hospital/doctors/{doctor_id}/invitation/revoke",
        headers=other_admin_headers,
    )
    assert cross_revoke.status_code == 403


def test_silent_google_linking_rejected_and_explicit_linking_and_mfa_key_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, session_local, settings, private_key, public_key = _setup_world(
        doctor_mfa_required=True
    )
    monkeypatch.setattr("app.modules.identity.service.get_settings", lambda: settings)
    monkeypatch.setattr("app.modules.hospital.context.get_settings", lambda: settings)
    client = TestClient(app)
    admin_headers = {
        "Authorization": "Bearer dev:hospitaladmin:admin-a-oid:mfa",
        "X-Hospital-ID": "1",
    }

    # Create active doctor (no Google link yet)
    resp = client.post(
        "/api/v1/hospital/doctors",
        headers=admin_headers,
        json={
            "first_name": "Meera",
            "last_name": "Nair",
            "professional_registration_no": "REG-9002",
            "email": "dr.meera@gmail.com",
            "send_invitation": False,
        },
    )
    assert resp.status_code == 201
    with session_local() as db:
        u = db.execute(
            select(UserAccount).where(UserAccount.email == "dr.meera@gmail.com")
        ).scalar_one()
        u.account_status = "Active"
        db.commit()

    # Silent email-only Google login must be rejected
    auth_url_resp = client.get("/api/v1/auth/doctor/google/authorize")
    state = auth_url_resp.json()["state"]
    nonce = jwt.decode(state, options={"verify_signature": False})["nonce"]
    id_token = jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": "google-client-id-123",
            "sub": "google-sub-meera-001",
            "email": "dr.meera@gmail.com",
            "email_verified": True,
            "nonce": nonce,
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "kid-1"},
    )
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"id_token": id_token})
    )
    with session_local() as db:
        svc = DoctorAuthService(
            db,
            settings=settings,
            http_client=httpx.Client(transport=transport),
            jwks_client=_FakeJwksClient(public_key),  # type: ignore[arg-type]
        )
        with pytest.raises(AuthorizationError, match="not linked"):
            svc.handle_google_callback(
                DoctorGoogleOAuthCallbackRequest(code="code-2", state=state)
            )

    # Production with doctor_mfa_required=True and missing MFA_ENCRYPTION_KEY fails closed
    prod_like = settings.model_copy(
        update={"environment": "production", "mfa_encryption_key": ""}
    )
    with pytest.raises(ValueError, match="MFA_ENCRYPTION_KEY"):
        encrypt_totp_secret(prod_like, "JBSWY3DPEHPK3PXP")


def test_m3_7_offline_sql_generates_mfa_tables_and_auth_methods(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = _build_alembic_config()
    alembic_command.upgrade(cfg, "b2c3d4e5f6a7:c3d4e5f6a7b8", sql=True)
    out = capsys.readouterr().out
    assert "CREATE TABLE [DoctorInvitationAuthMethod]" in out
    assert "CREATE TABLE [MFAFactor]" in out
    assert "CREATE TABLE [MFARecoveryCode]" in out
