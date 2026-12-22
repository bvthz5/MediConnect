"""Comprehensive security tests for Entra JWT validation, DB resolution, MFA, RBAC & audit.

Uses synthetic RSA keypairs, mocked OIDC/JWKS HTTP transport, and synthetic in-memory
UserAccount/UserRole data. No real patient data or live Entra tenants are used.
"""

import json
import time
from collections.abc import Generator
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app.core.config import Settings, get_settings
from app.core.dependencies import get_token_verifier
from app.core.exceptions import AuthorizationError
from app.core.logging import _scrub_sensitive_fields
from app.core.security import TokenVerifier
from app.integrations.entra.jwks import EntraJwksProvider
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import UserAccountRecord
from app.modules.identity.service import IdentityService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider
from tests.conftest import InMemoryIdentityRepository, build_default_synthetic_identity_repo

STAFF_TENANT_ID = "11111111-1111-1111-1111-111111111111"
DOC_OID = "00000000-0000-0000-0000-000000000101"
ADM_OID = "00000000-0000-0000-0000-000000000102"
SUP_OID = "00000000-0000-0000-0000-000000000103"
STAFF_ISSUER = f"https://login.microsoftonline.com/{STAFF_TENANT_ID}/v2.0"
STAFF_AUDIENCE = "api://mediconnect-workforce"

PATIENT_TENANT_ID = "22222222-2222-2222-2222-222222222222"
PATIENT_SUBDOMAIN = "mediconnectpatients"
PATIENT_ISSUER = f"https://{PATIENT_TENANT_ID}.ciamlogin.com/{PATIENT_TENANT_ID}/v2.0"
PATIENT_AUDIENCE = "api://mediconnect-patients"


