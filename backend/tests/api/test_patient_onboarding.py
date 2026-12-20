"""API and security tests for SDR-21 Patient Self-Service Onboarding."""

from fastapi.testclient import TestClient

from app.modules.identity.repository import UserAccountRecord
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider
from tests.conftest import InMemoryIdentityRepository


def test_new_patient_registration_and_idempotency_then_me_returns_200(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    headers = {"Authorization": "Bearer dev:patient:pat-new-001"}

    # Before onboarding, /identity/me returns 403 ACCOUNT_NOT_PROVISIONED
    before_me = client.get("/api/v1/identity/me", headers=headers)
    assert before_me.status_code == 403
    assert before_me.json()["error"] == "ACCOUNT_NOT_PROVISIONED"

    # Initial onboarding succeeds with 201 Created
    create_resp = client.post(
        "/api/v1/identity/register/patient",
        headers=headers,
        json={
            "first_name": "  Asha  ",
            "last_name": "Nair",
            "privacy_notice_accepted": True,
        },
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["already_registered"] is False
    assert body["identity_provider"] == "EntraExternalID"
    assert body["subject_id"] == "pat-new-001"
    assert body["display_name"] == "Asha Nair"
    assert body["roles"] == ["Patient"]
    assert body["account_status"] == "Active"

    # Optional SMS/Email consents must NOT be auto-granted
    patient_consents = [c for c in identity_repo.consents if c["patient_id"] == body["patient_id"]]
    assert len(patient_consents) == 1
    assert patient_consents[0]["consent_type"] == "PrivacyNotice"
    assert patient_consents[0]["policy_version"] == "1.0"
    assert patient_consents[0]["is_granted"] is True

    # Repeat call is idempotent (200 OK, same user_id/patient_id, no duplicate)
    repeat_resp = client.post(
        "/api/v1/identity/register/patient",
        headers=headers,
        json={
            "first_name": "Asha",
            "last_name": "Nair",
            "privacy_notice_accepted": True,
        },
    )
    assert repeat_resp.status_code == 200
    repeat_body = repeat_resp.json()
    assert repeat_body["already_registered"] is True
    assert repeat_body["user_id"] == body["user_id"]
    assert repeat_body["patient_id"] == body["patient_id"]

    # Subsequent /identity/me returns 200 OK
    after_me = client.get("/api/v1/identity/me", headers=headers)
    assert after_me.status_code == 200
    assert after_me.json()["patient_id"] == body["patient_id"]
    assert after_me.json()["roles"] == ["Patient"]


def test_patient_registration_rejects_unauthenticated_and_staff_tokens(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    payload = {
        "first_name": "Asha",
        "last_name": "Nair",
        "privacy_notice_accepted": True,
    }

    unauth = client.post("/api/v1/identity/register/patient", json=payload)
    assert unauth.status_code == 401

    doctor_resp = client.post(
        "/api/v1/identity/register/patient",
        headers={"Authorization": "Bearer dev:doctor:doc-001:mfa"},
        json=payload,
    )
    assert doctor_resp.status_code == 403

    admin_resp = client.post(
        "/api/v1/identity/register/patient",
        headers={"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa"},
        json=payload,
    )
    assert admin_resp.status_code == 403
    assert any(e["event_type"] == "AuthzProviderBoundaryDenied" for e in identity_repo.audit_events)


def test_patient_registration_rejects_inactive_account_and_invalid_payloads(
    client: TestClient,
    identity_repo: InMemoryIdentityRepository,
) -> None:
    identity_repo.users[(IdentityProvider.ENTRA_EXTERNAL_ID.value, "pat-disabled")] = (
        UserAccountRecord(
            user_id=77,
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id="pat-disabled",
            email="disabled@mediconnect.local",
            display_name="Disabled Patient",
            account_status=AccountStatus.DISABLED.value,
        )
    )
    identity_repo.roles[77] = [RoleName.PATIENT]

    disabled_resp = client.post(
        "/api/v1/identity/register/patient",
        headers={"Authorization": "Bearer dev:patient:pat-disabled"},
        json={
            "first_name": "Disabled",
            "last_name": "Patient",
            "privacy_notice_accepted": True,
        },
    )
    assert disabled_resp.status_code == 403

    # Missing PrivacyNotice acknowledgment -> 422
    no_consent = client.post(
        "/api/v1/identity/register/patient",
        headers={"Authorization": "Bearer dev:patient:pat-new-002"},
        json={
            "first_name": "Asha",
            "last_name": "Nair",
            "privacy_notice_accepted": False,
        },
    )
    assert no_consent.status_code == 422

    # Blank names -> 422
    blank_name = client.post(
        "/api/v1/identity/register/patient",
        headers={"Authorization": "Bearer dev:patient:pat-new-002"},
        json={
            "first_name": "   ",
            "last_name": "Nair",
            "privacy_notice_accepted": True,
        },
    )
    assert blank_name.status_code == 422

    # Spoofed role / external_subject_id / user_id -> 422 (extra="forbid")
    spoofed = client.post(
        "/api/v1/identity/register/patient",
        headers={"Authorization": "Bearer dev:patient:pat-new-002"},
        json={
            "first_name": "Asha",
            "last_name": "Nair",
            "privacy_notice_accepted": True,
            "roles": ["Admin"],
            "external_subject_id": "another-user",
        },
    )
    assert spoofed.status_code == 422
