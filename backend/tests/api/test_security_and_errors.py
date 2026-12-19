"""API and authorization policy tests for Entra/dev auth boundaries and error envelopes."""

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser, enforce_roles
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider


def test_protected_identity_endpoint_rejects_missing_token(client: TestClient) -> None:
    response = client.get("/api/v1/identity/me")
    assert response.status_code == 401
    body = response.json()
    assert body["error"] == "authentication_failed"
    assert body["status_code"] == 401
    assert body["correlation_id"]


def test_protected_identity_endpoint_accepts_valid_local_dev_token(client: TestClient) -> None:
    response = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:doctor:doc-001:mfa"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == 1
    assert body["subject_id"] == "doc-001"
    assert body["identity_provider"] == "EntraID"
    assert body["roles"] == ["Doctor"]
    assert body["doctor_id"] == 101
    assert body["mfa_verified"] is True


def test_patient_dev_token_maps_to_entra_external_id(client: TestClient) -> None:
    response = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:patient:pat-001"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == 2
    assert body["identity_provider"] == "EntraExternalID"
    assert body["roles"] == ["Patient"]
    assert body["patient_id"] == 201


def test_doctor_without_mfa_is_denied_by_policy() -> None:
    doctor_no_mfa = AuthenticatedUser(
        subject_id="doc-002",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset({RoleName.DOCTOR}),
        mfa_verified=False,
    )
    with pytest.raises(AuthorizationError, match="MFA"):
        enforce_roles(doctor_no_mfa, {RoleName.DOCTOR})


def test_hospital_admin_without_mfa_is_denied_by_policy() -> None:
    admin_no_mfa = AuthenticatedUser(
        subject_id="adm-002",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset({RoleName.HOSPITAL_ADMIN}),
        mfa_verified=False,
    )
    with pytest.raises(AuthorizationError, match="MFA"):
        enforce_roles(admin_no_mfa, {RoleName.HOSPITAL_ADMIN})


def test_super_admin_without_mfa_is_denied_by_policy() -> None:
    super_no_mfa = AuthenticatedUser(
        subject_id="sup-002",
        identity_provider=IdentityProvider.ENTRA_ID,
        roles=frozenset({RoleName.SUPER_ADMIN}),
        mfa_verified=False,
    )
    with pytest.raises(AuthorizationError, match="MFA"):
        enforce_roles(super_no_mfa, {RoleName.SUPER_ADMIN})


def test_legacy_admin_and_unknown_dev_tokens_are_rejected(client: TestClient) -> None:
    legacy = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:admin:adm-001:mfa"},
    )
    assert legacy.status_code == 401

    unknown = client.get(
        "/api/v1/identity/me",
        headers={"Authorization": "Bearer dev:platformsupportadmin:sup-001:mfa"},
    )
    assert unknown.status_code == 401


def test_cross_role_access_is_denied() -> None:
    patient = AuthenticatedUser(
        subject_id="pat-002",
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
        roles=frozenset({RoleName.PATIENT}),
    )
    with pytest.raises(AuthorizationError):
        enforce_roles(patient, {RoleName.HOSPITAL_ADMIN})
    with pytest.raises(AuthorizationError):
        enforce_roles(patient, {RoleName.SUPER_ADMIN})