def _generate_rsa_pair(kid: str) -> tuple[RSAPrivateKey, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = kid
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return private_key, jwk


def _sign_token(
    private_key: RSAPrivateKey,
    *,
    kid: str,
    issuer: str,
    audience: str,
    subject: str,
    tid: str | None = "AUTO",
    amr: list[str] | None = None,
    roles: list[str] | None = None,
    exp_offset: int = 300,
    nbf_offset: int = -10,
    alg: str = "RS256",
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "oid": subject,
        "iat": now,
        "nbf": now + nbf_offset,
        "exp": now + exp_offset,
    }
    if tid == "AUTO":
        payload["tid"] = PATIENT_TENANT_ID if issuer == PATIENT_ISSUER else STAFF_TENANT_ID
    elif tid is not None:
        payload["tid"] = tid
    if amr is not None:
        payload["amr"] = amr
    if roles is not None:
        payload["roles"] = roles
    return jwt.encode(payload, private_key, algorithm=alg, headers={"kid": kid})


class MockEntraJwksState:
    """Mutable synthetic OIDC/JWKS server backing httpx.MockTransport."""

    def __init__(self) -> None:
        self.staff_key_1, self.staff_jwk_1 = _generate_rsa_pair("staff-kid-1")
        self.staff_key_2, self.staff_jwk_2 = _generate_rsa_pair("staff-kid-2")
        self.patient_key_1, self.patient_jwk_1 = _generate_rsa_pair("patient-kid-1")
        self.rogue_key, _ = _generate_rsa_pair("rogue-kid")
        self.staff_keys: list[dict[str, Any]] = [self.staff_jwk_1]
        self.patient_keys: list[dict[str, Any]] = [self.patient_jwk_1]
        self.jwks_fetches = 0

    def build_transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if url == f"{STAFF_ISSUER}/.well-known/openid-configuration":
                return httpx.Response(
                    200,
                    json={
                        "issuer": STAFF_ISSUER,
                        "jwks_uri": f"{STAFF_ISSUER}/discovery/v2.0/keys",
                    },
                )
            if url == f"{STAFF_ISSUER}/discovery/v2.0/keys":
                self.jwks_fetches += 1
                return httpx.Response(200, json={"keys": self.staff_keys})
            if url == f"{PATIENT_ISSUER}/.well-known/openid-configuration":
                return httpx.Response(
                    200,
                    json={
                        "issuer": PATIENT_ISSUER,
                        "jwks_uri": f"{PATIENT_ISSUER}/discovery/v2.0/keys",
                    },
                )
            if url == f"{PATIENT_ISSUER}/discovery/v2.0/keys":
                self.jwks_fetches += 1
                return httpx.Response(200, json={"keys": self.patient_keys})
            return httpx.Response(404)

        return httpx.MockTransport(handler)


@pytest.fixture()
def entra_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        dev_auth_allow_insecure_local=False,
        entra_staff_tenant_id=STAFF_TENANT_ID,
        entra_staff_client_id="staff-client-id",
        entra_staff_audience=STAFF_AUDIENCE,
        entra_patient_tenant_id=PATIENT_TENANT_ID,
        entra_patient_subdomain=PATIENT_SUBDOMAIN,
        entra_patient_client_id="patient-client-id",
        entra_patient_audience=PATIENT_AUDIENCE,
        database_provider="azure_sql",
        database_url=(
            "mssql+pyodbc://@sql-mediconnect-test.database.windows.net:1433/MediConnectTest"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        db_auth_mode="entra_default",
        db_trust_server_certificate=False,
    )


@pytest.fixture()
def mock_jwks_state() -> MockEntraJwksState:
    return MockEntraJwksState()


@pytest.fixture()
def entra_repo() -> InMemoryIdentityRepository:
    repo = build_default_synthetic_identity_repo()
    for legacy_id, oid in (("doc-001", DOC_OID), ("adm-001", ADM_OID), ("sup-001", SUP_OID)):
        rec = repo.users[(IdentityProvider.ENTRA_ID.value, legacy_id)]
        repo.users[(IdentityProvider.ENTRA_ID.value, oid)] = rec
    return repo


@pytest.fixture()
def entra_client(
    entra_settings: Settings,
    mock_jwks_state: MockEntraJwksState,
    entra_repo: InMemoryIdentityRepository,
) -> Generator[TestClient, None, None]:
    transport = mock_jwks_state.build_transport()
    jwks_provider = EntraJwksProvider(
        cache_ttl_seconds=3600,
        client_factory=lambda: httpx.AsyncClient(transport=transport),
    )
    verifier = TokenVerifier(settings=entra_settings, jwks_provider=jwks_provider)
    application = create_app(settings=entra_settings)
    application.dependency_overrides[get_settings] = lambda: entra_settings
    application.dependency_overrides[get_token_verifier] = lambda: verifier
    application.dependency_overrides[get_identity_repository] = lambda: entra_repo
    with TestClient(application) as client:
        yield client
    application.dependency_overrides.clear()


def test_valid_patient_and_workforce_tokens_with_mfa(
    entra_client: TestClient, mock_jwks_state: MockEntraJwksState
) -> None:
    patient_token = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=PATIENT_AUDIENCE,
        subject="pat-001",
    )
    pat_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {patient_token}"}
    )
    assert pat_resp.status_code == 200
    assert pat_resp.json()["identity_provider"] == "EntraExternalID"
    assert pat_resp.json()["roles"] == ["Patient"]
    assert pat_resp.json()["patient_id"] == 201

    doctor_token = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["pwd", "mfa"],
    )
    doc_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {doctor_token}"}
    )
    assert doc_resp.status_code == 200
    assert doc_resp.json()["identity_provider"] == "EntraID"
    assert doc_resp.json()["roles"] == ["Doctor"]
    assert doc_resp.json()["doctor_id"] == 101
    assert doc_resp.json()["mfa_verified"] is True

    admin_token = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=ADM_OID,
        amr=["mfa"],
    )
    adm_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert adm_resp.status_code == 200
    assert adm_resp.json()["identity_provider"] == "EntraID"
    assert adm_resp.json()["roles"] == ["HospitalAdmin"]
    assert adm_resp.json()["mfa_verified"] is True

    super_token = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=SUP_OID,
        amr=["mfa"],
    )
    sup_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {super_token}"}
    )
    assert sup_resp.status_code == 200
    assert sup_resp.json()["identity_provider"] == "EntraID"
    assert sup_resp.json()["roles"] == ["SuperAdmin"]
    assert sup_resp.json()["mfa_verified"] is True

    super_no_mfa = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=SUP_OID,
        amr=["pwd"],
    )
    sup_no_mfa_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {super_no_mfa}"}
    )
    assert sup_no_mfa_resp.status_code == 403
    assert "MFA" in sup_no_mfa_resp.json()["message"]


