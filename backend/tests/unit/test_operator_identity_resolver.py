"""Non-database unit tests for EntraOperatorIdentityResolver."""

from __future__ import annotations

import asyncio
import json
import time
from contextlib import nullcontext
from typing import Any
from unittest.mock import MagicMock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy.exc import MultipleResultsFound

from app.core.config import Settings
from app.core.exceptions import AuthorizationError
from app.core.telemetry import SecurityEvent
from app.modules.identity.operator_resolver import EntraOperatorIdentityResolver
from app.modules.identity.repository import UserAccountRecord
from app.modules.identity.staff_cli import (
    ProvisioningApprovalRequest,
    VerifiedProvisioningApproval,
    provision_staff_account,
    validate_staff_input,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

STAFF_TENANT = "11111111-1111-1111-1111-111111111111"
STAFF_ISSUER = f"https://login.microsoftonline.com/{STAFF_TENANT}/v2.0"
STAFF_AUDIENCE = "api://mediconnect-api"
PATIENT_TENANT = "22222222-2222-2222-2222-222222222222"
PATIENT_ISSUER = f"https://{PATIENT_TENANT}.ciamlogin.com/{PATIENT_TENANT}/v2.0"
PATIENT_AUDIENCE = "api://mediconnect-patient-api"
OP_OID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


def _make_rsa_keypair() -> tuple[Any, Any]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "_env_file": None,
        "environment": "production",
        "auth_mode": "entra",
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://@sql-mc-prod.database.windows.net:1433/MediConnectProd"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "entra_managed_identity",
        "db_trust_server_certificate": False,
        "debug": False,
        "entra_staff_tenant_id": STAFF_TENANT,
        "entra_staff_audience": STAFF_AUDIENCE,
        "entra_patient_tenant_id": PATIENT_TENANT,
        "entra_patient_audience": PATIENT_AUDIENCE,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _sign_token(
    priv_key: Any,
    *,
    iss: str = STAFF_ISSUER,
    aud: str = STAFF_AUDIENCE,
    tid: str = STAFF_TENANT,
    oid: str | None = OP_OID,
    amr: list[str] | None = None,
    sub: str = "sub-1",
    kid: str = "kid-1",
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": iss,
        "aud": aud,
        "tid": tid,
        "sub": sub,
        "iat": now - 10,
        "nbf": now - 10,
        "exp": now + 300,
    }
    if oid is not None:
        payload["oid"] = oid
    if amr is not None:
        payload["amr"] = amr
    return jwt.encode(payload, priv_key, algorithm="RS256", headers={"kid": kid})


class _StaticJwks:
    def __init__(self, pub_key: Any) -> None:
        self._pub_key = pub_key

    async def get_signing_key(self, **_kwargs: object) -> Any:
        return self._pub_key


class _StaticTokenSource:
    def __init__(self, token: str) -> None:
        self._token = token

    def get_operator_token(self) -> str:
        return self._token


def _active_account(**overrides: Any) -> UserAccountRecord:
    defaults: dict[str, Any] = {
        "user_id": 55,
        "identity_provider": IdentityProvider.ENTRA_ID.value,
        "external_subject_id": OP_OID,
        "email": "ops@mediconnect.invalid",
        "display_name": "Ops Lead",
        "account_status": AccountStatus.ACTIVE.value,
    }
    defaults.update(overrides)
    return UserAccountRecord(**defaults)


def test_entra_operator_resolver_succeeds_for_valid_mfa_workforce_operator() -> None:
    priv, pub = _make_rsa_keypair()
    tok = _sign_token(priv, amr=["pwd", "mfa"])
    repo = MagicMock()
    repo.get_user_by_external_identity.return_value = _active_account()
    repo.get_active_roles_for_user.return_value = [RoleName.SUPER_ADMIN]

    resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(tok),
        repository_factory=lambda: nullcontext(repo),
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )
    op = resolver.resolve_operator()
    assert op.user_id == 55
    assert op.external_subject_id == OP_OID
    assert op.display_name == "Ops Lead"


