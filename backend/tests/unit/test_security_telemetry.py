"""Non-database unit tests for centralized security telemetry and SQL AuditEvent separation."""

import asyncio
import json
import uuid
from contextlib import nullcontext
from datetime import UTC, datetime
from enum import Enum
from unittest.mock import MagicMock

import jwt
import pytest

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import AuthenticatedUser, TokenVerifier, enforce_roles
from app.core.telemetry import SecurityEvent, SecurityEventName, emit_security_event
from app.modules.identity.models import Role, UserAccount
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.identity.service import IdentityService
from app.modules.identity.staff_cli import (
    ProvisioningApprovalRequest,
    VerifiedOperator,
    VerifiedProvisioningApproval,
    preview_staff_provisioning,
    provision_staff_account,
    validate_staff_input,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


def test_emit_security_event_contract_redaction_and_sink_failure_isolation() -> None:
    captured: list[SecurityEvent] = []
    ev = emit_security_event(
        SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
        severity="HIGH",
        outcome="DENIED",
        reason_code="JWT_TENANT_MISMATCH",
        correlation_id="corr-123",
        actor_user_id=None,
        target_identity_ref="Bearer secret.jwt.token",
        metadata={
            "access_token": "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.sig",
            "patient_name": "Jane Doe",
            "password": "pw",
            "safe_field": "ok",
        },
        sink=captured.append,
    )
    assert ev is not None
    assert len(captured) == 1
    payload = ev.to_log_payload()
    assert payload["event_name"] == "AuthenticationTokenRejected"
    assert payload["event_version"] == "1.0"
    assert payload["severity"] == "HIGH"
    assert payload["outcome"] == "DENIED"
    assert payload["reason_code"] == "JWT_TENANT_MISMATCH"
    assert payload["correlation_id"] == "corr-123"
    assert payload["actor_user_id"] is None
    assert payload["target_identity_ref"] == "Bearer [REDACTED]"
    assert "secret.jwt.token" not in str(payload["target_identity_ref"])
    assert payload["metadata"]["access_token"] == "[REDACTED]"
    assert payload["metadata"]["patient_name"] == "[REDACTED]"
    assert payload["metadata"]["password"] == "[REDACTED]"
    assert payload["metadata"]["safe_field"] == "ok"

    # Sink failure must never raise or break callers
    def _failing_sink(_ev: SecurityEvent) -> None:
        raise RuntimeError("Telemetry sink offline")

    res = emit_security_event(
        SecurityEventName.AUTHENTICATION_MFA_DENIED,
        severity="WARNING",
        outcome="DENIED",
        reason_code="WORKFORCE_MFA_REQUIRED",
        sink=_failing_sink,
    )
    assert res is None


def test_identity_service_and_enforce_roles_emit_expected_telemetry_without_pii(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)

    # 1. enforce_roles MFA denial
    with pytest.raises(AuthorizationError):
        enforce_roles(
            AuthenticatedUser(
                subject_id="00000000-0000-0000-0000-000000000099",
                identity_provider=IdentityProvider.ENTRA_ID,
                roles=frozenset({RoleName.SUPER_ADMIN}),
                mfa_verified=False,
            ),
            {RoleName.SUPER_ADMIN},
            require_mfa=True,
        )
    assert len(emitted) == 1
    assert emitted[0].event_name == SecurityEventName.AUTHENTICATION_MFA_DENIED

    # 2. IdentityService SuperAdmin clinical denial + HospitalAdmin denial
    repo = MagicMock()
    svc = IdentityService(repo)
    sup_principal = AuthenticatedPrincipal(
        user_id=10,
        subject_id="00000000-0000-0000-0000-000000000010",
        identity_provider=IdentityProvider.ENTRA_ID,
        email="sup@mediconnect.invalid",
        display_name="Sup",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.SUPER_ADMIN}),
        mfa_verified=True,
    )
    with pytest.raises(AuthorizationError):
        svc.ensure_resource_access(
            sup_principal, "Appointment", "read", correlation_id="corr-sup-1"
        )
    assert len(emitted) == 2
    assert emitted[1].event_name == SecurityEventName.AUTHZ_SUPERADMIN_CLINICAL_DENIED
    assert emitted[1].correlation_id == "corr-sup-1"
    assert emitted[1].actor_user_id == 10

    adm_principal = AuthenticatedPrincipal(
        user_id=11,
        subject_id="00000000-0000-0000-0000-000000000011",
        identity_provider=IdentityProvider.ENTRA_ID,
        email="adm@mediconnect.invalid",
        display_name="Adm",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.HOSPITAL_ADMIN}),
        mfa_verified=True,
    )
    with pytest.raises(AuthorizationError):
        svc.ensure_resource_access(
            adm_principal, "MedicalDocument", "read", correlation_id="corr-adm-1"
        )
    assert len(emitted) == 3
    assert emitted[2].event_name == SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED
    assert emitted[2].correlation_id == "corr-adm-1"