def test_jwt_validation_rejects_invalid_claims_and_signatures(
    entra_client: TestClient, mock_jwks_state: MockEntraJwksState
) -> None:
    wrong_issuer = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer="https://login.microsoftonline.com/99999999-9999-9999-9999-999999999999/v2.0",
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
    )
    wrong_aud = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience="api://wrong-audience",
        subject=DOC_OID,
        amr=["mfa"],
    )
    bad_sig = _sign_token(
        mock_jwks_state.rogue_key,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
    )
    expired = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
        exp_offset=-60,
    )
    not_yet_valid = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
        nbf_offset=300,
    )
    unknown_kid = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="unknown-kid",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
    )
    unsigned_token = jwt.encode(
        {
            "iss": STAFF_ISSUER,
            "aud": STAFF_AUDIENCE,
            "sub": "doc-001",
            "exp": int(time.time()) + 300,
        },
        key="",
        algorithm="none",
        headers={"kid": "staff-kid-1"},
    )

    for bad_token in (
        wrong_issuer,
        wrong_aud,
        bad_sig,
        expired,
        not_yet_valid,
        unknown_kid,
        unsigned_token,
    ):
        resp = entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {bad_token}"}
        )
        assert resp.status_code == 401
        assert bad_token not in resp.text


def test_jwks_key_rotation_refreshes_on_new_kid(
    entra_client: TestClient, mock_jwks_state: MockEntraJwksState
) -> None:
    initial_token = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
    )
    assert (
        entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {initial_token}"}
        ).status_code
        == 200
    )
    assert mock_jwks_state.jwks_fetches == 1

    # Cached hit does not re-fetch
    assert (
        entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {initial_token}"}
        ).status_code
        == 200
    )
    assert mock_jwks_state.jwks_fetches == 1

    # Rotate keys on mock Entra server
    mock_jwks_state.staff_keys.append(mock_jwks_state.staff_jwk_2)
    rotated_token = _sign_token(
        mock_jwks_state.staff_key_2,
        kid="staff-kid-2",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["mfa"],
    )
    resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {rotated_token}"}
    )
    assert resp.status_code == 200
    assert mock_jwks_state.jwks_fetches == 2


def test_provider_confusion_and_cross_provider_collision_rejected(
    entra_client: TestClient,
    mock_jwks_state: MockEntraJwksState,
    entra_repo: InMemoryIdentityRepository,
) -> None:
    # Patient issuer token using staff audience -> rejected (401)
    confused_aud = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=STAFF_AUDIENCE,
        subject="pat-001",
    )
    assert (
        entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {confused_aud}"}
        ).status_code
        == 401
    )

    # Same ExternalSubjectID 'doc-001' from EntraExternalID must not match EntraID UserAccount
    cross_provider = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=PATIENT_AUDIENCE,
        subject=DOC_OID,
    )
    resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {cross_provider}"}
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "ACCOUNT_NOT_PROVISIONED"
    assert any(e["event_type"] == "AuthIdentityNotFound" for e in entra_repo.audit_events)


def test_unknown_inactive_and_missing_role_accounts(
    entra_client: TestClient,
    mock_jwks_state: MockEntraJwksState,
    entra_repo: InMemoryIdentityRepository,
) -> None:
    unknown_token = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=PATIENT_AUDIENCE,
        subject="unknown-999",
    )
    unknown_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {unknown_token}"}
    )
    assert unknown_resp.status_code == 403
    assert unknown_resp.json()["error"] == "ACCOUNT_NOT_PROVISIONED"

    # Disabled account -> 403
    entra_repo.users[(IdentityProvider.ENTRA_EXTERNAL_ID.value, "pat-disabled")] = (
        UserAccountRecord(
            user_id=90,
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id="pat-disabled",
            email="disabled@mediconnect.local",
            display_name="Disabled Patient",
            account_status=AccountStatus.DISABLED.value,
        )
    )
    entra_repo.roles[90] = [RoleName.PATIENT]
    disabled_token = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=PATIENT_AUDIENCE,
        subject="pat-disabled",
    )
    assert (
        entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {disabled_token}"}
        ).status_code
        == 403
    )

    # Active account with NO DB roles (even if JWT claims roles=["Admin"]) -> 403
    no_role_oid = "00000000-0000-0000-0000-000000000091"
    entra_repo.users[(IdentityProvider.ENTRA_ID.value, no_role_oid)] = UserAccountRecord(
        user_id=91,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id=no_role_oid,
        email="norole@mediconnect.local",
        display_name="No Role User",
        account_status=AccountStatus.ACTIVE.value,
    )
    no_role_token = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=no_role_oid,
        amr=["mfa"],
        roles=["Admin"],
    )
    assert (
        entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {no_role_token}"}
        ).status_code
        == 403
    )


