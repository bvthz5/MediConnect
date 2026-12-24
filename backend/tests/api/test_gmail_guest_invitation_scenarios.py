"""Tests for Microsoft Entra B2B Gmail guest invitation redemption, MFA, and login scenarios.

Covers all 17 requested scenarios using mocked Microsoft Graph B2B responses,
deterministic JWT/Entra claims, and an isolated disposable SQLite database.
Never touches MediConnectDev or sends real emails.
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
from app.core.dependencies import get_token_verifier
from app.core.security import AuthenticatedUser, _has_mfa_claim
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
from app.modules.platform.router import (
    get_directory_provider,
    get_invitation_provider,
    get_platform_service,
)
from app.modules.platform.service import PlatformRepository, PlatformService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider


class FakeGraphProvider:
    """In-memory Microsoft Graph B2B stub for Gmail/MSA/Entra guest invitations."""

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


class StubTokenVerifier:
    """Deterministic verifier mapping bearer tokens to controlled Entra claims."""

    def __init__(self, tokens: dict[str, AuthenticatedUser | Exception]) -> None:
        self._tokens = tokens

    async def verify_bearer_token(self, token: str) -> AuthenticatedUser:
        entry = self._tokens.get(token)
        if entry is None:
            from app.core.exceptions import AuthenticationError

            raise AuthenticationError("Invalid or unrecognized bearer token.")
        if isinstance(entry, Exception):
            raise entry
        return entry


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
                    RoleName VARCHAR(30) NOT NULL UNIQUE,
                    Description VARCHAR(200) NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE UserAccount (
                    UserID INTEGER PRIMARY KEY AUTOINCREMENT,
                    ExternalSubjectID VARCHAR(200) NOT NULL,
                    IdentityProvider VARCHAR(40) NOT NULL,
                    Email VARCHAR(150) NULL,
                    DisplayName VARCHAR(150) NOT NULL,
                    AccountStatus VARCHAR(20) NOT NULL DEFAULT 'Active',
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (IdentityProvider, ExternalSubjectID)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE UserRole (
                    UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    RoleID INTEGER NOT NULL,
                    IsActive BOOLEAN NOT NULL DEFAULT 1,
                    AssignedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (UserID, RoleID)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE HospitalMembership (
                    MembershipID INTEGER PRIMARY KEY AUTOINCREMENT,
                    UserID INTEGER NOT NULL,
                    HospitalID INTEGER NOT NULL,
                    RoleID INTEGER NOT NULL,
                    IsActive BOOLEAN NOT NULL DEFAULT 1,
                    CreatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (UserID, HospitalID, RoleID)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE HospitalAdminInvitation (
                    InvitationID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL,
                    UserID INTEGER NOT NULL,
                    MembershipID INTEGER NOT NULL,
                    InvitedEmail VARCHAR(150) NOT NULL,
                    DisplayName VARCHAR(150) NOT NULL,
                    InvitationStatus VARCHAR(20) NOT NULL DEFAULT 'Pending',
                    DeliveryStatus VARCHAR(40) NOT NULL DEFAULT 'not_sent',
                    DeliveryDetail VARCHAR(500) NULL,
                    GraphInvitationID VARCHAR(100) NULL,
                    GraphRequestID VARCHAR(120) NULL,
                    GraphCorrelationID VARCHAR(120) NULL,
                    GraphErrorCode VARCHAR(120) NULL,
                    InviteRedeemUrlProtected VARCHAR(2000) NULL,
                    EmailDeliveryStatus VARCHAR(40) NULL,
                    EmailProvider VARCHAR(40) NULL,
                    EmailProviderMessageID VARCHAR(200) NULL,
                    EmailDeliveryDetail VARCHAR(500) NULL,
                    EmailLastAttemptAt DATETIME NULL,
                    InvitedUserEntraOID VARCHAR(200) NULL,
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
                    HospitalID INTEGER NULL,
                    ActorUserID INTEGER NULL,
                    CorrelationID VARCHAR(100) NULL,
                    EventType VARCHAR(80) NOT NULL,
                    EntityName VARCHAR(128) NOT NULL,
                    EntityID VARCHAR(80) NULL,
                    EventSummary VARCHAR(500) NOT NULL,
                    OccurredAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE HospitalConfiguration (
                    ConfigID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL,
                    ConfigKey VARCHAR(100) NOT NULL,
                    ConfigValue VARCHAR(500) NULL,
                    Description VARCHAR(300) NULL,
                    UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@pytest.fixture()
def gmail_ctx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[dict[str, Any], None, None]:
    monkeypatch.setenv(
        "MEDICONNECT_INVITATION_REDIRECT_URL",
        "https://admin.mediconnect.test/onboarding/invitation",
    )
    get_settings.cache_clear()
    session_factory = _init_disposable_db(tmp_path / "gmail_guest_qa.db")
    with session_factory() as db:
        db.add_all(
            [
                Role(role_name=RoleName.SUPER_ADMIN.value),
                Role(role_name=RoleName.HOSPITAL_ADMIN.value),
                Role(role_name=RoleName.DOCTOR.value),
                Role(role_name=RoleName.PATIENT.value),
            ]
        )
        db.flush()
        h1 = Hospital(
            hospital_code="MC_ALPHA",
            hospital_name="Alpha Medical Centre",
            registration_number="REG-ALPHA-1",
            hospital_status="Active",
        )
        h2 = Hospital(
            hospital_code="MC_BETA",
            hospital_name="Beta Medical Centre",
            registration_number="REG-BETA-2",
            hospital_status="Active",
        )
        h3 = Hospital(
            hospital_code="MC_GAMMA",
            hospital_name="Gamma Medical Centre",
            registration_number="REG-GAMMA-3",
            hospital_status="Active",
        )
        db.add_all([h1, h2, h3])
        db.flush()
        super_admin = UserAccount(
            external_subject_id="oid-superadmin-1",
            identity_provider=IdentityProvider.ENTRA_ID.value,
            email="superadmin@mediconnect.test",
            display_name="Platform SuperAdmin",
            account_status="Active",
        )
        db.add(super_admin)
        db.flush()
        sa_role = db.execute(
            select(Role).where(Role.role_name == RoleName.SUPER_ADMIN.value)
        ).scalar_one()
        db.add(UserRole(user_id=super_admin.user_id, role_id=sa_role.role_id, is_active=True))
        db.commit()

    graph = FakeGraphProvider()
    tokens: dict[str, AuthenticatedUser | Exception] = {
        "tok-superadmin": AuthenticatedUser(
            subject_id="oid-superadmin-1",
            identity_provider=IdentityProvider.ENTRA_ID,
            roles=frozenset({RoleName.SUPER_ADMIN}),
            email="superadmin@mediconnect.test",
            display_name="Platform SuperAdmin",
            mfa_verified=True,
            raw_claims={"amr": ["pwd", "mfa"]},
        )
    }

    settings = Settings(
        environment="local",
        auth_mode="entra",
        db_auto_create=False,
        db_auto_migrate=False,
        db_auto_seed=False,
        entra_staff_tenant_id="0fce2308-ea37-48d6-9489-e2f6db9686ca",
        entra_staff_audience="api://4103395f-96a3-4b31-98ba-3af1b69ddfc8",
        token_revocation_backend="memory",
        mediconnect_invitation_redirect_url="https://admin.mediconnect.test/onboarding/invitation",
    )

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

    def _override_platform_service() -> Generator[PlatformService, None, None]:
        db = session_factory()
        try:
            yield PlatformService(
                PlatformRepository(db),
                invitation_provider=graph,
                directory_provider=DisabledEntraDirectoryProvider(),
            )
        finally:
            db.close()

    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_identity_repository] = _override_repo
    app.dependency_overrides[get_invitation_provider] = lambda: graph
    app.dependency_overrides[get_directory_provider] = lambda: DisabledEntraDirectoryProvider()
    app.dependency_overrides[get_platform_service] = _override_platform_service
    app.dependency_overrides[get_token_verifier] = lambda: StubTokenVerifier(tokens)

    monkeypatch.setattr("app.main.initialize_database_on_startup", lambda _cfg: None)
    get_token_revocation_store().clear()
    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": session_factory,
            "graph": graph,
            "tokens": tokens,
        }
    get_settings.cache_clear()


def _invite_admin(
    client: TestClient,
    sf: sessionmaker[Session],
    *,
    hospital_id: int,
    email: str,
    display_name: str,
) -> dict[str, int]:
    resp = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers={"Authorization": "Bearer tok-superadmin"},
        json={
            "hospital_id": hospital_id,
            "email": email,
            "full_name": display_name,
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert resp.status_code == 201, resp.text
    membership_id = int(resp.json()["membership"]["membership_id"])
    with sf() as db:
        inv_id = db.execute(
            select(HospitalAdminInvitation.invitation_id)
            .where(HospitalAdminInvitation.membership_id == membership_id)
            .order_by(HospitalAdminInvitation.invitation_id.desc())
        ).scalar_one()
    return {"membership_id": membership_id, "invitation_id": int(inv_id)}


def test_scenarios_1_to_3_and_11_gmail_otp_msa_and_work_account(
    gmail_ctx: dict[str, Any],
) -> None:
    """Scenarios 1, 2, 3, 11: Gmail OTP, Gmail MSA, Work Entra account with MFA completed."""
    client: TestClient = gmail_ctx["client"]
    graph: FakeGraphProvider = gmail_ctx["graph"]
    tokens: dict[str, AuthenticatedUser | Exception] = gmail_ctx["tokens"]
    sf: sessionmaker[Session] = gmail_ctx["session_factory"]

    # 1. Gmail guest without Microsoft account -> Email OTP + MFA
    graph.oid_by_email["guest.otp@gmail.com"] = "oid-gmail-otp-1"
    inv1 = _invite_admin(
        client, sf, hospital_id=1, email="guest.otp@gmail.com", display_name="Gmail OTP Admin"
    )
    assert graph.requests[-1].redirect_url == "https://admin.mediconnect.test/onboarding/invitation"
    assert _has_mfa_claim({"amr": ["otp", "mfa"]}) is True

    tokens["tok-gmail-otp-mfa"] = AuthenticatedUser(
        subject_id="oid-gmail-otp-1",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="guest.otp@gmail.com",
        display_name="Gmail OTP Admin",
        mfa_verified=_has_mfa_claim({"amr": ["otp", "mfa"]}),
        raw_claims={"preferred_username": "guest.otp_gmail.com#EXT#@tenant.onmicrosoft.com"},
    )
    r1 = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-gmail-otp-mfa"},
        json={"invitation_id": inv1["invitation_id"]},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["roles"] == ["HospitalAdmin"]
    assert r1.json()["hospital_id"] == 1

    # 2. Gmail guest with existing personal Microsoft account (MSA) + MFA
    graph.oid_by_email["guest.msa@gmail.com"] = "oid-gmail-msa-2"
    inv2 = _invite_admin(
        client, sf, hospital_id=1, email="guest.msa@gmail.com", display_name="Gmail MSA Admin"
    )
    tokens["tok-gmail-msa-mfa"] = AuthenticatedUser(
        subject_id="oid-gmail-msa-2",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="guest.msa@gmail.com",
        display_name="Gmail MSA Admin",
        mfa_verified=True,
        raw_claims={"amr": ["pwd", "mfa"]},
    )
    r2 = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-gmail-msa-mfa"},
        json={"invitation_id": inv2["invitation_id"]},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["roles"] == ["HospitalAdmin"]

    # 3. Work or school Entra account + MFA
    graph.oid_by_email["admin@partnerhospital.org"] = "oid-work-3"
    inv3 = _invite_admin(
        client,
        sf,
        hospital_id=2,
        email="admin@partnerhospital.org",
        display_name="Partner Entra Admin",
    )
    tokens["tok-work-mfa"] = AuthenticatedUser(
        subject_id="oid-work-3",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="admin@partnerhospital.org",
        display_name="Partner Entra Admin",
        mfa_verified=True,
        raw_claims={"amr": ["mfa"]},
    )
    r3 = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-work-mfa"},
        json={"invitation_id": inv3["invitation_id"]},
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["hospital_id"] == 2

    with sf() as db:
        events = db.execute(
            select(AuditEvent.event_type).where(
                AuditEvent.event_type == "HospitalAdminInvitationAccepted"
            )
        ).scalars().all()
        assert len(events) == 3


def test_scenarios_5_and_6_expired_or_invalid_otp_rejected(gmail_ctx: dict[str, Any]) -> None:
    """Scenarios 5 & 6: Expired or invalid OTP prevents valid Entra session -> HTTP 401."""
    client: TestClient = gmail_ctx["client"]
    from app.core.exceptions import AuthenticationError

    gmail_ctx["tokens"]["tok-expired-otp"] = AuthenticationError(
        "Expired OTP / session token."
    )
    r_exp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-expired-otp"},
        json={},
    )
    assert r_exp.status_code == 401

    r_inv = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer invalid-otp-token"},
        json={},
    )
    assert r_inv.status_code == 401


def test_scenario_10_mfa_not_completed_blocks_redemption_and_login(
    gmail_ctx: dict[str, Any],
) -> None:
    """Scenario 10: Single-factor Email OTP (`amr: ["otp"]` without `mfa`) is denied (403)."""
    client: TestClient = gmail_ctx["client"]
    graph: FakeGraphProvider = gmail_ctx["graph"]
    tokens: dict[str, AuthenticatedUser | Exception] = gmail_ctx["tokens"]
    sf: sessionmaker[Session] = gmail_ctx["session_factory"]

    graph.oid_by_email["nomfa@gmail.com"] = "oid-nomfa-10"
    inv = _invite_admin(
        client, sf, hospital_id=1, email="nomfa@gmail.com", display_name="No MFA Admin"
    )

    assert _has_mfa_claim({"amr": ["otp"]}) is False
    tokens["tok-otp-no-mfa"] = AuthenticatedUser(
        subject_id="oid-nomfa-10",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="nomfa@gmail.com",
        display_name="No MFA Admin",
        mfa_verified=_has_mfa_claim({"amr": ["otp"]}),
        raw_claims={"amr": ["otp"]},
    )

    r = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-otp-no-mfa"},
        json={"invitation_id": inv["invitation_id"]},
    )
    assert r.status_code == 403
    assert "Multi-factor authentication" in r.json()["message"]

    with sf() as db:
        m = db.execute(
            select(HospitalMembership).where(
                HospitalMembership.membership_id == inv["membership_id"]
            )
        ).scalar_one()
        assert m.is_active is False


def test_scenarios_4_7_8_9_16_17_invitation_security_and_idempotency(
    gmail_ctx: dict[str, Any],
) -> None:
    """Scenarios 4, 7, 8, 9, 16, 17: Wrong email, expired, revoked, already redeemed, mismatch."""
    client: TestClient = gmail_ctx["client"]
    graph: FakeGraphProvider = gmail_ctx["graph"]
    tokens: dict[str, AuthenticatedUser | Exception] = gmail_ctx["tokens"]
    sf: sessionmaker[Session] = gmail_ctx["session_factory"]

    # 4 & 17: Wrong email / identity mismatch
    graph.oid_by_email["target@gmail.com"] = "oid-target-1"
    inv = _invite_admin(
        client, sf, hospital_id=1, email="target@gmail.com", display_name="Target Admin"
    )

    tokens["tok-wrong-oid"] = AuthenticatedUser(
        subject_id="oid-attacker-999",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="target@gmail.com",  # Same email, wrong OID!
        display_name="Attacker",
        mfa_verified=True,
    )
    r_oid_mismatch = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-wrong-oid"},
        json={"invitation_id": inv["invitation_id"]},
    )
    assert r_oid_mismatch.status_code == 403

    tokens["tok-wrong-email"] = AuthenticatedUser(
        subject_id="oid-target-1",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="changed-email@gmail.com",
        display_name="Changed Email",
        mfa_verified=True,
    )
    r_email_mismatch = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-wrong-email"},
        json={"invitation_id": inv["invitation_id"]},
    )
    assert r_email_mismatch.status_code == 403

    # 9 & 16: Redeem validly, then repeat redemption idempotently
    tokens["tok-target-ok"] = AuthenticatedUser(
        subject_id="oid-target-1",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="target@gmail.com",
        display_name="Target Admin",
        mfa_verified=True,
    )
    r_ok1 = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-target-ok"},
        json={"invitation_id": inv["invitation_id"]},
    )
    assert r_ok1.status_code == 200
    assert r_ok1.json()["already_accepted"] is False

    r_ok2 = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-target-ok"},
        json={"invitation_id": inv["invitation_id"]},
    )
    assert r_ok2.status_code == 200
    assert r_ok2.json()["already_accepted"] is True

    # 7: Expired invitation
    graph.oid_by_email["expired@gmail.com"] = "oid-expired-7"
    inv_exp = _invite_admin(
        client, sf, hospital_id=1, email="expired@gmail.com", display_name="Expired"
    )
    with sf() as db:
        row = db.execute(
            select(HospitalAdminInvitation).where(
                HospitalAdminInvitation.invitation_id == inv_exp["invitation_id"]
            )
        ).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()

    tokens["tok-expired"] = AuthenticatedUser(
        subject_id="oid-expired-7",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="expired@gmail.com",
        display_name="Expired",
        mfa_verified=True,
    )
    r_exp = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-expired"},
        json={"invitation_id": inv_exp["invitation_id"]},
    )
    assert r_exp.status_code == 403

    # 8: Revoked invitation
    graph.oid_by_email["revoked@gmail.com"] = "oid-revoked-8"
    inv_rev = _invite_admin(
        client, sf, hospital_id=1, email="revoked@gmail.com", display_name="Revoked"
    )
    r_revoke = client.post(
        f"/api/v1/platform/hospital-admins/memberships/{inv_rev['membership_id']}/revoke",
        headers={"Authorization": "Bearer tok-superadmin"},
    )
    assert r_revoke.status_code == 200
    tokens["tok-revoked"] = AuthenticatedUser(
        subject_id="oid-revoked-8",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="revoked@gmail.com",
        display_name="Revoked",
        mfa_verified=True,
    )
    r_rev_accept = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": "Bearer tok-revoked"},
        json={"invitation_id": inv_rev["invitation_id"]},
    )
    assert r_rev_accept.status_code == 403

    with sf() as db:
        u_count = db.execute(
            select(func.count(UserAccount.user_id)).where(
                UserAccount.email == "target@gmail.com"
            )
        ).scalar_one()
        assert u_count == 1
        mismatch_events = db.execute(
            select(AuditEvent.event_type).where(
                AuditEvent.event_type.in_(
                    [
                        "HospitalAdminInvitationIdentityMismatch",
                        "HospitalAdminInvitationEmailMismatch",
                    ]
                )
            )
        ).scalars().all()
        assert len(mismatch_events) >= 2


def test_scenarios_12_13_14_15_multi_hospital_unassigned_unprovisioned_suspended(
    gmail_ctx: dict[str, Any],
) -> None:
    """Scenarios 12, 13, 14, 15: Multi-hospital, unassigned hospital, unprovisioned, suspended."""
    client: TestClient = gmail_ctx["client"]
    graph: FakeGraphProvider = gmail_ctx["graph"]
    tokens: dict[str, AuthenticatedUser | Exception] = gmail_ctx["tokens"]

    # 14. Unprovisioned user
    tokens["tok-unprovisioned"] = AuthenticatedUser(
        subject_id="oid-unknown-14",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="stranger@gmail.com",
        display_name="Stranger",
        mfa_verified=True,
    )
    r_unprov = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer tok-unprovisioned"},
    )
    assert r_unprov.status_code == 403

    # 12 & 13. Multi-hospital assignment (Hospitals 1 & 2, NOT 3)
    graph.oid_by_email["multi@gmail.com"] = "oid-multi-12"
    sf: sessionmaker[Session] = gmail_ctx["session_factory"]
    inv_h1 = _invite_admin(
        client, sf, hospital_id=1, email="multi@gmail.com", display_name="Multi"
    )
    inv_h2 = _invite_admin(
        client, sf, hospital_id=2, email="multi@gmail.com", display_name="Multi"
    )

    tokens["tok-multi"] = AuthenticatedUser(
        subject_id="oid-multi-12",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset(),
        email="multi@gmail.com",
        display_name="Multi",
        mfa_verified=True,
    )
    assert (
        client.post(
            "/api/v1/identity/invitations/accept",
            headers={"Authorization": "Bearer tok-multi"},
            json={"invitation_id": inv_h1["invitation_id"]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/identity/invitations/accept",
            headers={"Authorization": "Bearer tok-multi"},
            json={"invitation_id": inv_h2["invitation_id"]},
        ).status_code
        == 200
    )

    assert (
        client.get(
            "/api/v1/hospital/configuration",
            headers={"Authorization": "Bearer tok-multi", "X-Hospital-ID": "1"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/configuration",
            headers={"Authorization": "Bearer tok-multi", "X-Hospital-ID": "2"},
        ).status_code
        == 200
    )
    # 13. Unassigned hospital 3 denied
    assert (
        client.get(
            "/api/v1/hospital/configuration",
            headers={"Authorization": "Bearer tok-multi", "X-Hospital-ID": "3"},
        ).status_code
        == 403
    )

    # 15. Suspend user -> blocked on /identity/me and hospital endpoints
    me_resp = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer tok-multi"},
    )
    assert me_resp.status_code == 200
    user_id = me_resp.json()["user_id"]

    r_suspend = client.post(
        f"/api/v1/platform/users/{user_id}/suspend",
        headers={"Authorization": "Bearer tok-superadmin"},
        json={"reason": "QA suspension check"},
    )
    assert r_suspend.status_code == 200

    assert (
        client.get(
            "/api/v1/identity/me",
            headers={"Authorization": "Bearer tok-multi"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/hospital/configuration",
            headers={"Authorization": "Bearer tok-multi", "X-Hospital-ID": "1"},
        ).status_code
        == 403
    )