def test_entra_operator_resolver_fails_closed_before_repo_on_config_context_and_jwt_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)
    priv, pub = _make_rsa_keypair()
    repo_factory_spy = MagicMock()

    # 1. Missing Entra config / wrong auth_mode
    r_dev = EntraOperatorIdentityResolver(
        settings=_make_settings(
            environment="local", auth_mode="dev_mock", dev_auth_allow_insecure_local=True
        ),
        token_source=_StaticTokenSource("dev:superadmin:1:mfa"),
        repository_factory=repo_factory_spy,
    )
    with pytest.raises(AuthorizationError, match="AUTH_MODE=entra"):
        r_dev.resolve_operator()

    # 2. Missing trusted token source
    r_no_ctx = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=None,
        repository_factory=repo_factory_spy,
    )
    with pytest.raises(AuthorizationError, match="context is unavailable"):
        r_no_ctx.resolve_operator()

    # 3. Invalid issuer, tenant, audience, missing/invalid OID, missing MFA
    bad_tokens = [
        _sign_token(priv, iss="https://evil.example/v2.0", amr=["mfa"]),
        _sign_token(priv, tid="99999999-9999-9999-9999-999999999999", amr=["mfa"]),
        _sign_token(priv, aud="api://wrong-aud", amr=["mfa"]),
        _sign_token(priv, oid=None, amr=["mfa"]),
        _sign_token(priv, oid="not-a-uuid", amr=["mfa"]),
        _sign_token(priv, amr=["pwd"]),
        _sign_token(
            priv, iss=PATIENT_ISSUER, aud=PATIENT_AUDIENCE, tid=PATIENT_TENANT, amr=["mfa"]
        ),
    ]
    for bad_tok in bad_tokens:
        r = EntraOperatorIdentityResolver(
            settings=_make_settings(),
            token_source=_StaticTokenSource(bad_tok),
            repository_factory=repo_factory_spy,
            jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
        )
        with pytest.raises(AuthorizationError):
            r.resolve_operator()

    repo_factory_spy.assert_not_called()
    assert all(OP_OID not in json.dumps(ev.to_log_payload()) for ev in emitted)
    assert all("ops@mediconnect.invalid" not in json.dumps(ev.to_log_payload()) for ev in emitted)


def test_entra_operator_resolver_rejects_db_account_and_role_violations() -> None:
    priv, pub = _make_rsa_keypair()
    tok = _sign_token(priv, amr=["mfa"])

    def _run_with_repo(repo: MagicMock) -> None:
        resolver = EntraOperatorIdentityResolver(
            settings=_make_settings(),
            token_source=_StaticTokenSource(tok),
            repository_factory=lambda: nullcontext(repo),
            jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
        )
        resolver.resolve_operator()

    # 1. Unknown identity
    r_none = MagicMock()
    r_none.get_user_by_external_identity.return_value = None
    with pytest.raises(AuthorizationError, match="not provisioned"):
        _run_with_repo(r_none)

    # 2. Duplicate identity mapping
    r_dup = MagicMock()
    r_dup.get_user_by_external_identity.side_effect = MultipleResultsFound("dup")
    with pytest.raises(AuthorizationError, match="Duplicate"):
        _run_with_repo(r_dup)

    # 3. Disabled account
    r_dis = MagicMock()
    r_dis.get_user_by_external_identity.return_value = _active_account(
        account_status=AccountStatus.DISABLED.value
    )
    with pytest.raises(AuthorizationError, match="not active"):
        _run_with_repo(r_dis)

    # 4. Identity provider mismatch in DB
    r_prov = MagicMock()
    r_prov.get_user_by_external_identity.return_value = _active_account(
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value
    )
    with pytest.raises(AuthorizationError, match="provider mismatch"):
        _run_with_repo(r_prov)

    # 5. Missing active role assignment
    r_no_role = MagicMock()
    r_no_role.get_user_by_external_identity.return_value = _active_account()
    r_no_role.get_active_roles_for_user.return_value = []
    with pytest.raises(AuthorizationError, match="no active role"):
        _run_with_repo(r_no_role)

    # 6. Patient identity rejected
    r_pat = MagicMock()
    r_pat.get_user_by_external_identity.return_value = _active_account()
    r_pat.get_active_roles_for_user.return_value = [RoleName.PATIENT]
    with pytest.raises(AuthorizationError, match="Patient identities"):
        _run_with_repo(r_pat)

    # 7. Doctor role insufficient for privileged provisioning
    r_doc = MagicMock()
    r_doc.get_user_by_external_identity.return_value = _active_account()
    r_doc.get_active_roles_for_user.return_value = [RoleName.DOCTOR]
    with pytest.raises(AuthorizationError, match="not authorized"):
        _run_with_repo(r_doc)