def test_doctor_and_admin_without_mfa_are_rejected_and_untrusted_headers_ignored(
    entra_client: TestClient,
    mock_jwks_state: MockEntraJwksState,
    entra_repo: InMemoryIdentityRepository,
) -> None:
    doc_no_mfa = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        amr=["pwd"],
    )
    resp_doc = entra_client.get(
        "/api/v1/identity/me",
        headers={"Authorization": f"Bearer {doc_no_mfa}", "X-MFA-Verified": "true"},
    )
    assert resp_doc.status_code == 403

    adm_no_mfa = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=ADM_OID,
        amr=None,
    )
    resp_adm = entra_client.get(
        "/api/v1/identity/me",
        headers={"Authorization": f"Bearer {adm_no_mfa}", "X-MFA-Verified": "true"},
    )
    assert resp_adm.status_code == 403
    assert any(e["event_type"] == "AuthzMfaRequired" for e in entra_repo.audit_events)


def test_resource_ownership_and_sdr19_admin_restrictions() -> None:
    repo = build_default_synthetic_identity_repo()
    service = IdentityService(repository=repo)

    from app.modules.identity.schemas import AuthenticatedPrincipal

    patient = AuthenticatedPrincipal(
        user_id=2,
        subject_id="pat-001",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        email="pat-001@mediconnect.local",
        display_name="Synthetic Patient 001",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.PATIENT}),
        mfa_verified=False,
        patient_id=201,
    )
    doctor = AuthenticatedPrincipal(
        user_id=1,
        subject_id="doc-001",
        identity_provider=IdentityProvider.ENTRA_ID,
        email="doc-001@mediconnect.local",
        display_name="Synthetic Doctor 001",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.DOCTOR}),
        mfa_verified=True,
        doctor_id=101,
    )
    hospital_admin = AuthenticatedPrincipal(
        user_id=3,
        subject_id="adm-001",
        identity_provider=IdentityProvider.ENTRA_ID,
        email="adm-001@mediconnect.local",
        display_name="Synthetic Hospital Admin 001",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.HOSPITAL_ADMIN}),
        mfa_verified=True,
    )
    super_admin = AuthenticatedPrincipal(
        user_id=4,
        subject_id="sup-001",
        identity_provider=IdentityProvider.ENTRA_ID,
        email="sup-001@mediconnect.local",
        display_name="Synthetic Super Admin 001",
        account_status=AccountStatus.ACTIVE,
        roles=frozenset({RoleName.SUPER_ADMIN}),
        mfa_verified=True,
    )

    # Patient ownership
    service.ensure_patient_ownership(patient, 201)
    with pytest.raises(AuthorizationError):
        service.ensure_patient_ownership(patient, 999)

    # Doctor ownership & care-relationship entitlement
    service.ensure_doctor_ownership(doctor, 101)
    with pytest.raises(AuthorizationError):
        service.ensure_doctor_ownership(doctor, 999)
    with pytest.raises(AuthorizationError, match="care relationship"):
        service.ensure_resource_access(
            doctor, "ConsultationNote", "read", owner_patient_id=201, has_care_relationship=False
        )
    service.ensure_resource_access(
        doctor, "ConsultationNote", "read", owner_patient_id=201, has_care_relationship=True
    )

    # Cross-role boundaries: HospitalAdmin, SuperAdmin, Doctor, Patient stay strictly distinct
    with pytest.raises(AuthorizationError):
        service.enforce_principal_roles(doctor, {RoleName.HOSPITAL_ADMIN})
    with pytest.raises(AuthorizationError):
        service.enforce_principal_roles(patient, {RoleName.DOCTOR, RoleName.HOSPITAL_ADMIN})
    with pytest.raises(AuthorizationError):
        service.enforce_principal_roles(super_admin, {RoleName.HOSPITAL_ADMIN})
    with pytest.raises(AuthorizationError):
        service.enforce_principal_roles(hospital_admin, {RoleName.SUPER_ADMIN})

    # SDR-19 HospitalAdmin restrictions
    service.ensure_resource_access(hospital_admin, "Appointment", "read")
    with pytest.raises(AuthorizationError):
        service.ensure_resource_access(hospital_admin, "Appointment", "update")
    for forbidden_resource in (
        "AuditEvent",
        "PatientRecordAccessLog",
        "MedicalDocument",
        "ConsultationNote",
        "Prescription",
    ):
        with pytest.raises(AuthorizationError):
            service.ensure_resource_access(
                hospital_admin,
                forbidden_resource,  # type: ignore[arg-type]
                "read",
            )

    # SuperAdmin denied direct access to all clinical/operational/audit resources by default
    for denied_resource in (
        "Appointment",
        "AuditEvent",
        "PatientRecordAccessLog",
        "MedicalDocument",
        "ConsultationNote",
        "Prescription",
        "PatientProfile",
        "DoctorSchedule",
    ):
        with pytest.raises(AuthorizationError):
            service.ensure_resource_access(
                super_admin,
                denied_resource,  # type: ignore[arg-type]
                "read",
            )
    with pytest.raises(AuthorizationError):
        service.ensure_resource_access(super_admin, "Appointment", "update")


