"""Tests for SuperAdmin bootstrap and HospitalAdmin invitation/identity-linking workflow."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.integrations.email import (
    DisabledEntraDirectoryProvider,
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
)
from app.modules.audit.models import AuditEvent
from app.modules.identity.bootstrap_superadmin import bootstrap_initial_superadmin
from app.modules.platform.router import get_platform_service
from app.modules.platform.service import PlatformRepository, PlatformService
from tests.tenant_support import HOSPITAL_A, TwoHospitalWorld, headers


class _NotConfiguredProvider(EntraB2BInvitationProvider):
    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        _ = request
        return GraphInvitationResult(outcome="not_configured")


@pytest.fixture()
def onboarding_world(
    test_settings: Settings,
) -> Generator[tuple[TwoHospitalWorld, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    with engine.begin() as conn:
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
                CreatedAt TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE UserRole (
                UserRoleID INTEGER PRIMARY KEY AUTOINCREMENT,
                UserID INTEGER NOT NULL,
                RoleID INTEGER NOT NULL,
                IsActive INTEGER NOT NULL DEFAULT 1,
                AssignedAt TEXT NOT NULL DEFAULT (datetime('now'))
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
                SendCount INTEGER NOT NULL DEFAULT 0,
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
                OccurredAt TEXT NOT NULL DEFAULT (datetime('now')),
                CorrelationID TEXT NULL,
                HospitalID INTEGER NULL
            )
            """,
        ):
            conn.exec_driver_sql(ddl)
        conn.exec_driver_sql("INSERT INTO Role (RoleID, RoleName) VALUES (1, 'HospitalAdmin')")
        conn.exec_driver_sql("INSERT INTO Role (RoleID, RoleName) VALUES (4, 'SuperAdmin')")
        conn.exec_driver_sql(
            "INSERT INTO Hospital "
            "(HospitalID, HospitalCode, HospitalName, RegistrationNumber, HospitalStatus) "
            "VALUES (1, 'MC_A', 'Alpha Hospital', 'REG-A', 'Active')"
        )
        conn.exec_driver_sql(
            "INSERT INTO UserAccount (UserID, ExternalSubjectID, Email, DisplayName) "
            "VALUES (41, 'c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9', "
            "'mediconnect.admin@obnimmygmail.onmicrosoft.com', 'MediConnect Admin')"
        )
        conn.exec_driver_sql("INSERT INTO UserRole (UserID, RoleID) VALUES (41, 1)")

    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    world = TwoHospitalWorld(test_settings)

    def _override() -> Generator[PlatformService, None, None]:
        with session_factory() as session:
            yield PlatformService(
                PlatformRepository(session),
                invitation_provider=_NotConfiguredProvider(),
                directory_provider=DisabledEntraDirectoryProvider(),
            )

    world.app.dependency_overrides[get_platform_service] = _override
    try:
        yield world, session_factory
    finally:
        world.app.dependency_overrides.clear()
        engine.dispose()


def test_bootstrap_initial_superadmin_is_idempotent_and_auditable(
    onboarding_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    _, session_factory = onboarding_world
    with session_factory() as db:
        first = bootstrap_initial_superadmin(
            db,
            external_subject_id="c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9",
            email="mediconnect.admin@obnimmygmail.onmicrosoft.com",
            display_name="MediConnect Admin",
        )
        assert first.previous_roles == ("HospitalAdmin",)
        assert first.current_roles == ("SuperAdmin",)
        assert first.changed is True

        second = bootstrap_initial_superadmin(
            db,
            external_subject_id="c1b5d4f5-4193-4abb-9d90-5dab9eb12dc9",
            email="mediconnect.admin@obnimmygmail.onmicrosoft.com",
            display_name="MediConnect Admin",
        )
        assert second.current_roles == ("SuperAdmin",)
        assert second.changed is False

        audits = list(db.execute(select(AuditEvent)).scalars())
        assert len(audits) == 1
        assert audits[0].event_type == "StaffAccountProvisioned"

        with pytest.raises(ValueError, match="valid Entra Object ID UUID"):
            bootstrap_initial_superadmin(
                db,
                external_subject_id="not-a-uuid",
                email="other@obnimmygmail.onmicrosoft.com",
                display_name="Invalid OID",
            )

        with pytest.raises(ValueError, match="already uses this email"):
            bootstrap_initial_superadmin(
                db,
                external_subject_id="99999999-9999-4999-8999-999999999999",
                email="mediconnect.admin@obnimmygmail.onmicrosoft.com",
                display_name="Duplicate Email Attempt",
            )


def test_hospital_admin_invitation_link_resend_and_rbac(
    onboarding_world: tuple[TwoHospitalWorld, sessionmaker[Session]],
) -> None:
    world, session_factory = onboarding_world
    hdr_super = headers("superadmin")

    # Invite new HospitalAdmin without Entra OID -> PendingInvitation
    inv = world.client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=hdr_super,
        json={
            "hospital_id": HOSPITAL_A,
            "full_name": "Priya Nair",
            "work_email": "priya.nair@alpha.mediconnect.org",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv.status_code == 201
    body = inv.json()
    assert body["invitation_status"] == "PendingInvitation"
    assert body["email_delivery_status"] == "not_configured"
    membership_id = body["membership"]["membership_id"]
    assert body["membership"]["identity_linked"] is False
    assert body["membership"]["is_active"] is False

    # Duplicate invitation -> 409
    dup = world.client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=hdr_super,
        json={
            "hospital_id": HOSPITAL_A,
            "full_name": "Priya Nair",
            "work_email": "priya.nair@alpha.mediconnect.org",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert dup.status_code == 409

    # Invalid hospital -> 404
    bad_hosp = world.client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=hdr_super,
        json={
            "hospital_id": 9999,
            "full_name": "Other User",
            "work_email": "other@alpha.mediconnect.org",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert bad_hosp.status_code == 404

    # Cannot activate before Entra OID is linked -> 422
    premature = world.client.post(
        f"/api/v1/platform/hospital-admins/memberships/{membership_id}/activate",
        headers=hdr_super,
    )
    assert premature.status_code == 422

    # Resend invitation records audit event
    resend = world.client.post(
        f"/api/v1/platform/hospital-admins/memberships/{membership_id}/resend-invitation",
        headers=hdr_super,
    )
    assert resend.status_code == 200
    assert resend.json()["email_delivery_status"] == "not_configured"

    # Manual arbitrary Entra OID linking via frontend API is strictly blocked (403)
    manual_link = world.client.post(
        f"/api/v1/platform/hospital-admins/memberships/{membership_id}/link-identity",
        headers=hdr_super,
        json={"external_subject_id": "99999999-1111-2222-3333-444444444444"},
    )
    assert manual_link.status_code == 403

    # HospitalAdmin cannot invite or link identities -> 403
    assert (
        world.client.post(
            "/api/v1/platform/hospital-admins/invitations",
            headers=headers("admin_a", HOSPITAL_A),
            json={
                "hospital_id": HOSPITAL_A,
                "full_name": "Unauthorized",
                "work_email": "unauth@alpha.mediconnect.org",
                "auth_method": "microsoft_graph_b2b",
            },
        ).status_code
        == 403
    )

    with session_factory() as db:
        types = {e.event_type for e in db.execute(select(AuditEvent)).scalars()}
        assert "HospitalAdminInvitationCreated" in types
        assert "HospitalAdminInvitationResent" in types
        assert "HospitalAdminManualLinkBlocked" in types