def test_staff_provisioning_emits_once_and_audit_persists_even_if_telemetry_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)

    sup_oid = "00000000-0000-0000-0000-000000000777"
    data = validate_staff_input(
        entra_oid=sup_oid,
        display_name="Platform SuperAdmin",
        email="sup777@mediconnect.invalid",
        role="SuperAdmin",
    )

    class _OpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Ops",
            )

    class _AppProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference="APR-777",
                approver_id="sec-approver",
                approver_user_id=66,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    # Dry-run emits zero provisioning telemetry
    dry_session = MagicMock()
    dry_session.execute.return_value.scalar_one_or_none.side_effect = [
        Role(role_id=4, role_name="SuperAdmin"),
        None,
        None,
    ]
    preview_staff_provisioning(dry_session, data)
    assert emitted == []

    # Live provisioning emits exactly 1 StaffAccountProvisioned event with matching correlation_id
    added: list[object] = []
    live_session = MagicMock()
    live_session.execute.return_value.scalar_one_or_none.side_effect = [
        Role(role_id=4, role_name="SuperAdmin"),
        None,
        None,
    ]
    live_session.add.side_effect = added.append
    live_session.flush.side_effect = lambda: [
        setattr(o, "user_id", 801) for o in added if isinstance(o, UserAccount)
    ]

    res = provision_staff_account(
        lambda: nullcontext(live_session),
        data,
        ticket="CHG-777",
        operator_resolver=_OpResolver(),
        approval_provider=_AppProvider(),
    )
    assert res.user_id == 801
    proc_calls = [
        call.args
        for call in live_session.execute.call_args_list
        if "sec.usp_record_global_audit_event" in str(call.args[0])
    ]
    assert len(proc_calls) == 1
    assert len(emitted) == 1
    assert emitted[0].event_name == SecurityEventName.STAFF_ACCOUNT_PROVISIONED
    assert emitted[0].correlation_id == proc_calls[0][1]["correlation_id"]
    assert emitted[0].actor_user_id == 55
    assert emitted[0].ticket_id == "CHG-777"
    assert emitted[0].approval_reference == "APR-777"
    assert sup_oid not in str(emitted[0].to_log_payload())

    # Telemetry sink failure must not prevent SQL AuditEvent commit
    def _broken_sink(_ev: SecurityEvent) -> None:
        raise RuntimeError("Log sink unavailable")

    monkeypatch.setattr("app.core.telemetry._default_log_sink", _broken_sink)
    added_2: list[object] = []
    live_session_2 = MagicMock()
    live_session_2.execute.return_value.scalar_one_or_none.side_effect = [
        Role(role_id=4, role_name="SuperAdmin"),
        None,
        None,
    ]
    live_session_2.add.side_effect = added_2.append
    live_session_2.flush.side_effect = lambda: [
        setattr(o, "user_id", 802) for o in added_2 if isinstance(o, UserAccount)
    ]
    res_2 = provision_staff_account(
        lambda: nullcontext(live_session_2),
        data,
        ticket="CHG-778",
        operator_resolver=_OpResolver(),
        approval_provider=_AppProvider(),
    )
    assert res_2.user_id == 802
    live_session_2.commit.assert_called_once()
    proc_calls_2 = [
        call.args
        for call in live_session_2.execute.call_args_list
        if "sec.usp_record_global_audit_event" in str(call.args[0])
    ]
    assert len(proc_calls_2) == 1