def test_sensitive_fields_are_scrubbed_from_logs() -> None:
    scrubbed = _scrub_sensitive_fields(
        None,
        "info",
        {
            "event": "auth_check",
            "authorization": "Bearer secret-jwt",
            "access_token": "eyJ.secret",
            "password": "my-secret-password",
            "secret": "client-secret",
            "client_secret": "super-secret-value",
            "correlation_id": "corr-123",
        },
    )
    assert scrubbed["authorization"] == "[REDACTED]"
    assert scrubbed["access_token"] == "[REDACTED]"
    assert scrubbed["password"] == "[REDACTED]"
    assert scrubbed["secret"] == "[REDACTED]"
    assert scrubbed["client_secret"] == "[REDACTED]"
    assert scrubbed["correlation_id"] == "corr-123"


def test_tenant_id_validation_rejects_missing_or_mismatched_tid(
    entra_client: TestClient, mock_jwks_state: MockEntraJwksState
) -> None:
    wrong_staff_tid = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        tid=PATIENT_TENANT_ID,
        amr=["mfa"],
    )
    wrong_patient_tid = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=PATIENT_AUDIENCE,
        subject="pat-001",
        tid=STAFF_TENANT_ID,
    )
    missing_staff_tid = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience=STAFF_AUDIENCE,
        subject=DOC_OID,
        tid=None,
        amr=["mfa"],
    )
    missing_patient_tid = _sign_token(
        mock_jwks_state.patient_key_1,
        kid="patient-kid-1",
        issuer=PATIENT_ISSUER,
        audience=PATIENT_AUDIENCE,
        subject="pat-001",
        tid=None,
    )

    for bad_token in (
        wrong_staff_tid,
        wrong_patient_tid,
        missing_staff_tid,
        missing_patient_tid,
    ):
        resp = entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {bad_token}"}
        )
        assert resp.status_code == 401


def test_patient_issuer_fallback_uses_tenant_guid_and_respects_explicit_override() -> None:
    fallback_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        entra_patient_tenant_id=PATIENT_TENANT_ID,
        entra_patient_subdomain=PATIENT_SUBDOMAIN,
        entra_patient_audience=PATIENT_AUDIENCE,
    )
    assert (
        fallback_settings.resolved_patient_issuer
        == f"https://{PATIENT_TENANT_ID}.ciamlogin.com/{PATIENT_TENANT_ID}/v2.0"
    )

    explicit_issuer = "https://custom-ciam.example.org/tenant/v2.0"
    override_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="entra",
        entra_patient_tenant_id=PATIENT_TENANT_ID,
        entra_patient_subdomain=PATIENT_SUBDOMAIN,
        entra_patient_issuer=f"{explicit_issuer}/",
        entra_patient_audience=PATIENT_AUDIENCE,
    )
    assert override_settings.resolved_patient_issuer == explicit_issuer


