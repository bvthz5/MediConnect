"""API and security tests for Phase 5 Patient Profile & Consent Management."""

from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import UserAccountRecord
from app.modules.patient.dependencies import get_patient_repository
from app.modules.patient.repository import PatientConsentRecord, PatientProfileRecord
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider
from app.shared.utilities.datetime_utils import utc_now
from tests.conftest import InMemoryIdentityRepository, build_default_synthetic_identity_repo


@dataclass
class InMemoryPatientRepository:
    """Synthetic in-memory repository for Patient Profile & Consent API tests."""

    profiles: dict[int, PatientProfileRecord] = field(default_factory=dict)
    consents: dict[int, list[PatientConsentRecord]] = field(default_factory=dict)
    access_logs: list[dict[str, object]] = field(default_factory=list)
    audit_events: list[dict[str, object]] = field(default_factory=list)
    _next_consent_id: int = 1

    def get_profile_and_log_view(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
    ) -> PatientProfileRecord:
        profile = self.profiles.get(patient_id)
        if profile is None or not profile.is_active:
            raise NotFoundError("Active patient profile was not found.")
        self.access_logs.append(
            {
                "patient_id": patient_id,
                "actor_user_id": actor_user_id,
                "actor_role": actor_role,
                "resource_type": "PatientProfile",
                "access_action": "View",
                "source_ip": source_ip,
            }
        )
        return profile

    def update_profile_and_log(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
        correlation_id: str | None,
        fields_to_update: dict[str, object],
    ) -> PatientProfileRecord:
        existing = self.profiles.get(patient_id)
        if existing is None or not existing.is_active:
            raise NotFoundError("Active patient profile was not found.")
        updated = PatientProfileRecord(
            patient_id=existing.patient_id,
            user_id=existing.user_id,
            first_name=str(fields_to_update.get("first_name", existing.first_name)),
            last_name=str(fields_to_update.get("last_name", existing.last_name)),
            date_of_birth=fields_to_update.get("date_of_birth", existing.date_of_birth),  # type: ignore[arg-type]
            phone=fields_to_update.get("phone", existing.phone),  # type: ignore[arg-type]
            is_active=existing.is_active,
            created_at=existing.created_at,
            updated_at=utc_now(),
        )
        self.profiles[patient_id] = updated
        self.access_logs.append(
            {
                "patient_id": patient_id,
                "actor_user_id": actor_user_id,
                "actor_role": actor_role,
                "resource_type": "PatientProfile",
                "access_action": "Update",
                "source_ip": source_ip,
            }
        )
        self.audit_events.append(
            {
                "actor_user_id": actor_user_id,
                "event_type": "PatientProfileUpdated",
                "entity_name": "Patient",
                "entity_id": str(patient_id),
                "event_summary": (
                    f"Patient updated profile fields: {', '.join(sorted(fields_to_update.keys()))}."
                ),
                "correlation_id": correlation_id,
            }
        )
        return updated

    def get_consents_and_log_view(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
    ) -> list[PatientConsentRecord]:
        if patient_id not in self.profiles:
            raise NotFoundError("Active patient profile was not found.")
        self.access_logs.append(
            {
                "patient_id": patient_id,
                "actor_user_id": actor_user_id,
                "actor_role": actor_role,
                "resource_type": "PatientConsent",
                "access_action": "View",
                "source_ip": source_ip,
            }
        )
        return list(reversed(self.consents.get(patient_id, [])))

    def append_consents_and_log(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
        correlation_id: str | None,
        policy_version: str,
        consent_updates: list[tuple[str, bool]],
    ) -> list[PatientConsentRecord]:
        if patient_id not in self.profiles:
            raise NotFoundError("Active patient profile was not found.")
        bucket = self.consents.setdefault(patient_id, [])
        for consent_type, is_granted in consent_updates:
            bucket.append(
                PatientConsentRecord(
                    consent_id=self._next_consent_id,
                    patient_id=patient_id,
                    consent_type=consent_type,
                    policy_version=policy_version,
                    is_granted=is_granted,
                    recorded_at=utc_now(),
                )
            )
            self._next_consent_id += 1

        self.access_logs.append(
            {
                "patient_id": patient_id,
                "actor_user_id": actor_user_id,
                "actor_role": actor_role,
                "resource_type": "PatientConsent",
                "access_action": "Update",
                "source_ip": source_ip,
            }
        )
        self.audit_events.append(
            {
                "actor_user_id": actor_user_id,
                "event_type": "PatientConsentUpdated",
                "entity_name": "PatientConsent",
                "entity_id": str(patient_id),
                "event_summary": f"Appended consent decision(s) v{policy_version}.",
                "correlation_id": correlation_id,
            }
        )
        return list(reversed(bucket))