def test_recursive_redaction_handles_nested_containers_types_and_unsupported_objects() -> None:
    class _SecretHolder:
        def __repr__(self) -> str:
            return "SECRET_REPR_VALUE"

    uid = uuid.UUID("12345678-1234-5678-1234-567812345678")
    ts = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
    ev = emit_security_event(
        SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
        severity="HIGH",
        outcome="DENIED",
        reason_code="TEST_REDACTION",
        correlation_id="corr-uuid-preserved",
        target_identity_ref=f"oid={uid} email=doctor@hospital.example",
        metadata={
            "Nested": {
                "Client_Secret": "top-secret",
                "items": [
                    "Bearer abc.def.ghi",
                    ("eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.sig", f"user {uid} jane@example.com"),
                ],
                "AuthoriZation": "should-redact",
                "raw_uuid": uid,
                "ts": ts,
                "unsupported": _SecretHolder(),
                "safe_count": 3,
            }
        },
    )
    assert ev is not None
    payload = ev.to_log_payload()
    serialized = json.dumps(payload)
    assert payload["correlation_id"] == "corr-uuid-preserved"
    assert "[REDACTED_UUID]" in str(payload["target_identity_ref"])
    assert "[REDACTED_EMAIL]" in str(payload["target_identity_ref"])
    assert "SECRET_REPR_VALUE" not in serialized
    assert "<unserializable:_SecretHolder>" in serialized
    assert str(uid) not in serialized
    assert "jane@example.com" not in serialized
    assert "top-secret" not in serialized
    assert "should-redact" not in serialized
    assert "eyJhbGciOi" not in serialized
    assert payload["metadata"]["Nested"]["safe_count"] == 3


def test_jwt_all_rejection_branches_emit_telemetry_without_leaking_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        entra_staff_tenant_id="11111111-1111-1111-1111-111111111111",
        entra_staff_audience="api://mediconnect-api",
        entra_patient_tenant_id="22222222-2222-2222-2222-222222222222",
        entra_patient_audience="api://mediconnect-patient-api",
    )

    class _DummyJwks:
        async def get_signing_key(self, **_kwargs: object) -> str:
            return "not-a-real-key"

    verifier = TokenVerifier(settings=settings, jwks_provider=_DummyJwks())  # type: ignore[arg-type]

    # 1. Malformed JWT
    with pytest.raises(AuthenticationError, match="Malformed JWT"):
        asyncio.run(verifier.verify_bearer_token("not-a-jwt"))
    # 2. Unsupported signing alg
    hs_tok = jwt.encode(
        {"iss": "https://x", "sub": "s"}, "secret", algorithm="HS256", headers={"kid": "k1"}
    )
    with pytest.raises(AuthenticationError, match="Unsupported JWT signing algorithm"):
        asyncio.run(verifier.verify_bearer_token(hs_tok))
    # 3. Missing kid or iss
    no_kid = jwt.encode({"iss": "https://x"}, "secret", algorithm="HS256")
    # Monkeypatch header alg check by using RS256-looking header without kid
    monkeypatch.setattr(jwt, "get_unverified_header", lambda _t: {"alg": "RS256"})
    monkeypatch.setattr(jwt, "decode", lambda _t, **_kw: {"iss": ""})
    with pytest.raises(AuthenticationError, match="missing required 'kid' or 'iss'"):
        asyncio.run(verifier.verify_bearer_token(no_kid))
    # 4. Untrusted issuer
    monkeypatch.setattr(jwt, "get_unverified_header", lambda _t: {"alg": "RS256", "kid": "k1"})
    monkeypatch.setattr(jwt, "decode", lambda _t, **_kw: {"iss": "https://evil.example/v2.0"})
    with pytest.raises(AuthenticationError, match="Untrusted JWT issuer"):
        asyncio.run(verifier.verify_bearer_token("a.b.c"))

    assert [e.reason_code for e in emitted] == [
        "JWT_MALFORMED",
        "JWT_UNSUPPORTED_ALGORITHM",
        "JWT_MISSING_KID_OR_ISSUER",
        "JWT_UNTRUSTED_ISSUER",
    ]