def test_jwt_validation_logs_only_exception_class_name_without_token_leakage(
    entra_client: TestClient,
    mock_jwks_state: MockEntraJwksState,
    caplog: pytest.LogCaptureFixture,
) -> None:
    wrong_aud_token = _sign_token(
        mock_jwks_state.staff_key_1,
        kid="staff-kid-1",
        issuer=STAFF_ISSUER,
        audience="api://wrong-workforce-audience",
        subject=DOC_OID,
        amr=["mfa"],
    )
    with caplog.at_level("WARNING"):
        resp = entra_client.get(
            "/api/v1/identity/me",
            headers={"Authorization": f"Bearer {wrong_aud_token}"},
        )

    assert resp.status_code == 401
    assert resp.json()["message"] == "JWT signature or claims validation failed."
    assert any("InvalidAudienceError" in rec.message for rec in caplog.records)
    for rec in caplog.records:
        assert wrong_aud_token not in rec.message
        assert "wrong-workforce-audience" not in rec.message


def test_workforce_mfa_strict_enforcement_and_missing_subject_rejection(
    entra_client: TestClient,
    mock_jwks_state: MockEntraJwksState,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def _sign_workforce(
        *,
        subject: str | None,
        amr: list[str] | None = None,
        acrs: list[str] | None = None,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": STAFF_ISSUER,
            "aud": STAFF_AUDIENCE,
            "tid": STAFF_TENANT_ID,
            "iat": now,
            "nbf": now - 10,
            "exp": now + 300,
        }
        if subject is not None:
            payload["sub"] = subject
            payload["oid"] = subject
        if amr is not None:
            payload["amr"] = amr
        if acrs is not None:
            payload["acrs"] = acrs
        return jwt.encode(
            payload,
            mock_jwks_state.staff_key_1,
            algorithm="RS256",
            headers={"kid": "staff-kid-1"},
        )

    # 0. Missing subject -> 401
    missing_sub = _sign_workforce(subject=None, amr=["mfa"])
    assert (
        entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {missing_sub}"}
        ).status_code
        == 401
    )

    # 1. Missing amr -> 403
    missing_amr = _sign_workforce(subject=DOC_OID, amr=None)
    with caplog.at_level("WARNING"):
        r1 = entra_client.get(
            "/api/v1/identity/me", headers={"Authorization": f"Bearer {missing_amr}"}
        )
    assert r1.status_code == 403
    assert any("workforce_mfa_rejected" in rec.message for rec in caplog.records)
    caplog.clear()

    # 2. amr=["pwd"] -> 403
    pwd_only = _sign_workforce(subject=ADM_OID, amr=["pwd"])
    r2 = entra_client.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {pwd_only}"})
    assert r2.status_code == 403

    # 3. Alternative assurance claim acrs=["c1"] without "mfa" in amr -> still 403
    acrs_only = _sign_workforce(subject=DOC_OID, amr=["pwd"], acrs=["c1"])
    r3 = entra_client.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {acrs_only}"})
    assert r3.status_code == 403

    # 4. amr=["fido", "mfa"] -> 200 OK for Doctor and Admin
    doc_fido_mfa = _sign_workforce(subject=DOC_OID, amr=["fido", "mfa"])
    r4 = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {doc_fido_mfa}"}
    )
    assert r4.status_code == 200
    assert r4.json()["mfa_verified"] is True

    adm_fido_mfa = _sign_workforce(subject=ADM_OID, amr=["fido", "mfa"])
    r5 = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {adm_fido_mfa}"}
    )
    assert r5.status_code == 200
    assert r5.json()["mfa_verified"] is True

    sup_fido_mfa = _sign_workforce(subject=SUP_OID, amr=["fido", "mfa"])
    r6 = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {sup_fido_mfa}"}
    )
    assert r6.status_code == 200
    assert r6.json()["roles"] == ["SuperAdmin"]
    assert r6.json()["mfa_verified"] is True


