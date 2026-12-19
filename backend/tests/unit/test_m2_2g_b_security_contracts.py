"""Unit tests for M2.2G-B backend security foundation hardening."""

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Annotated, Any
from unittest.mock import MagicMock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import mssql

from app.core.exceptions import (
    AuthorizationError,
    DomainValidationError,
    register_exception_handlers,
)
from app.core.security import _has_mfa_claim
from app.core.telemetry import SecurityEvent, SecurityEventName
from app.integrations.azure_blob.client import (
    build_hospital_blob_key,
    validate_hospital_blob_key,
    validate_storage_hospital_id,
)
from app.integrations.azure_queue.client import (
    GlobalIdempotentQueueMessage,
    IdempotentQueueMessage,
)
from app.integrations.communication_services.client import (
    CommunicationServicesPort,
    DeliveryReceipt,
    VideoSessionToken,
    validate_communication_hospital_id,
)
from app.modules.audit.models import AuditEvent
from app.modules.hospital.context import (
    HospitalContext,
    HospitalContextService,
    HospitalTenantRecord,
)
from app.modules.hospital.dependencies import (
    get_hospital_context_service,
    require_hospital_context,
    require_hospital_roles,
)
from app.modules.identity.dependencies import get_current_principal
from app.modules.identity.repository import SqlIdentityRepository
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.identity.service import IdentityService
from app.modules.patient.repository import SqlPatientRepository
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.conftest import InMemoryIdentityRepository


class _FakeTenantRepo:
    def get_hospital_by_id(self, hospital_id: int) -> HospitalTenantRecord | None:
        if hospital_id == 1:
            return HospitalTenantRecord(
                hospital_id=1,
                hospital_code="MEDICONNECT_TEST",
                hospital_name="MediConnect Test Hospital",
                hospital_status=HospitalStatus.ACTIVE,
            )
        return None

    def has_active_membership(self, *, hospital_id: int, user_id: int, role_name: RoleName) -> bool:
        return hospital_id == 1 and role_name in {RoleName.HOSPITAL_ADMIN, RoleName.DOCTOR}

    def has_active_hospital_doctor(self, *, hospital_id: int, doctor_id: int) -> bool:
        return hospital_id == 1 and doctor_id == 20

    def has_active_hospital_patient(self, *, hospital_id: int, patient_id: int) -> bool:
        return hospital_id == 1 and patient_id == 30


def _make_principal(
    *,
    roles: frozenset[RoleName],
    mfa_verified: bool,
    doctor_id: int | None = None,
    patient_id: int | None = None,
) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=10,
        subject_id="11111111-1111-4111-8111-111111111111",
        identity_provider=IdentityProvider.ENTRA_ID
        if RoleName.PATIENT not in roles
        else IdentityProvider.ENTRA_EXTERNAL_ID,
        roles=roles,
        email="user@mediconnect.example",
        display_name="Test User",
        account_status=AccountStatus.ACTIVE,
        mfa_verified=mfa_verified,
        doctor_id=doctor_id,
        patient_id=patient_id,
    )


def test_resolve_context_enforces_workforce_mfa_for_admin_and_doctor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", events.append)
    service = HospitalContextService(_FakeTenantRepo())

    admin_no_mfa = _make_principal(roles=frozenset({RoleName.HOSPITAL_ADMIN}), mfa_verified=False)
    with pytest.raises(AuthorizationError) as admin_exc:
        service.resolve_context(principal=admin_no_mfa, raw_hospital_id="1")
    assert admin_exc.value.error_code == "mfa_required"

    doctor_no_mfa = _make_principal(
        roles=frozenset({RoleName.DOCTOR}), mfa_verified=False, doctor_id=20
    )
    with pytest.raises(AuthorizationError) as doc_exc:
        service.resolve_context(principal=doctor_no_mfa, raw_hospital_id="1")
    assert doc_exc.value.error_code == "mfa_required"

    mfa_events = [e for e in events if e.event_name == SecurityEventName.AUTHENTICATION_MFA_DENIED]
    assert len(mfa_events) == 2

    admin_mfa = _make_principal(roles=frozenset({RoleName.HOSPITAL_ADMIN}), mfa_verified=True)
    ctx_admin = service.resolve_context(principal=admin_mfa, raw_hospital_id="1")
    assert ctx_admin.effective_role == RoleName.HOSPITAL_ADMIN

    doctor_mfa = _make_principal(
        roles=frozenset({RoleName.DOCTOR}), mfa_verified=True, doctor_id=20
    )
    ctx_doc = service.resolve_context(principal=doctor_mfa, raw_hospital_id="1")
    assert ctx_doc.effective_role == RoleName.DOCTOR

    # SuperAdmin remains denied even with MFA; Patient remains allowed without workforce MFA.
    super_mfa = _make_principal(roles=frozenset({RoleName.SUPER_ADMIN}), mfa_verified=True)
    with pytest.raises(AuthorizationError) as super_exc:
        service.resolve_context(principal=super_mfa, raw_hospital_id="1")
    assert super_exc.value.error_code == "superadmin_hospital_context_denied"

    patient_no_mfa = _make_principal(
        roles=frozenset({RoleName.PATIENT}), mfa_verified=False, patient_id=30
    )
    ctx_pat = service.resolve_context(principal=patient_no_mfa, raw_hospital_id="1")
    assert ctx_pat.effective_role == RoleName.PATIENT