def test_unexpected_provider_failures_emit_once_without_raw_exception_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)

    data = validate_staff_input(
        entra_oid="00000000-0000-0000-0000-000000000888",
        display_name="Platform SuperAdmin",
        email="sup888@mediconnect.invalid",
        role="SuperAdmin",
    )

    class _CrashingOpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            raise ConnectionError("secret-internal-token-xyz")

    class _ValidOpResolver:
        def resolve_operator(self) -> VerifiedOperator:
            return VerifiedOperator(
                user_id=55,
                external_subject_id="00000000-0000-0000-0000-000000000055",
                display_name="Ops",
            )

    class _CrashingApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            del request
            raise TimeoutError("internal-approval-secret-abc")

    factory_spy = MagicMock()
    with pytest.raises(ConnectionError):
        provision_staff_account(
            factory_spy,
            data,
            ticket="CHG-888",
            operator_resolver=_CrashingOpResolver(),
        )
    with pytest.raises(TimeoutError):
        provision_staff_account(
            factory_spy,
            data,
            ticket="CHG-889",
            operator_resolver=_ValidOpResolver(),
            approval_provider=_CrashingApprovalProvider(),
        )
    factory_spy.assert_not_called()

    assert len(emitted) == 2
    assert emitted[0].event_name == SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED
    assert emitted[0].outcome == "FAILED"
    assert emitted[0].reason_code == "OPERATOR_RESOLVER_UNAVAILABLE"
    assert "secret-internal-token-xyz" not in json.dumps(emitted[0].to_log_payload())
    assert emitted[1].event_name == SecurityEventName.STAFF_PROVISIONING_APPROVAL_REJECTED
    assert emitted[1].outcome == "FAILED"
    assert emitted[1].reason_code == "APPROVAL_PROVIDER_UNAVAILABLE"
    assert "internal-approval-secret-abc" not in json.dumps(emitted[1].to_log_payload())


def test_embedded_secrets_and_mapping_keys_are_sanitized_without_overredaction() -> None:
    class _UnsafeKey:
        def __repr__(self) -> str:
            return "LEAKED_KEY_REPR"

        def __str__(self) -> str:
            return "LEAKED_KEY_STR"

    uid = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    jwt_str = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ1MSJ9.sig123"
    ev = emit_security_event(
        SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
        severity="WARNING",
        outcome="DENIED",
        reason_code="EMBEDDED_TEST",
        metadata={
            "header_note": (
                f"Received mixed bearer abc.123.xyz; token={jwt_str}, "
                f"email=doc@hosp.example, id={uid}."
            ),
            f"user-{uid}-doc@hosp.example": "safe_value_with_ordinary_text",
            f"bearer {jwt_str}": "value_under_token_key",
            _UnsafeKey(): "under_unsafe_key",
            "Client_Secret_Custom": "must-not-leak",
        },
    )
    assert ev is not None
    payload = ev.to_log_payload()
    serialized = json.dumps(payload)
    assert "abc.123.xyz" not in serialized
    assert jwt_str not in serialized
    assert "doc@hosp.example" not in serialized
    assert str(uid) not in serialized
    assert "LEAKED_KEY_REPR" not in serialized
    assert "LEAKED_KEY_STR" not in serialized
    assert "must-not-leak" not in serialized
    assert "<unserializable_key:_UnsafeKey>" in serialized
    assert "ordinary_text" in serialized
    assert (
        payload["metadata"]["user-[REDACTED_UUID]-[REDACTED_EMAIL]"]
        == "safe_value_with_ordinary_text"
    )


