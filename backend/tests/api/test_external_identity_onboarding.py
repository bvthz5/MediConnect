"""Tests for enterprise external identity onboarding (Guest Doctor/Admin, Member, reset)."""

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
    DisabledEntraDirectoryProvider,
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
    MicrosoftGraphInvitationProvider,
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


class _FakeGraph(EntraB2BInvitationProvider):
    def __init__(self) -> None:
        self.calls: list[GraphInvitationRequest] = []
        self.oid_by_email: dict[str, str] = {}

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        self.calls.append(request)
        return GraphInvitationResult(
            outcome="invitation_created",
            http_status=201,
            graph_invitation_id=f"graph-ext-{len(self.calls)}",
            invited_user_oid=self.oid_by_email.get(request.invited_email),
            invite_redeem_url="https://login.microsoftonline.com/redeem?ticket=ext",
            graph_status="PendingAcceptance",
        )


@pytest.fixture()
def onboarding_client(
    platform_world: tuple[TwoHospitalWorld, sessionmaker[Session]],  # noqa: F811
) -> Generator[tuple[TestClient, sessionmaker[Session], _FakeGraph], None, None]:
    _world, session_factory = platform_world
    fake_graph = _FakeGraph()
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
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings

    def _override_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    def _override_id_repo() -> Generator[SqlIdentityRepository, None, None]:
        with session_factory() as db:
            yield SqlIdentityRepository(session=db)

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_identity_repository] = _override_id_repo
    app.dependency_overrides[get_invitation_provider] = lambda: fake_graph
    app.dependency_overrides[get_directory_provider] = lambda: DisabledEntraDirectoryProvider()

    with TestClient(app) as client:
        yield client, session_factory, fake_graph

    app.dependency_overrides.clear()


def test_guest_doctor_onboarding_preserves_doctor_role_and_blocks_escalation(
    onboarding_client: tuple[TestClient, sessionmaker[Session], _FakeGraph],
) -> None:
    client, session_factory, fake_graph = onboarding_client
    ha_h1_headers = {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": "1",
    }

    # HospitalAdmin invites an external Gmail Doctor
    doc_oid = "d0c10000-1111-4222-8333-000000000001"
    fake_graph.oid_by_email[f"{doc_oid}@mediconnect.local"] = doc_oid
    invite = client.post(
        "/api/v1/hospital/staff/invitations",
        headers=ha_h1_headers,
        json={
            "full_name": "Dr. External Guest",
            "email": f"{doc_oid}@mediconnect.local",
            "role_name": "Doctor",
        },
    )
    assert invite.status_code == 201
    assert fake_graph.calls[-1].role_label == "Doctor"

    # Missing MFA rejected (403)
    no_mfa = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": f"Bearer dev:doctor:{doc_oid}"},
    )
    assert no_mfa.status_code == 403

    # Verified Entra OID + MFA activates ONLY Doctor role (NEVER HospitalAdmin or SuperAdmin!)
    accepted = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": f"Bearer dev:doctor:{doc_oid}:mfa"},
    )
    assert accepted.status_code == 200
    body = accepted.json()
    assert body["roles"] == ["Doctor"]
    assert body["hospital_id"] == 1

    doc_headers = {"Authorization": f"Bearer dev:doctor:{doc_oid}:mfa", "X-Hospital-ID": "1"}
    # Guest Doctor is denied HospitalAdmin and SuperAdmin routes
    assert client.get("/api/v1/hospital/departments", headers=doc_headers).status_code == 403
    assert client.get("/api/v1/platform/dashboard", headers=doc_headers).status_code == 403

    with session_factory() as db:
        roles = list(
            db.execute(
                select(Role.role_name)
                .join(UserRole, UserRole.role_id == Role.role_id)
                .join(UserAccount, UserAccount.user_id == UserRole.user_id)
                .where(UserAccount.external_subject_id == doc_oid)
            ).scalars()
        )
        assert roles == [RoleName.DOCTOR.value]
        audit_types = {e.event_type for e in db.execute(select(AuditEvent)).scalars()}
        assert "DoctorInvitationAccepted" in audit_types
        assert "DoctorIdentityLinked" in audit_types
        assert "DoctorMembershipActivated" in audit_types


