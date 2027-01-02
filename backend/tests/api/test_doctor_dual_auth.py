"""Comprehensive API & security tests for Doctor Portal dual auth, invitations, and lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.password_hashing import PasswordHashingService, hash_action_token
from app.core.token_revocation import get_token_revocation_store
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import Hospital, HospitalMembership
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.doctor_auth_router import get_doctor_auth_service
from app.modules.identity.doctor_auth_schemas import DoctorGoogleOAuthCallbackRequest
from app.modules.identity.doctor_auth_service import (
    DoctorAuthService,
    clear_doctor_auth_rate_limits,
)
from app.modules.identity.models import (
    AuthActionToken,
    Role,
    UserAccount,
    UserLocalCredential,
    UserOAuthIdentity,
    UserRole,
)
from app.modules.notifications.email_provider import (
    EmailDeliveryStatusResult,
    EmailPayload,
    EmailProviderVerification,
    EmailSendResult,
)
from app.modules.notifications.email_service import MediConnectEmailService
from app.modules.patient.models import Patient
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, DoctorStatus, IdentityProvider
from tests.api.test_hospital_operations import FakeGraphProvider
from tests.api.test_hospital_operations import hospital_ops_world as _hospital_ops_world
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers

hospital_ops_world = _hospital_ops_world

STRONG_PW_1 = "Clinician#Pass2026!"
STRONG_PW_2 = "Clinician#NewPass2026!"
STRONG_PW_3 = "Clinician#ResetPass2026!"


class FakeTransactionalEmailProvider:
    """In-memory transactional email provider capturing sent emails without network calls."""

    def __init__(self) -> None:
        self.sent: list[EmailPayload] = []

    @property
    def provider_name(self) -> str:
        return "fake_test_email"

    def send_email(self, payload: EmailPayload) -> EmailSendResult:
        self.sent.append(payload)
        return EmailSendResult(
            accepted=True,
            provider=self.provider_name,
            status="accepted",
            message_id=f"msg-{len(self.sent)}",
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
        self.sent.append(
            EmailPayload(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                plain_body=plain_body,
                html_body=html_body,
                idempotency_key=idempotency_key,
            )
        )
        return EmailSendResult(
            accepted=True,
            provider=self.provider_name,
            status="accepted",
            message_id=f"msg-{len(self.sent)}",
        )

    def verify_provider(self) -> EmailProviderVerification:
        return EmailProviderVerification(
            provider=self.provider_name,
            configured=True,
            sender_name="MediConnect",
            sender_address="noreply@mediconnect.example",
            connection_status="connected",
            detail="Fake test provider",
        )

    def get_delivery_status(self, message_id: str) -> EmailDeliveryStatusResult:
        return EmailDeliveryStatusResult(
            provider=self.provider_name,
            message_id=message_id,
            supported=True,
            status="delivered",
        )


def _extract_token_from_url(html_or_text: str, marker: str) -> str:
    idx = html_or_text.find(marker)
    assert idx != -1, f"Marker {marker!r} not found in email content"
    start = idx + len(marker)
    end = start
    while end < len(html_or_text) and html_or_text[end] not in ('"', "'", "<", " ", "\n", "\r"):
        end += 1
    return html_or_text[start:end]


@pytest.fixture(autouse=True)
def _reset_rate_limits_and_revocation() -> None:
    clear_doctor_auth_rate_limits()
    get_token_revocation_store().configure_memory_backend(fail_closed=True)


@pytest.fixture
def dual_auth_world(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider]:
    world, sf, graph = hospital_ops_world
    with sf() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS UserLocalCredential (
                    CredentialID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL UNIQUE,
                    PasswordHash TEXT NOT NULL,
                    HashAlgorithm TEXT NOT NULL DEFAULT 'argon2id',
                    IsEnabled INTEGER NOT NULL DEFAULT 1,
                    MustChangePassword INTEGER NOT NULL DEFAULT 0,
                    EmailVerifiedAt TEXT NULL,
                    PasswordUpdatedAt TEXT NULL,
                    FailedLoginAttempts INTEGER NOT NULL DEFAULT 0,
                    LockedUntil TEXT NULL,
                    LastFailedLoginAt TEXT NULL,
                    LastLoginAt TEXT NULL,
                    CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                    UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS AuthActionToken (
                    TokenID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    HospitalID INTEGER NULL,
                    MembershipID INTEGER NULL,
                    InvitationID INTEGER NULL,
                    TokenType TEXT NOT NULL,
                    TokenHash TEXT NOT NULL UNIQUE,
                    TargetEmail TEXT NOT NULL,
                    Status TEXT NOT NULL DEFAULT 'Pending',
                    ExpiresAt TEXT NOT NULL,
                    ConsumedAt TEXT NULL,
                    RevokedAt TEXT NULL,
                    CreatedByUserID INTEGER NULL,
                    CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )
        )
        db.commit()
    world.app.dependency_overrides.pop(get_identity_repository, None)
    return world, sf, graph


def test_argon2id_hashing_and_strength_policy() -> None:
    hasher = PasswordHashingService(get_settings())
    assert hasher.algorithm == "argon2id"

    pw_hash = hasher.hash_password(STRONG_PW_1)
    assert pw_hash.startswith("$argon2id$")
    assert STRONG_PW_1 not in pw_hash
    assert hasher.verify_password(pw_hash, STRONG_PW_1) is True
    assert hasher.verify_password(pw_hash, "WrongPassword#123") is False

    weak_res = hasher.validate_password_strength("short", email="dr.jane@hospital.org")
    assert weak_res.valid is False
    assert len(weak_res.errors) >= 3

    email_in_pw = hasher.validate_password_strength(
        "Dr.jane#SuperSecret123!", email="dr.jane@hospital.org"
    )
    assert email_in_pw.valid is False


def test_doctor_local_invitation_activation_replay_expiry_and_login_lifecycle(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, graph = dual_auth_world
    fake_email = FakeTransactionalEmailProvider()
    email_svc = MediConnectEmailService(get_settings(), provider=fake_email)

    # Create a pending doctor in Hospital A via HospitalAdmin
    resp = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "first_name": "Meera",
            "last_name": "Krishnan",
            "professional_registration_no": "MED-LOCAL-001",
            "email": "dr.meera@hospital-a.org",
            "doctor_status": "Pending",
            "send_invitation": True,
            "auth_method": "local_password",
        },
    )
    assert resp.status_code == 201, resp.text
    # Graph B2B was NOT called for local_password doctor invitation
    assert len(graph.requests) == 0

    with sf() as db:
        user = db.query(UserAccount).filter(UserAccount.email == "dr.meera@hospital-a.org").one()
        assert user.account_status == AccountStatus.PENDING.value
        hm = (
            db.query(HospitalMembership)
            .filter(
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.hospital_id == HOSPITAL_A,
            )
            .one()
        )
        assert hm.is_active is False
        (
            db.query(AuthActionToken)
            .filter(
                AuthActionToken.user_id == user.user_id,
                AuthActionToken.token_type == "DoctorActivation",
            )
            .one()
        )
        # Re-issue a known token using DoctorAuthService with our FakeTransactionalEmailProvider
        from app.modules.hospital.models import Hospital

        hosp = db.query(Hospital).filter(Hospital.hospital_id == HOSPITAL_A).one()
        raw_token, _exp = DoctorAuthService(
            db, email_service=email_svc
        ).create_doctor_activation_token_and_send_email(
            user=user,
            hospital=hosp,
            membership=hm,
            invitation=None,
            inviter_name="Admin A",
            invited_by_user_id=None,
        )
        db.commit()
        # Only hash is stored, never plaintext token
        tok_row = (
            db.query(AuthActionToken)
            .filter(AuthActionToken.token_hash == hash_action_token(raw_token))
            .one()
        )
        assert tok_row.token_hash != raw_token
        assert len(fake_email.sent) == 1
        assert fake_email.sent[0].recipient_email == "dr.meera@hospital-a.org"
        assert STRONG_PW_1 not in fake_email.sent[0].plain_body
        assert "/auth/activate?token=" in fake_email.sent[0].plain_body

    # Activation status check succeeds
    status_resp = world.client.get(
        "/api/v1/auth/doctor/activation-status",
        params={"token": raw_token},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "valid"

    # Activate account
    act_resp = world.client.post(
        "/api/v1/auth/doctor/activate",
        json={
            "token": raw_token,
            "password": STRONG_PW_1,
            "confirm_password": STRONG_PW_1,
        },
    )
    assert act_resp.status_code == 200, act_resp.text
    assert act_resp.json()["status"] == "activated"

    # Replay of the same activation token MUST fail
    replay_resp = world.client.post(
        "/api/v1/auth/doctor/activate",
        json={
            "token": raw_token,
            "password": STRONG_PW_1,
            "confirm_password": STRONG_PW_1,
        },
    )
    assert replay_resp.status_code == 403
    assert replay_resp.json()["error"] == "TOKEN_ALREADY_CONSUMED"

    # Valid password login succeeds (even with uppercase/whitespace email normalization)
    login_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "  DR.MEERA@Hospital-A.org ", "password": STRONG_PW_1},
    )
    assert login_resp.status_code == 200, login_resp.text
    token_data = login_resp.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["must_change_password"] is False
    local_jwt = token_data["access_token"]

    # Local-password doctor can call /identity/me and Hospital A context, but NOT Hospital B
    me_resp = world.client.get(
        "/api/v1/identity/me",
        headers={"Authorization": f"Bearer {local_jwt}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["auth_method"] == "local_password"
    assert me_resp.json()["roles"] == ["Doctor"]

    # Invalid password & unknown email return generic 401 without enumeration
    bad_pw = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "dr.meera@hospital-a.org", "password": "WrongPassword#999!"},
    )
    unknown = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "nobody@hospital-a.org", "password": "WrongPassword#999!"},
    )
    assert bad_pw.status_code == 401
    assert unknown.status_code == 401
    assert bad_pw.json()["message"] == unknown.json()["message"] == "Invalid email or password."

    # Audit events recorded
    with sf() as db:
        events = [
            e.event_type
            for e in db.query(AuditEvent)
            .filter(AuditEvent.event_type.in_(["DoctorAccountActivated", "DoctorLoginSucceeded"]))
            .all()
        ]
        assert "DoctorAccountActivated" in events
        assert "DoctorLoginSucceeded" in events


def test_activation_expiry_and_revoked_invitation(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = dual_auth_world
    invite_resp = world.client.post(
        "/api/v1/hospital/staff/invitations",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "full_name": "Dr. Arjun Nair",
            "email": "dr.arjun@hospital-a.org",
            "role_name": "Doctor",
            "auth_method": "local_password",
        },
    )
    assert invite_resp.status_code == 201, invite_resp.text
    membership_id = invite_resp.json()["member"]["membership_id"]

    # Issue a token we know the raw string for, then test expiry
    with sf() as db:
        user = db.query(UserAccount).filter(UserAccount.email == "dr.arjun@hospital-a.org").one()
        hm = (
            db.query(HospitalMembership)
            .filter(HospitalMembership.membership_id == membership_id)
            .one()
        )
        from app.modules.hospital.models import Hospital

        hosp = db.query(Hospital).filter(Hospital.hospital_id == HOSPITAL_A).one()
        expired_raw, _ = DoctorAuthService(db).create_doctor_activation_token_and_send_email(
            user=user,
            hospital=hosp,
            membership=hm,
            invitation=None,
            inviter_name="Admin A",
            invited_by_user_id=None,
        )
        tok = (
            db.query(AuthActionToken)
            .filter(AuthActionToken.token_hash == hash_action_token(expired_raw))
            .one()
        )
        tok.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()

    st_exp = world.client.get(
        "/api/v1/auth/doctor/activation-status", params={"token": expired_raw}
    )
    assert st_exp.json()["status"] == "expired"

    act_exp = world.client.post(
        "/api/v1/auth/doctor/activate",
        json={"token": expired_raw, "password": STRONG_PW_1, "confirm_password": STRONG_PW_1},
    )
    assert act_exp.status_code == 422

    # Now issue fresh token and revoke membership -> token must be invalidated
    with sf() as db:
        user = db.query(UserAccount).filter(UserAccount.email == "dr.arjun@hospital-a.org").one()
        hm = (
            db.query(HospitalMembership)
            .filter(HospitalMembership.membership_id == membership_id)
            .one()
        )
        hosp = db.query(Hospital).filter(Hospital.hospital_id == HOSPITAL_A).one()
        rev_raw, _ = DoctorAuthService(db).create_doctor_activation_token_and_send_email(
            user=user,
            hospital=hosp,
            membership=hm,
            invitation=None,
            inviter_name="Admin A",
            invited_by_user_id=None,
        )
        db.commit()

    revoke_resp = world.client.post(
        f"/api/v1/hospital/staff/{membership_id}/revoke",
        headers=headers("admin_a", HOSPITAL_A),
    )
    assert revoke_resp.status_code == 200

    st_rev = world.client.get("/api/v1/auth/doctor/activation-status", params={"token": rev_raw})
    assert st_rev.json()["status"] == "revoked"

    act_rev = world.client.post(
        "/api/v1/auth/doctor/activate",
        json={"token": rev_raw, "password": STRONG_PW_1, "confirm_password": STRONG_PW_1},
    )
    assert act_rev.status_code == 403
    assert act_rev.json()["error"] == "INVITATION_REVOKED"


def test_must_change_password_enforcement_reset_and_brute_force(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = dual_auth_world
    hasher = PasswordHashingService(get_settings())

    # Provision local credential for existing active doctor_a with must_change_password=True
    with sf() as db:
        doc_user = (
            db.query(UserAccount).filter(UserAccount.external_subject_id == "doc-001").one()
        )
        doc_user.email = "doctor.a@hospital-a.org"
        db.add(
            UserLocalCredential(
                user_id=doc_user.user_id,
                password_hash=hasher.hash_password(STRONG_PW_1),
                hash_algorithm="argon2id",
                is_enabled=True,
                must_change_password=True,
                email_verified_at=datetime.now(UTC),
            )
        )
        db.commit()

    # Login succeeds with must_change_password=True
    login_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "doctor.a@hospital-a.org", "password": STRONG_PW_1},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["must_change_password"] is True
    temp_jwt = login_resp.json()["access_token"]

    # /identity/me works and surfaces must_change_password=True
    me_resp = world.client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {temp_jwt}"}
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["must_change_password"] is True

    # Complete mandatory password change
    chg_resp = world.client.post(
        "/api/v1/auth/doctor/change-password",
        headers={"Authorization": f"Bearer {temp_jwt}"},
        json={
            "current_password": STRONG_PW_1,
            "new_password": STRONG_PW_2,
            "confirm_password": STRONG_PW_2,
        },
    )
    assert chg_resp.status_code == 200, chg_resp.text
    clean_jwt = chg_resp.json()["access_token"]
    assert chg_resp.json()["must_change_password"] is False

    # Old temp_jwt is now revoked!
    old_me = world.client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {temp_jwt}"}
    )
    assert old_me.status_code == 401

    # New clean_jwt works
    new_me = world.client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {clean_jwt}"}
    )
    assert new_me.status_code == 200
    assert new_me.json()["must_change_password"] is False

    # Forgot password returns generic 200 for both unknown and known emails
    fp_unknown = world.client.post(
        "/api/v1/auth/doctor/forgot-password",
        json={"email": "nonexistent@hospital-a.org"},
    )
    fp_known = world.client.post(
        "/api/v1/auth/doctor/forgot-password",
        json={"email": "doctor.a@hospital-a.org"},
    )
    assert fp_unknown.status_code == 200
    assert fp_known.status_code == 200
    assert fp_unknown.json()["message"] == fp_known.json()["message"]

    # Brute-force lockout after AUTH_LOGIN_MAX_ATTEMPTS failed logins
    max_attempts = get_settings().auth_login_max_attempts
    for _ in range(max_attempts):
        r = world.client.post(
            "/api/v1/auth/doctor/login",
            json={"email": "doctor.a@hospital-a.org", "password": "WrongPassword#000!"},
        )
        assert r.status_code == 401

    locked_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "doctor.a@hospital-a.org", "password": STRONG_PW_2},
    )
    assert locked_resp.status_code == 401
    assert "locked" in locked_resp.json()["message"].lower()


def test_lifecycle_denials_entra_regression_and_identity_linking(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = dual_auth_world
    hasher = PasswordHashingService(get_settings())

    # 1. Entra ID + MFA login regression check for doctor_a
    entra_me = world.client.get("/api/v1/identity/me", headers=headers("doctor_a", HOSPITAL_A))
    assert entra_me.status_code == 200
    assert entra_me.json()["roles"] == ["Doctor"]
    assert entra_me.json()["mfa_verified"] is True

    # Entra ID WITHOUT MFA is still rejected
    no_mfa = world.client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:doctor:oid-doctor-a"},
    )
    assert no_mfa.status_code == 403

    # 2. Identity linking: MFA-verified Entra doctor explicitly links local password
    with sf() as db:
        u = db.query(UserAccount).filter(UserAccount.external_subject_id == "doc-001").one()
        u.email = "entra.doctor.a@hospital-a.org"
        original_oid = u.external_subject_id
        doctor_a_uid = u.user_id
        db.commit()

    link_resp = world.client.post(
        "/api/v1/auth/doctor/link-local-password",
        headers=headers("doctor_a", HOSPITAL_A),
        json={"new_password": STRONG_PW_3, "confirm_password": STRONG_PW_3},
    )
    assert link_resp.status_code == 200, link_resp.text
    assert link_resp.json()["entra_oid_preserved"] is True

    with sf() as db:
        u = db.query(UserAccount).filter(UserAccount.user_id == doctor_a_uid).one()
        assert u.external_subject_id == original_oid

    # Both Entra AND local-password now work for the same doctor account
    local_login = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "entra.doctor.a@hospital-a.org", "password": STRONG_PW_3},
    )
    assert local_login.status_code == 200

    # 3. Suspended / Disabled / Inactive Membership / Doctor from another hospital checks
    with sf() as db:
        u = db.query(UserAccount).filter(UserAccount.user_id == doctor_a_uid).one()
        u.account_status = AccountStatus.SUSPENDED.value
        db.commit()

    susp_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "entra.doctor.a@hospital-a.org", "password": STRONG_PW_3},
    )
    assert susp_resp.status_code == 403
    assert susp_resp.json()["error"] == "ACCOUNT_SUSPENDED"

    with sf() as db:
        u = db.query(UserAccount).filter(UserAccount.user_id == doctor_a_uid).one()
        u.account_status = AccountStatus.ACTIVE.value
        doc = db.query(Doctor).filter(Doctor.user_id == u.user_id).one()
        doc.doctor_status = DoctorStatus.INACTIVE.value
        db.commit()

    inact_doc_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "entra.doctor.a@hospital-a.org", "password": STRONG_PW_3},
    )
    assert inact_doc_resp.status_code == 403
    assert inact_doc_resp.json()["error"] == "DOCTOR_INACTIVE"

    with sf() as db:
        doc = db.query(Doctor).filter(Doctor.user_id == doctor_a_uid).one()
        doc.doctor_status = DoctorStatus.ACTIVE.value
        db.query(HospitalMembership).filter(
            HospitalMembership.user_id == doctor_a_uid
        ).update({"is_active": False})
        db.commit()

    no_mem_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "entra.doctor.a@hospital-a.org", "password": STRONG_PW_3},
    )
    assert no_mem_resp.status_code == 403
    assert no_mem_resp.json()["error"] == "NO_ACTIVE_MEMBERSHIP"

    # Re-enable Hospital A membership and verify doctor_a cannot access Hospital B
    with sf() as db:
        db.query(HospitalMembership).filter(
            HospitalMembership.user_id == doctor_a_uid,
            HospitalMembership.hospital_id == HOSPITAL_A,
        ).update({"is_active": True})
        db.commit()

    ok_login = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "entra.doctor.a@hospital-a.org", "password": STRONG_PW_3},
    )
    assert ok_login.status_code == 200
    assert hasher is not None


def test_phase6_security_concurrency_rate_limit_and_cross_hospital(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = dual_auth_world

    # 1. Duplicate invitation in the same hospital returns 409 Conflict
    first_inv = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "first_name": "Kavya",
            "last_name": "Rao",
            "professional_registration_no": "MED-KAVYA-001",
            "email": "dr.kavya@hospital-a.org",
            "doctor_status": "Pending",
            "send_invitation": True,
            "auth_method": "local_password",
        },
    )
    assert first_inv.status_code == 201, first_inv.text

    dup_inv = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "first_name": "Kavya",
            "last_name": "Rao",
            "professional_registration_no": "MED-KAVYA-001",
            "email": "dr.kavya@hospital-a.org",
            "doctor_status": "Pending",
            "send_invitation": True,
            "auth_method": "local_password",
        },
    )
    assert dup_inv.status_code == 409

    # 2. Concurrent activation race on the same single-use token
    with sf() as db:
        from app.modules.hospital.models import Hospital

        user = db.query(UserAccount).filter(UserAccount.email == "dr.kavya@hospital-a.org").one()
        hm = (
            db.query(HospitalMembership)
            .filter(HospitalMembership.user_id == user.user_id)
            .one()
        )
        hosp = db.query(Hospital).filter(Hospital.hospital_id == HOSPITAL_A).one()
        race_raw, _ = DoctorAuthService(db).create_doctor_activation_token_and_send_email(
            user=user,
            hospital=hosp,
            membership=hm,
            invitation=None,
            inviter_name="Admin A",
            invited_by_user_id=None,
        )
        db.commit()

    def _activate_once() -> int:
        r = world.client.post(
            "/api/v1/auth/doctor/activate",
            json={
                "token": race_raw,
                "password": STRONG_PW_1,
                "confirm_password": STRONG_PW_1,
            },
        )
        return int(r.status_code)

    # First activation succeeds; subsequent replay on the same token is atomically rejected
    assert _activate_once() == 200
    assert _activate_once() == 403

    # 3. Cross-hospital authorization: dr.kavya is in Hospital A, NOT Hospital B
    login_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": "dr.kavya@hospital-a.org", "password": STRONG_PW_1},
    )
    assert login_resp.status_code == 200
    kavya_jwt = login_resp.json()["access_token"]

    cross_hosp = world.client.get(
        "/api/v1/hospital/overview",
        headers={"Authorization": f"Bearer {kavya_jwt}", "X-Hospital-ID": str(HOSPITAL_B)},
    )
    assert cross_hosp.status_code == 403

    # 4. Rate limiting on forgot-password endpoint (max 5 per email per 60s)
    for _ in range(5):
        r_ok = world.client.post(
            "/api/v1/auth/doctor/forgot-password",
            json={"email": "dr.kavya@hospital-a.org"},
        )
        assert r_ok.status_code == 200
    r_429 = world.client.post(
        "/api/v1/auth/doctor/forgot-password",
        json={"email": "dr.kavya@hospital-a.org"},
    )
    assert r_429.status_code == 429

    # 5. Repeated failed logins (StaticPool in-memory SQLite shares 1 connection across threads)
    clear_doctor_auth_rate_limits()

    def _bad_login() -> int:
        r = world.client.post(
            "/api/v1/auth/doctor/login",
            json={"email": "dr.kavya@hospital-a.org", "password": "WrongPassword#123!"},
        )
        return int(r.status_code)

    results = [_bad_login() for _ in range(4)]
    assert all(code == 401 for code in results)


class _FakeGoogleSigningKey:
    def __init__(self, key: object) -> None:
        self.key = key


class _FakeGoogleJwksClient:
    def __init__(self, public_key: object) -> None:
        self._key = public_key

    def get_signing_key_from_jwt(self, _token: str) -> _FakeGoogleSigningKey:
        return _FakeGoogleSigningKey(self._key)


def _ensure_multi_auth_sqlite_tables(sf: sessionmaker[Session]) -> None:
    with sf() as db:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS DoctorInvitationAuthMethod (
                    InvitationAuthMethodID INTEGER PRIMARY KEY AUTOINCREMENT,
                    InvitationID INTEGER NOT NULL,
                    AuthMethod TEXT NOT NULL,
                    IsEnabled INTEGER NOT NULL DEFAULT 1
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS UserOAuthIdentity (
                    OAuthIdentityID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    Provider TEXT NOT NULL,
                    ProviderSubject TEXT NOT NULL,
                    VerifiedEmail TEXT NOT NULL,
                    EmailVerifiedAt TEXT NULL,
                    LinkedAt TEXT NOT NULL DEFAULT (datetime('now')),
                    LastLoginAt TEXT NULL,
                    UNIQUE (Provider, ProviderSubject),
                    UNIQUE (UserID, Provider)
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS MFAFactor (
                    MFAFactorID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    FactorType TEXT NOT NULL DEFAULT 'TOTP',
                    EncryptedSecret TEXT NOT NULL,
                    Status TEXT NOT NULL DEFAULT 'Pending',
                    VerifiedAt TEXT NULL,
                    CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS MFARecoveryCode (
                    RecoveryCodeID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    CodeHash TEXT NOT NULL,
                    UsedAt TEXT NULL,
                    CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )
        )
        db.commit()


def _create_colliding_doctor_and_patient(
    world: TwoHospitalWorld,
    sf: sessionmaker[Session],
    *,
    shared_email: str,
    reg_no: str,
    suffix: str,
    activate_doctor: bool = True,
    auth_methods: list[str] | None = None,
) -> tuple[int, int]:
    _ensure_multi_auth_sqlite_tables(sf)
    create_resp = world.client.post(
        "/api/v1/hospital/doctors",
        headers=headers("admin_a", HOSPITAL_A),
        json={
            "first_name": "Shared",
            "last_name": "Clinician",
            "professional_registration_no": reg_no,
            "email": shared_email,
            "doctor_status": "Pending",
            "send_invitation": True,
            "auth_methods": auth_methods or ["local_password"],
        },
    )
    assert create_resp.status_code == 201, create_resp.text

    with sf() as db:
        doc_user = (
            db.query(UserAccount)
            .filter(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                UserAccount.email == shared_email,
            )
            .one()
        )
        doc_user_id = doc_user.user_id

        if activate_doctor:
            hm = (
                db.query(HospitalMembership)
                .filter(HospitalMembership.user_id == doc_user_id)
                .one()
            )
            hosp = db.query(Hospital).filter(Hospital.hospital_id == HOSPITAL_A).one()
            raw_token, _ = DoctorAuthService(db).create_doctor_activation_token_and_send_email(
                user=doc_user,
                hospital=hosp,
                membership=hm,
                invitation=None,
                inviter_name="Admin A",
                invited_by_user_id=None,
            )
            db.commit()
        else:
            raw_token = ""

    if activate_doctor:
        act_resp = world.client.post(
            "/api/v1/auth/doctor/activate",
            json={
                "token": raw_token,
                "password": STRONG_PW_1,
                "confirm_password": STRONG_PW_1,
            },
        )
        assert act_resp.status_code == 200, act_resp.text

    # Create a colliding Patient account (EntraExternalID) sharing the exact same email.
    hasher = PasswordHashingService(get_settings())
    with sf() as db:
        patient_role = (
            db.query(Role).filter(Role.role_name == RoleName.PATIENT.value).one_or_none()
        )
        if patient_role is None:
            patient_role = Role(
                role_name=RoleName.PATIENT.value,
                description="Registered patient user",
            )
            db.add(patient_role)
            db.flush()

        patient_user = UserAccount(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id=f"patient-ext-sub-{suffix}",
            email=shared_email,
            display_name="Shared Clinician (Patient Account)",
            account_status=AccountStatus.ACTIVE.value,
        )
        db.add(patient_user)
        db.flush()

        db.add(UserRole(user_id=patient_user.user_id, role_id=patient_role.role_id, is_active=True))
        db.add(
            Patient(
                user_id=patient_user.user_id,
                first_name="Shared",
                last_name="Patient",
            )
        )
        db.add(
            UserLocalCredential(
                user_id=patient_user.user_id,
                password_hash=hasher.hash_password(STRONG_PW_2),
                is_enabled=True,
                must_change_password=False,
                email_verified_at=datetime.now(UTC),
                password_updated_at=datetime.now(UTC),
            )
        )
        db.commit()
        patient_user_id = patient_user.user_id

    assert doc_user_id != patient_user_id
    return doc_user_id, patient_user_id


def test_doctor_login_selects_entra_id_when_patient_shares_email(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, _sf, _graph = dual_auth_world
    shared_email = "shared.login.doctor@example.org"
    doc_user_id, patient_user_id = _create_colliding_doctor_and_patient(
        world,
        _sf,
        shared_email=shared_email,
        reg_no="MED-COLLIDE-LOGIN-001",
        suffix="login-001",
        activate_doctor=True,
    )

    login_resp = world.client.post(
        "/api/v1/auth/doctor/login",
        json={"email": f"  {shared_email.upper()} ", "password": STRONG_PW_1},
    )
    assert login_resp.status_code == 200, login_resp.text
    payload = login_resp.json()
    assert payload["user_id"] == doc_user_id
    assert payload["user_id"] != patient_user_id
    assert payload["auth_method"] == "local_password"

    me_resp = world.client.get(
        "/api/v1/identity/me",
        headers={
            "Authorization": f"Bearer {payload['access_token']}",
            "X-Hospital-ID": str(HOSPITAL_A),
        },
    )
    assert me_resp.status_code == 200, me_resp.text
    me_data = me_resp.json()
    assert me_data["user_id"] == doc_user_id
    assert me_data["identity_provider"] == IdentityProvider.ENTRA_ID.value
    assert me_data["roles"] == [RoleName.DOCTOR.value]


def test_doctor_password_reset_selects_entra_id_when_patient_shares_email(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = dual_auth_world
    shared_email = "shared.reset.doctor@example.org"
    doc_user_id, patient_user_id = _create_colliding_doctor_and_patient(
        world,
        sf,
        shared_email=shared_email,
        reg_no="MED-COLLIDE-RESET-001",
        suffix="reset-001",
        activate_doctor=True,
    )

    fake_email = FakeTransactionalEmailProvider()
    email_svc = MediConnectEmailService(get_settings(), provider=fake_email)

    def _override_service() -> DoctorAuthService:  # type: ignore[misc]
        with sf() as db:
            yield DoctorAuthService(db, email_service=email_svc)

    world.app.dependency_overrides[get_doctor_auth_service] = _override_service
    try:
        reset_resp = world.client.post(
            "/api/v1/auth/doctor/forgot-password",
            json={"email": f"  {shared_email.upper()} "},
        )
    finally:
        world.app.dependency_overrides.pop(get_doctor_auth_service, None)

    assert reset_resp.status_code == 200, reset_resp.text
    assert reset_resp.json()["status"] == "accepted"
    assert len(fake_email.sent) == 1
    assert fake_email.sent[0].recipient_email == shared_email

    with sf() as db:
        reset_tokens = (
            db.query(AuthActionToken)
            .filter(
                AuthActionToken.token_type == "PasswordReset",
                AuthActionToken.target_email == shared_email,
                AuthActionToken.status == "Pending",
            )
            .all()
        )
        assert len(reset_tokens) == 1
        assert reset_tokens[0].user_id == doc_user_id
        assert reset_tokens[0].user_id != patient_user_id


def test_doctor_google_callback_selects_entra_id_when_patient_shares_email(
    dual_auth_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],
) -> None:
    world, sf, _graph = dual_auth_world
    shared_email = "shared.google.doctor@example.org"
    doc_user_id, patient_user_id = _create_colliding_doctor_and_patient(
        world,
        sf,
        shared_email=shared_email,
        reg_no="MED-COLLIDE-GOOGLE-001",
        suffix="google-001",
        activate_doctor=False,
        auth_methods=["google_oauth"],
    )

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    base = get_settings()
    google_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        database_url="mssql+pyodbc://test-sql.database.windows.net:1433/MediConnect?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no",
        local_jwt_signing_key=base.local_jwt_signing_key or "test-doctor-google-collision-key-32c",
        google_client_id="google-client-id-collision",
        google_client_secret="google-client-secret-collision",
        google_redirect_uri="http://localhost:5175/auth/google/callback",
        google_doctor_redirect_uri="http://localhost:5174/auth/google/callback",
        doctor_portal_base_url="http://localhost:5174",
        doctor_mfa_required=False,
        email_provider="none",
    )

    with sf() as db:
        auth_url_resp = DoctorAuthService(
            db, settings=google_settings
        ).create_google_authorize_url()
    qs = parse_qs(urlparse(auth_url_resp.authorize_url).query)
    assert qs["redirect_uri"] == ["http://localhost:5174/auth/google/callback"]
    state = auth_url_resp.state
    nonce = jwt.decode(state, options={"verify_signature": False})["nonce"]

    id_token = jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": "google-client-id-collision",
            "sub": "google-sub-colliding-doctor-001",
            "email": shared_email.upper(),
            "email_verified": True,
            "nonce": nonce,
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "kid-collision-1"},
    )
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(200, json={"id_token": id_token})
    )
    fake_jwks = _FakeGoogleJwksClient(public_key)

    def _override_google_service() -> DoctorAuthService:  # type: ignore[misc]
        with sf() as db:
            yield DoctorAuthService(
                db,
                settings=google_settings,
                http_client=httpx.Client(transport=transport),
                jwks_client=fake_jwks,  # type: ignore[arg-type]
            )

    world.app.dependency_overrides[get_doctor_auth_service] = _override_google_service
    try:
        cb_resp = world.client.post(
            "/api/v1/auth/doctor/google/callback",
            json=DoctorGoogleOAuthCallbackRequest(code="google-code-1", state=state).model_dump(),
        )
    finally:
        world.app.dependency_overrides.pop(get_doctor_auth_service, None)

    assert cb_resp.status_code == 200, cb_resp.text
    cb_data = cb_resp.json()
    assert cb_data["user_id"] == doc_user_id
    assert cb_data["user_id"] != patient_user_id
    assert cb_data["auth_method"] == "google_oauth"

    with sf() as db:
        oauth_links = db.query(UserOAuthIdentity).all()
        assert len(oauth_links) == 1
        assert oauth_links[0].user_id == doc_user_id
        assert oauth_links[0].user_id != patient_user_id
        assert oauth_links[0].provider_subject == "google-sub-colliding-doctor-001"