def test_four_canonical_roles_reject_legacy_admin_and_unknown_roles() -> None:
    """Ensure exactly four canonical roles exist and legacy/unknown names fail closed."""
    from unittest.mock import MagicMock

    from app.core.security import _extract_roles
    from app.modules.identity.repository import SqlIdentityRepository
    from app.modules.identity.seed import CANONICAL_ROLE_DESCRIPTIONS

    expected = {"SuperAdmin", "HospitalAdmin", "Doctor", "Patient"}
    assert {role.value for role in RoleName} == expected
    assert {role.value for role in CANONICAL_ROLE_DESCRIPTIONS} == expected

    # Token claim helper ignores legacy "Admin" and unknown fifth roles
    assert _extract_roles({"roles": ["Admin", "PlatformSupportAdmin"]}) == frozenset()
    assert _extract_roles(
        {"roles": ["Admin", "SuperAdmin", "HospitalAdmin", "UnknownRole"]}
    ) == frozenset({RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN})

    # Repository fails closed when DB returns legacy "Admin" or unknown role names
    fake_session = MagicMock()
    fake_session.execute.return_value.scalars.return_value.all.return_value = [
        "Admin",
        "PlatformSupportAdmin",
    ]
    repo = SqlIdentityRepository(session=fake_session)
    assert repo.get_active_roles_for_user(user_id=41) == []

    fake_session.execute.return_value.scalars.return_value.all.return_value = [
        "HospitalAdmin",
        "Admin",
    ]
    assert repo.get_active_roles_for_user(user_id=41) == [RoleName.HOSPITAL_ADMIN]


def test_workforce_jwt_requires_valid_uuid_oid_while_preserving_patient_sub(
    entra_client: TestClient,
    mock_jwks_state: MockEntraJwksState,
) -> None:
    """Workforce tokens must carry a valid UUID `oid`; patient tokens still allow `sub`."""
    now = int(time.time())

    def _encode_staff(extra: dict[str, Any]) -> str:
        payload: dict[str, Any] = {
            "iss": STAFF_ISSUER,
            "aud": STAFF_AUDIENCE,
            "tid": STAFF_TENANT_ID,
            "sub": DOC_OID,
            "amr": ["mfa"],
            "iat": now,
            "nbf": now - 10,
            "exp": now + 300,
            **extra,
        }
        return jwt.encode(
            payload,
            mock_jwks_state.staff_key_1,
            algorithm="RS256",
            headers={"kid": "staff-kid-1"},
        )

    # 1. Missing oid (sub-only), null oid, empty, whitespace, malformed -> 401
    for bad_claims in (
        {},
        {"oid": None},
        {"oid": ""},
        {"oid": "   "},
        {"oid": "doc-001"},
        {"oid": "not-a-valid-guid"},
    ):
        tok = _encode_staff(bad_claims)
        resp = entra_client.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {tok}"})
        assert resp.status_code == 401
        assert tok not in resp.text

    # 2. Valid uppercase workforce oid normalizes to lowercase UUID and maps to SuperAdmin
    sup_tok = _encode_staff({"sub": "pairwise-sub", "oid": SUP_OID.upper()})
    sup_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {sup_tok}"}
    )
    assert sup_resp.status_code == 200
    assert sup_resp.json()["roles"] == ["SuperAdmin"]
    assert sup_resp.json()["mfa_verified"] is True

    # 3. Patient External ID token with `sub` only (no `oid`) continues to succeed as Patient only
    pat_tok = jwt.encode(
        {
            "iss": PATIENT_ISSUER,
            "aud": PATIENT_AUDIENCE,
            "tid": PATIENT_TENANT_ID,
            "sub": "pat-001",
            "roles": ["SuperAdmin"],  # untrusted claim ignored
            "iat": now,
            "nbf": now - 10,
            "exp": now + 300,
        },
        mock_jwks_state.patient_key_1,
        algorithm="RS256",
        headers={"kid": "patient-kid-1"},
    )
    pat_resp = entra_client.get(
        "/api/v1/identity/me", headers={"Authorization": f"Bearer {pat_tok}"}
    )
    assert pat_resp.status_code == 200
    assert pat_resp.json()["roles"] == ["Patient"]
    assert (
        entra_client.get(
            "/api/v1/reporting/admin-dashboard",
            headers={"Authorization": f"Bearer {pat_tok}"},
        ).status_code
        == 403
    )