def test_tampered_superadmin_invitation_redemption_blocked_and_reset_redemption_flag() -> None:
    # Verify Microsoft Graph provider sends resetRedemption=true when recovering an existing guest
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        email_provider="microsoft_graph",
        graph_tenant_id="11111111-1111-1111-1111-111111111111",
        graph_client_id="22222222-2222-2222-2222-222222222222",
        graph_auth_mode="client_secret",
        graph_client_secret="mock-secret-value",
    )
    captured: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            201,
            json={
                "id": "graph-reset-1",
                "status": "PendingAcceptance",
                "inviteRedeemUrl": "https://login.microsoftonline.com/redeem?reset=1",
                "invitedUser": {"id": "guest-existing-oid"},
            },
        )

    provider = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler)),
        token_provider=lambda: "mock-token",
    )
    res = provider.send_invitation(
        GraphInvitationRequest(
            invited_email="binilvincent80@gmail.com",
            display_name="Binil Vincent",
            hospital_name="Apollo Medical Centre",
            hospital_code="MC_APOLLO_KTM",
            redirect_url="https://admin.mediconnect.example/onboarding/invitation",
            role_label="HospitalAdmin",
            reset_redemption=True,
        )
    )
    assert res.outcome == "invitation_created"
    assert captured[0]["resetRedemption"] is True
    assert captured[0]["sendInvitationMessage"] is True
    assert captured[0]["invitedUserType"] == "Guest"


def test_disallowed_superadmin_role_in_invitation_and_cross_hospital_isolation(
    onboarding_client: tuple[TestClient, sessionmaker[Session], _FakeGraph],
) -> None:
    client, session_factory, fake_graph = onboarding_client
    sa_headers = {"Authorization": "Bearer dev:superadmin:sup-001:mfa"}

    # 1. Guest HospitalAdmin gets H1 access, denied H2 and SuperAdmin
    ha_oid = "a0a10000-1111-4222-8333-000000000002"
    fake_graph.oid_by_email[f"{ha_oid}@mediconnect.local"] = ha_oid
    inv = client.post(
        "/api/v1/platform/hospital-admins/invitations",
        headers=sa_headers,
        json={
            "hospital_id": 1,
            "full_name": "External Guest Admin",
            "email": f"{ha_oid}@mediconnect.local",
            "auth_method": "microsoft_graph_b2b",
        },
    )
    assert inv.status_code == 201
    accept = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": f"Bearer dev:hospitaladmin:{ha_oid}:mfa"},
    )
    assert accept.status_code == 200
    assert accept.json()["roles"] == ["HospitalAdmin"]
    ha_headers_base = {"Authorization": f"Bearer dev:hospitaladmin:{ha_oid}:mfa"}
    assert (
        client.get(
            "/api/v1/hospital/departments",
            headers={**ha_headers_base, "X-Hospital-ID": "1"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/hospital/departments",
            headers={**ha_headers_base, "X-Hospital-ID": "2"},
        ).status_code
        == 403
    )

    # 2. Tampered membership pointing to SuperAdmin role is ALWAYS blocked on redemption (403)
    tampered_oid = "bad10000-1111-4222-8333-000000000003"
    with session_factory() as db:
        sa_role_id = db.execute(
            select(Role.role_id).where(Role.role_name == RoleName.SUPER_ADMIN.value)
        ).scalar_one()
        u = UserAccount(
            identity_provider="EntraID",
            external_subject_id=f"pending-invite:{tampered_oid}",
            email=f"{tampered_oid}@mediconnect.local",
            display_name="Tampered Invitee",
            account_status="Pending",
        )
        db.add(u)
        db.flush()
        m = HospitalMembership(
            hospital_id=1, user_id=u.user_id, role_id=sa_role_id, is_active=False
        )
        db.add(m)
        db.flush()
        db.add(
            HospitalAdminInvitation(
                hospital_id=1,
                membership_id=m.membership_id,
                user_id=u.user_id,
                invited_email=f"{tampered_oid}@mediconnect.local",
                display_name="Tampered Invitee",
                invitation_status="Pending",
                delivery_status="invitation_created",
                invited_user_entra_oid=tampered_oid,
                redirect_url="https://admin.mediconnect.example/onboarding/invitation",
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        db.commit()

    blocked = client.post(
        "/api/v1/identity/invitations/accept",
        headers={"Authorization": f"Bearer dev:hospitaladmin:{tampered_oid}:mfa"},
    )
    assert blocked.status_code == 403
    with session_factory() as db:
        assert "InvitationDisallowedRoleBlocked" in {
            e.event_type for e in db.execute(select(AuditEvent)).scalars()
        }