def test_provision_staff_account_never_opens_write_session_when_entra_resolver_fails() -> None:
    priv, pub = _make_rsa_keypair()
    no_mfa_tok = _sign_token(priv, amr=["pwd"])
    data = validate_staff_input(
        entra_oid="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        display_name="Platform SuperAdmin",
        email="sup@mediconnect.invalid",
        role="SuperAdmin",
    )
    write_session_factory_spy = MagicMock()
    approval_spy = MagicMock()
    repo_spy = MagicMock()

    resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(no_mfa_tok),
        repository_factory=repo_spy,
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )

    with pytest.raises(AuthorizationError, match="MFA"):
        provision_staff_account(
            write_session_factory_spy,
            data,
            ticket="CHG-9001",
            operator_resolver=resolver,
            approval_provider=approval_spy,
        )
    repo_spy.assert_not_called()
    approval_spy.verify_approval.assert_not_called()
    write_session_factory_spy.assert_not_called()

    # Self-approval still blocked when EntraOperatorIdentityResolver succeeds
    mfa_tok = _sign_token(priv, amr=["mfa"])
    valid_repo = MagicMock()
    valid_repo.get_user_by_external_identity.return_value = _active_account()
    valid_repo.get_active_roles_for_user.return_value = [RoleName.SUPER_ADMIN]
    valid_resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(mfa_tok),
        repository_factory=lambda: nullcontext(valid_repo),
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )

    class _SelfApprovalProvider:
        def verify_approval(
            self, request: ProvisioningApprovalRequest
        ) -> VerifiedProvisioningApproval:
            return VerifiedProvisioningApproval(
                approval_reference="APR-SELF",
                approver_id=OP_OID,
                approver_user_id=55,
                ticket_id=request.ticket_id,
                target_oid=request.target_oid,
                target_role=request.target_role,
            )

    with pytest.raises(AuthorizationError, match="Self-approval"):
        provision_staff_account(
            write_session_factory_spy,
            data,
            ticket="CHG-9001",
            operator_resolver=valid_resolver,
            approval_provider=_SelfApprovalProvider(),
        )
    write_session_factory_spy.assert_not_called()


def test_target_role_privilege_matrix_blocks_hospital_admin_from_superadmin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    priv, pub = _make_rsa_keypair()
    tok = _sign_token(priv, amr=["mfa"])
    sup_target = validate_staff_input(
        entra_oid="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        display_name="Target SuperAdmin",
        email="target-sup@mediconnect.invalid",
        role="SuperAdmin",
    )
    doc_target = validate_staff_input(
        entra_oid="cccccccc-cccc-cccc-cccc-cccccccccccc",
        display_name="Target Doctor",
        email="target-doc@mediconnect.invalid",
        role="Doctor",
    )

    hosp_repo = MagicMock()
    hosp_repo.get_user_by_external_identity.return_value = _active_account()
    hosp_repo.get_active_roles_for_user.return_value = [RoleName.HOSPITAL_ADMIN]
    hosp_resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(tok),
        repository_factory=lambda: nullcontext(hosp_repo),
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )

    write_factory_spy = MagicMock()
    approval_spy = MagicMock()
    # HospitalAdmin MUST NOT provision SuperAdmin even with independent approval
    with pytest.raises(AuthorizationError, match="not authorized to provision 'SuperAdmin'"):
        provision_staff_account(
            write_factory_spy,
            sup_target,
            ticket="CHG-9100",
            operator_resolver=hosp_resolver,
            approval_provider=approval_spy,
        )
    approval_spy.verify_approval.assert_not_called()
    write_factory_spy.assert_not_called()

    # HospitalAdmin MUST NOT provision HospitalAdmin (until hospital-assignment workflow exists)
    adm_target = validate_staff_input(
        entra_oid="eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
        display_name="Target HospitalAdmin",
        email="target-adm@mediconnect.invalid",
        role="HospitalAdmin",
    )
    with pytest.raises(AuthorizationError, match="not authorized to provision 'HospitalAdmin'"):
        provision_staff_account(
            write_factory_spy,
            adm_target,
            ticket="CHG-9101",
            operator_resolver=hosp_resolver,
            approval_provider=approval_spy,
        )
    approval_spy.verify_approval.assert_not_called()
    write_factory_spy.assert_not_called()

    # HospitalAdmin CAN resolve to provision Doctor
    op_for_doc = hosp_resolver.resolve_operator_for_target(doc_target.role)
    assert op_for_doc.user_id == 55

    # SuperAdmin CAN resolve to provision SuperAdmin and HospitalAdmin
    sup_repo = MagicMock()
    sup_repo.get_user_by_external_identity.return_value = _active_account()
    sup_repo.get_active_roles_for_user.return_value = [RoleName.SUPER_ADMIN]
    sup_resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(tok),
        repository_factory=lambda: nullcontext(sup_repo),
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )
    op_for_sup = sup_resolver.resolve_operator_for_target(sup_target.role)
    assert op_for_sup.user_id == 55
    op_for_adm = sup_resolver.resolve_operator_for_target(adm_target.role)
    assert op_for_adm.user_id == 55
    monkeypatch.undo()