def test_require_hospital_context_and_roles_dependencies_cannot_bypass_mfa() -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/any-context")
    def _any(ctx: Annotated[HospitalContext, Depends(require_hospital_context)]) -> dict[str, int]:
        return {"hospital_id": ctx.hospital_id}

    role_dep = require_hospital_roles(RoleName.DOCTOR, RoleName.HOSPITAL_ADMIN)

    @app.get("/role-context")
    def _role(ctx: Annotated[HospitalContext, Depends(role_dep)]) -> dict[str, int]:
        return {"hospital_id": ctx.hospital_id}

    service = HospitalContextService(_FakeTenantRepo())
    app.dependency_overrides[get_hospital_context_service] = lambda: service

    client = TestClient(app)

    app.dependency_overrides[get_current_principal] = lambda: _make_principal(
        roles=frozenset({RoleName.DOCTOR}), mfa_verified=False, doctor_id=20
    )
    assert client.get("/any-context", headers={"X-Hospital-ID": "1"}).status_code == 403
    assert client.get("/role-context", headers={"X-Hospital-ID": "1"}).status_code == 403

    app.dependency_overrides[get_current_principal] = lambda: _make_principal(
        roles=frozenset({RoleName.DOCTOR}), mfa_verified=True, doctor_id=20
    )
    assert client.get("/any-context", headers={"X-Hospital-ID": "1"}).status_code == 200
    assert client.get("/role-context", headers={"X-Hospital-ID": "1"}).status_code == 200


def test_token_verifier_extracts_mfa_only_when_amr_list_contains_mfa() -> None:
    assert _has_mfa_claim({"amr": ["mfa"]}) is True
    assert _has_mfa_claim({"amr": ["pwd", "MFA"]}) is True
    assert _has_mfa_claim({"amr": ["pwd"]}) is False
    assert _has_mfa_claim({"amr": "mfa"}) is False
    assert _has_mfa_claim({}) is False


def test_identity_audit_attribution_supports_optional_hospital_id() -> None:
    repo = InMemoryIdentityRepository()
    service = IdentityService(repo)
    doctor = _make_principal(roles=frozenset({RoleName.DOCTOR}), mfa_verified=False, doctor_id=20)

    with pytest.raises(AuthorizationError):
        service.enforce_principal_roles(doctor, {RoleName.DOCTOR}, require_mfa=True, hospital_id=2)
    assert repo.audit_events[-1]["hospital_id"] == 2

    with pytest.raises(AuthorizationError):
        service.enforce_principal_roles(doctor, {RoleName.DOCTOR}, require_mfa=True)
    assert repo.audit_events[-1]["hospital_id"] is None

    session = MagicMock()
    sql_repo = SqlIdentityRepository(session)
    sql_repo.record_audit_event(
        actor_user_id=10,
        event_type="AuthzRoleDenied",
        entity_name="UserRole",
        entity_id="10",
        event_summary="Denied",
        hospital_id=2,
    )
    added = session.add.call_args[0][0]
    assert isinstance(added, AuditEvent)
    assert added.hospital_id == 2


def test_patient_consent_query_filters_global_hospital_id_is_null() -> None:
    session = MagicMock()
    patient = SimpleNamespace(patient_id=30)
    session.execute.return_value.scalar_one_or_none.return_value = patient
    session.execute.return_value.scalars.return_value.all.return_value = []

    repo = SqlPatientRepository(session)
    repo.get_consents_and_log_view(
        patient_id=30, actor_user_id=10, actor_role="Patient", source_ip="127.0.0.1"
    )

    consent_stmt = session.execute.call_args_list[1][0][0]
    compiled = str(consent_stmt.compile(dialect=mssql.dialect()))
    assert "[PatientConsent].[HospitalID] IS NULL" in compiled