@pytest.fixture()
def patient_test_env(
    test_settings: Settings,
) -> Generator[
    tuple[TestClient, InMemoryIdentityRepository, InMemoryPatientRepository], None, None
]:
    id_repo = build_default_synthetic_identity_repo()
    id_repo.users[(IdentityProvider.ENTRA_EXTERNAL_ID.value, "pat-002")] = UserAccountRecord(
        user_id=4,
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
        external_subject_id="pat-002",
        email="pat-002@mediconnect.local",
        display_name="Synthetic Patient 002",
        account_status=AccountStatus.ACTIVE.value,
    )
    id_repo.roles[4] = [RoleName.PATIENT]
    id_repo.patient_ids[4] = 202

    now: datetime = utc_now()
    pat_repo = InMemoryPatientRepository()
    pat_repo.profiles[201] = PatientProfileRecord(
        patient_id=201,
        user_id=2,
        first_name="Asha",
        last_name="Nair",
        date_of_birth=None,
        phone=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    pat_repo.profiles[202] = PatientProfileRecord(
        patient_id=202,
        user_id=4,
        first_name="Rohan",
        last_name="Verma",
        date_of_birth=date(1990, 5, 10),
        phone="+919876543210",
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    pat_repo.consents[201] = [
        PatientConsentRecord(
            consent_id=900,
            patient_id=201,
            consent_type="PrivacyNotice",
            policy_version="1.0",
            is_granted=True,
            recorded_at=now,
        )
    ]

    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_identity_repository] = lambda: id_repo
    app.dependency_overrides[get_patient_repository] = lambda: pat_repo
    with TestClient(app) as client:
        yield client, id_repo, pat_repo
    app.dependency_overrides.clear()


def test_patient_profile_read_update_and_access_logging(
    patient_test_env: tuple[TestClient, InMemoryIdentityRepository, InMemoryPatientRepository],
) -> None:
    client, _id_repo, pat_repo = patient_test_env
    headers = {"Authorization": "Bearer dev:patient:pat-001"}

    get_resp = client.get("/api/v1/patients/me", headers=headers)
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["patient_id"] == 201
    assert body["first_name"] == "Asha"
    assert "national_id" not in body
    assert pat_repo.access_logs[-1]["access_action"] == "View"

    patch_resp = client.patch(
        "/api/v1/patients/me",
        headers=headers,
        json={
            "first_name": "  Asha  ",
            "date_of_birth": "1994-08-15",
            "phone": "+91 98765 43210",
        },
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["date_of_birth"] == "1994-08-15"
    assert updated["phone"] == "+91 98765 43210"
    assert pat_repo.access_logs[-1]["access_action"] == "Update"
    assert pat_repo.audit_events[-1]["event_type"] == "PatientProfileUpdated"
    assert "+91 98765 43210" not in str(pat_repo.audit_events[-1]["event_summary"])
    assert "1994-08-15" not in str(pat_repo.audit_events[-1]["event_summary"])

    # Patient 2 sees only Patient 202 (never 201)
    pat2_resp = client.get(
        "/api/v1/patients/me", headers={"Authorization": "Bearer dev:patient:pat-002"}
    )
    assert pat2_resp.status_code == 200
    assert pat2_resp.json()["patient_id"] == 202


def test_patient_profile_validation_and_role_restrictions(
    patient_test_env: tuple[TestClient, InMemoryIdentityRepository, InMemoryPatientRepository],
) -> None:
    client, _id_repo, _pat_repo = patient_test_env
    pat_headers = {"Authorization": "Bearer dev:patient:pat-001"}

    # Invalid DOB (future) and invalid phone
    assert (
        client.patch(
            "/api/v1/patients/me",
            headers=pat_headers,
            json={"date_of_birth": "2099-01-01"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/v1/patients/me",
            headers=pat_headers,
            json={"phone": "invalid-phone"},
        ).status_code
        == 422
    )
    # Empty body -> 422
    assert client.patch("/api/v1/patients/me", headers=pat_headers, json={}).status_code == 422

    # Unexpected / protected fields -> 422
    for bad_payload in (
        {"first_name": "X", "patient_id": 202},
        {"first_name": "X", "user_id": 99},
        {"first_name": "X", "national_id": "ABC123456"},
        {"first_name": "X", "roles": ["Admin"]},
        {"first_name": "X", "account_status": "Disabled"},
    ):
        assert (
            client.patch("/api/v1/patients/me", headers=pat_headers, json=bad_payload).status_code
            == 422
        )

    # Unauthenticated -> 401; Doctor & Admin -> 403
    assert client.get("/api/v1/patients/me").status_code == 401
    for staff_token in (
        "dev:doctor:doc-001:mfa",
        "dev:hospitaladmin:adm-001:mfa",
        "dev:superadmin:sup-001:mfa",
    ):
        staff_headers = {"Authorization": f"Bearer {staff_token}"}
        assert client.get("/api/v1/patients/me", headers=staff_headers).status_code == 403
        assert (
            client.patch(
                "/api/v1/patients/me", headers=staff_headers, json={"first_name": "X"}
            ).status_code
            == 403
        )
        assert client.get("/api/v1/patients/me/consents", headers=staff_headers).status_code == 403
        assert (
            client.put(
                "/api/v1/patients/me/consents",
                headers=staff_headers,
                json={"sms_reminders_consent": True},
            ).status_code
            == 403
        )


def test_patient_consent_append_only_history_and_withdrawal(
    patient_test_env: tuple[TestClient, InMemoryIdentityRepository, InMemoryPatientRepository],
) -> None:
    client, _id_repo, pat_repo = patient_test_env
    headers = {"Authorization": "Bearer dev:patient:pat-001"}

    # Initial read: PrivacyNotice only
    r0 = client.get("/api/v1/patients/me/consents", headers=headers)
    assert r0.status_code == 200
    assert r0.json()["current_preferences"] == {"PrivacyNotice": True}
    assert len(r0.json()["history"]) == 1

    # Grant SMS & Email reminders
    r1 = client.put(
        "/api/v1/patients/me/consents",
        headers=headers,
        json={"sms_reminders_consent": True, "email_reminders_consent": True},
    )
    assert r1.status_code == 200
    assert r1.json()["current_preferences"] == {
        "PrivacyNotice": True,
        "SmsReminders": True,
        "EmailReminders": True,
    }
    assert len(r1.json()["history"]) == 3

    # Withdraw SMS reminders -> appends new row, preserves prior True row
    r2 = client.put(
        "/api/v1/patients/me/consents",
        headers=headers,
        json={"sms_reminders_consent": False},
    )
    assert r2.status_code == 200
    assert r2.json()["current_preferences"] == {
        "PrivacyNotice": True,
        "SmsReminders": False,
        "EmailReminders": True,
    }
    assert len(r2.json()["history"]) == 4
    sms_history = [h for h in r2.json()["history"] if h["consent_type"] == "SmsReminders"]
    assert [h["is_granted"] for h in sms_history] == [False, True]
    assert pat_repo.audit_events[-1]["event_type"] == "PatientConsentUpdated"