def test_oid_differs_from_sub_and_repo_lookup_uses_verified_oid() -> None:
    priv, pub = _make_rsa_keypair()
    different_sub = "dddddddd-dddd-dddd-dddd-dddddddddddd"
    tok = _sign_token(priv, oid=OP_OID, sub=different_sub, amr=["mfa"])
    repo = MagicMock()
    repo.get_user_by_external_identity.return_value = _active_account()
    repo.get_active_roles_for_user.return_value = [RoleName.SUPER_ADMIN]

    resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(tok),
        repository_factory=lambda: nullcontext(repo),
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )
    op = resolver.resolve_operator_for_target(RoleName.SUPER_ADMIN)
    assert op.external_subject_id == OP_OID
    repo.get_user_by_external_identity.assert_called_once_with(
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id=OP_OID,
    )


@pytest.mark.parametrize(
    "exc_to_raise",
    [
        TimeoutError("secret-timeout-token-leak"),
        ConnectionError("secret-conn-leak"),
        RuntimeError("secret-runtime-leak"),
    ],
)
def test_token_source_exceptions_fail_closed_with_safe_telemetry_and_no_db_access(
    exc_to_raise: Exception,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[SecurityEvent] = []
    monkeypatch.setattr("app.core.telemetry._default_log_sink", emitted.append)
    repo_spy = MagicMock()
    write_spy = MagicMock()

    class _CrashingTokenSource:
        def get_operator_token(self) -> str:
            raise exc_to_raise

    resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_CrashingTokenSource(),
        repository_factory=repo_spy,
    )
    data = validate_staff_input(
        entra_oid="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        display_name="Target",
        email="t@mediconnect.invalid",
        role="Doctor",
    )
    with pytest.raises(AuthorizationError, match="token acquisition failed"):
        provision_staff_account(
            write_spy,
            data,
            ticket="CHG-9200",
            operator_resolver=resolver,
        )
    repo_spy.assert_not_called()
    write_spy.assert_not_called()
    assert len(emitted) >= 1
    serialized = json.dumps(emitted[0].to_log_payload())
    assert "secret-" not in serialized
    assert emitted[0].reason_code == "OPERATOR_TOKEN_SOURCE_ERROR"
    assert emitted[0].outcome == "FAILED"


def test_resolver_fails_closed_when_invoked_inside_running_event_loop() -> None:
    priv, pub = _make_rsa_keypair()
    tok = _sign_token(priv, amr=["mfa"])
    repo_spy = MagicMock()
    resolver = EntraOperatorIdentityResolver(
        settings=_make_settings(),
        token_source=_StaticTokenSource(tok),
        repository_factory=repo_spy,
        jwks_provider=_StaticJwks(pub),  # type: ignore[arg-type]
    )

    async def _call_inside_loop() -> None:
        resolver.resolve_operator_for_target(RoleName.SUPER_ADMIN)

    with pytest.raises(AuthorizationError, match="synchronous CLI context"):
        asyncio.run(_call_inside_loop())
    repo_spy.assert_not_called()