@pytest.mark.parametrize("bad_id", [None, 0, -1, True, False, "1"])
def test_blob_storage_rejects_invalid_hospital_ids(bad_id: Any) -> None:
    with pytest.raises(DomainValidationError):
        validate_storage_hospital_id(bad_id)


def test_blob_storage_builds_and_validates_tenant_prefixed_keys() -> None:
    key = build_hospital_blob_key(1, "documents/2026/lab-report.pdf")
    assert key == "hospitals/1/documents/2026/lab-report.pdf"
    assert validate_hospital_blob_key(1, key) == key

    with pytest.raises(DomainValidationError):
        build_hospital_blob_key(1, "hospitals/2/secret.pdf")
    with pytest.raises(DomainValidationError):
        build_hospital_blob_key(1, "../escape.pdf")
    with pytest.raises(DomainValidationError):
        build_hospital_blob_key(1, "/leading-slash.pdf")
    with pytest.raises(DomainValidationError):
        validate_hospital_blob_key(1, "hospitals/2/documents/2026/lab-report.pdf")


def test_queue_message_requires_positive_hospital_id_and_scopes_idempotency() -> None:
    msg_a = IdempotentQueueMessage(
        hospital_id=1,
        idempotency_key="appt-cancel-1001",
        event_type="AppointmentCancelled",
        payload={"appointment_id": 1001},
    )
    msg_b = IdempotentQueueMessage(
        hospital_id=2,
        idempotency_key="appt-cancel-1001",
        event_type="AppointmentCancelled",
        payload={"appointment_id": 1001},
    )
    assert msg_a.scoped_idempotency_key == "hospital:1:appt-cancel-1001"
    assert msg_b.scoped_idempotency_key == "hospital:2:appt-cancel-1001"
    assert msg_a.scoped_idempotency_key != msg_b.scoped_idempotency_key

    for bad_id in [0, -5, True, False, None]:
        with pytest.raises(ValidationError):
            IdempotentQueueMessage(
                hospital_id=bad_id,  # type: ignore[arg-type]
                idempotency_key="appt-cancel-1001",
                event_type="AppointmentCancelled",
                payload={},
            )

    global_msg = GlobalIdempotentQueueMessage(
        idempotency_key="platform-sync-01",
        event_type="PlatformSync",
        payload={},
    )
    assert global_msg.scoped_idempotency_key == "global:platform-sync-01"


@dataclass
class _MockCommService(CommunicationServicesPort):
    calls: list[tuple[str, int]]

    async def send_sms(
        self, *, hospital_id: int, recipient_phone: str, message_body: str
    ) -> DeliveryReceipt:
        valid_id = validate_communication_hospital_id(hospital_id)
        self.calls.append(("sms", valid_id))
        return DeliveryReceipt(provider_message_ref="ref-sms", accepted=True)

    async def send_email(
        self, *, hospital_id: int, recipient_email: str, subject: str, plain_body: str
    ) -> DeliveryReceipt:
        valid_id = validate_communication_hospital_id(hospital_id)
        self.calls.append(("email", valid_id))
        return DeliveryReceipt(provider_message_ref="ref-email", accepted=True)

    async def issue_video_token(
        self, *, hospital_id: int, appointment_id: int, actor_subject_id: str
    ) -> VideoSessionToken:
        valid_id = validate_communication_hospital_id(hospital_id)
        self.calls.append(("video", valid_id))
        return VideoSessionToken(
            provider_session_ref="room-1",
            participant_token="tok",
            expires_at_utc="2026-12-19T12:00:00Z",
        )


@pytest.mark.asyncio
async def test_communication_services_contract_enforces_valid_hospital_id() -> None:
    svc = _MockCommService(calls=[])
    await svc.send_sms(hospital_id=1, recipient_phone="+15550100", message_body="Reminder")
    await svc.issue_video_token(hospital_id=2, appointment_id=9, actor_subject_id="sub-1")
    assert svc.calls == [("sms", 1), ("video", 2)]

    with pytest.raises(DomainValidationError):
        await svc.send_email(
            hospital_id=0,
            recipient_email="a@b.com",
            subject="Test",
            plain_body="Hi",
        )