def test_patient_jwt_missing_subject_and_unconfigured_idp_emit_telemetry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        entra_staff_tenant_id="11111111-1111-1111-1111-111111111111",
        entra_staff_audience="api://mediconnect-api",
        entra_patient_tenant_id="22222222-2222-2222-2222-222222222222",
        entra_patient_audience="api://mediconnect-patient-api",
    )

    class _DummyJwks:
        async def get_signing_key(self, **_kwargs: object) -> str:
            return "k"

    verifier = TokenVerifier(settings=settings, jwks_provider=_DummyJwks())  # type: ignore[arg-type]
    monkeypatch.setattr(jwt, "get_unverified_header", lambda _t: {"alg": "RS256", "kid": "k1"})
    monkeypatch.setattr(
        jwt,
        "decode",
        lambda _t, **_kw: {
            "iss": "https://22222222-2222-2222-2222-222222222222.ciamlogin.com/22222222-2222-2222-2222-222222222222/v2.0",
            "tid": "22222222-2222-2222-2222-222222222222",
            "sub": "   ",
        },
    )
    with pytest.raises(AuthenticationError, match="missing subject"):
        asyncio.run(verifier.verify_bearer_token("a.b.c"))

    assert len(emitted) == 1
    assert emitted[0].event_name == SecurityEventName.AUTHENTICATION_TOKEN_REJECTED
    assert emitted[0].reason_code == "PATIENT_JWT_MISSING_SUBJECT"


def test_enum_mapping_keys_and_correlation_id_sanitization() -> None:
    class _KeyEnum(Enum):
        PASSWORD = "password"
        ACCESS_TOKEN = "access_token"
        REFRESH_TOKEN = "refresh_token"
        PATIENT_ID = "patient_id"
        AUTHORIZATION = "authorization"
        SAFE_ROLE = "role"

    valid_uuid_corr = str(uuid.uuid4())
    ev_valid = emit_security_event(
        SecurityEventName.STAFF_ACCOUNT_PROVISIONED,
        severity="INFO",
        outcome="SUCCESS",
        reason_code="ENUM_AND_CORR_TEST",
        correlation_id=valid_uuid_corr,
        metadata={
            _KeyEnum.PASSWORD: "secret-pw",
            _KeyEnum.ACCESS_TOKEN: "secret-at",
            _KeyEnum.REFRESH_TOKEN: "secret-rt",
            _KeyEnum.PATIENT_ID: "P-999",
            _KeyEnum.AUTHORIZATION: "Bearer xyz",
            _KeyEnum.SAFE_ROLE: "Doctor",
        },
    )
    assert ev_valid is not None
    p_valid = ev_valid.to_log_payload()
    assert p_valid["correlation_id"] == valid_uuid_corr
    assert p_valid["metadata"] == {
        "password": "[REDACTED]",
        "access_token": "[REDACTED]",
        "refresh_token": "[REDACTED]",
        "patient_id": "[REDACTED]",
        "authorization": "[REDACTED]",
        "role": "Doctor",
    }

    for bad_corr in (
        "Bearer abc.def.ghi",
        "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.sig",
        "user@hospital.example",
        "bad correlation id with spaces",
        "x" * 200,
    ):
        captured: list[SecurityEvent] = []
        ev_bad = emit_security_event(
            SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
            severity="WARNING",
            outcome="DENIED",
            reason_code="BAD_CORR",
            correlation_id=bad_corr,
            sink=captured.append,
        )
        assert ev_bad is not None
        assert len(captured) == 1
        assert captured[0].correlation_id == "[INVALID_CORRELATION_ID]"
        assert ev_bad.correlation_id == "[INVALID_CORRELATION_ID]"
        assert bad_corr not in repr(captured[0])
        assert ev_bad.to_log_payload()["correlation_id"] == "[INVALID_CORRELATION_ID]"

    # Direct SecurityEvent construction also sanitizes correlation_id at boundary
    direct_ev = SecurityEvent(
        event_name=SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
        severity="WARNING",
        outcome="DENIED",
        reason_code="DIRECT_BAD_CORR",
        correlation_id="Bearer direct.secret.token",
    )
    assert direct_ev.correlation_id == "[INVALID_CORRELATION_ID]"
    assert direct_ev.to_log_payload()["correlation_id"] == "[INVALID_CORRELATION_ID]"
