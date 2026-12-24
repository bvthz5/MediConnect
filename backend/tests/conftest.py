"""Shared pytest fixtures for MediConnect backend API, unit, and integration tests."""

import os
from collections.abc import Generator
from dataclasses import dataclass, field

# Activate the central Microsoft Graph safety guard before any test module is collected.
os.environ.setdefault("MEDICONNECT_TEST_MODE", "1")
os.environ.setdefault("MEDICONNECT_BLOCK_LIVE_GRAPH", "1")

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError
from app.core.token_revocation import get_token_revocation_store
from app.integrations.email.circuit_breaker import clear_in_memory_circuit_breaker
from app.main import create_app
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import ProvisionPatientResult, UserAccountRecord
from app.modules.identity.schemas import AuthenticatedPrincipal, HospitalMembershipRecord
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_in_memory_circuit_breaker() -> None:
    clear_in_memory_circuit_breaker()
    store = get_token_revocation_store()
    store.configure_memory_backend(fail_closed=True)
    store.clear()


@dataclass
class InMemoryIdentityRepository:
    """Synthetic in-memory repository for deterministic unit and API security tests."""

    users: dict[tuple[str, str], UserAccountRecord] = field(default_factory=dict)
    roles: dict[int, list[RoleName]] = field(default_factory=dict)
    patient_ids: dict[int, int] = field(default_factory=dict)
    doctor_ids: dict[int, int] = field(default_factory=dict)
    hospital_memberships: dict[int, list[HospitalMembershipRecord]] = field(default_factory=dict)
    audit_events: list[dict[str, object]] = field(default_factory=list)
    consents: list[dict[str, object]] = field(default_factory=list)
    _next_user_id: int = 100
    _next_patient_id: int = 1000

    def get_user_by_external_identity(
        self, *, identity_provider: str, external_subject_id: str
    ) -> UserAccountRecord | None:
        return self.users.get((identity_provider, external_subject_id))

    def get_user_by_id(self, *, user_id: int) -> UserAccountRecord | None:
        for user in self.users.values():
            if user.user_id == user_id:
                return user
        return None

    def get_local_credential_state(self, *, user_id: int) -> tuple[bool, bool] | None:
        return None

    def get_active_roles_for_user(self, *, user_id: int) -> list[RoleName]:
        return list(self.roles.get(user_id, []))

    def get_patient_id_for_user(self, *, user_id: int) -> int | None:
        return self.patient_ids.get(user_id)

    def get_doctor_id_for_user(self, *, user_id: int) -> int | None:
        return self.doctor_ids.get(user_id)

    def get_hospital_memberships_for_user(
        self,
        *,
        user_id: int,
        roles: frozenset[RoleName],
        patient_id: int | None,
        doctor_id: int | None,
    ) -> list[HospitalMembershipRecord]:
        if RoleName.SUPER_ADMIN in roles:
            return []
        return [
            m for m in self.hospital_memberships.get(user_id, []) if m.role in roles and m.is_active
        ]

    def record_audit_event(
        self,
        *,
        actor_user_id: int | None,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        event_summary: str,
        correlation_id: str | None = None,
        hospital_id: int | None = None,
    ) -> None:
        self.audit_events.append(
            {
                "hospital_id": hospital_id,
                "actor_user_id": actor_user_id,
                "event_type": event_type,
                "entity_name": entity_name,
                "entity_id": entity_id,
                "event_summary": event_summary,
                "correlation_id": correlation_id,
            }
        )

    def provision_patient_account(
        self,
        *,
        identity_provider: str,
        external_subject_id: str,
        email: str | None,
        display_name: str,
        first_name: str,
        last_name: str,
        sms_reminders_consent: bool,
        email_reminders_consent: bool,
        correlation_id: str | None = None,
    ) -> ProvisionPatientResult:
        existing = self.get_user_by_external_identity(
            identity_provider=identity_provider,
            external_subject_id=external_subject_id,
        )
        if existing is not None:
            if existing.account_status != AccountStatus.ACTIVE.value:
                raise AuthorizationError("User account is not active.")
            principal = AuthenticatedPrincipal(
                user_id=existing.user_id,
                subject_id=existing.external_subject_id,
                identity_provider=IdentityProvider(existing.identity_provider),
                email=existing.email,
                display_name=existing.display_name,
                account_status=AccountStatus(existing.account_status),
                roles=frozenset(self.get_active_roles_for_user(user_id=existing.user_id)),
                mfa_verified=False,
                patient_id=self.get_patient_id_for_user(user_id=existing.user_id),
            )
            return ProvisionPatientResult(principal=principal, already_registered=True)

        user_id = self._next_user_id
        patient_id = self._next_patient_id
        self._next_user_id += 1
        self._next_patient_id += 1

        self.users[(identity_provider, external_subject_id)] = UserAccountRecord(
            user_id=user_id,
            identity_provider=identity_provider,
            external_subject_id=external_subject_id,
            email=email,
            display_name=display_name,
            account_status=AccountStatus.ACTIVE.value,
        )
        self.roles[user_id] = [RoleName.PATIENT]
        self.patient_ids[user_id] = patient_id
        self.consents.append(
            {
                "patient_id": patient_id,
                "first_name": first_name,
                "last_name": last_name,
                "consent_type": "PrivacyNotice",
                "policy_version": "1.0",
                "is_granted": True,
            }
        )
        if sms_reminders_consent:
            self.consents.append(
                {
                    "patient_id": patient_id,
                    "consent_type": "SmsReminders",
                    "policy_version": "1.0",
                    "is_granted": True,
                }
            )
        if email_reminders_consent:
            self.consents.append(
                {
                    "patient_id": patient_id,
                    "consent_type": "EmailReminders",
                    "policy_version": "1.0",
                    "is_granted": True,
                }
            )
        self.record_audit_event(
            actor_user_id=user_id,
            event_type="PatientRegistered",
            entity_name="Patient",
            entity_id=str(patient_id),
            event_summary="Provisioned synthetic Patient account.",
            correlation_id=correlation_id,
        )
        principal = AuthenticatedPrincipal(
            user_id=user_id,
            subject_id=external_subject_id,
            identity_provider=IdentityProvider(identity_provider),
            email=email,
            display_name=display_name,
            account_status=AccountStatus.ACTIVE,
            roles=frozenset({RoleName.PATIENT}),
            mfa_verified=False,
            patient_id=patient_id,
        )
        return ProvisionPatientResult(principal=principal, already_registered=False)


def build_default_synthetic_identity_repo() -> InMemoryIdentityRepository:
    """Create deterministic synthetic users matching dev_mock test identities."""
    repo = InMemoryIdentityRepository()
    repo.users[(IdentityProvider.ENTRA_ID.value, "doc-001")] = UserAccountRecord(
        user_id=1,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="doc-001",
        email="doc-001@mediconnect.local",
        display_name="Synthetic Doctor 001",
        account_status=AccountStatus.ACTIVE.value,
    )
    repo.roles[1] = [RoleName.DOCTOR]
    repo.doctor_ids[1] = 101

    repo.users[(IdentityProvider.ENTRA_EXTERNAL_ID.value, "pat-001")] = UserAccountRecord(
        user_id=2,
        identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
        external_subject_id="pat-001",
        email="pat-001@mediconnect.local",
        display_name="Synthetic Patient 001",
        account_status=AccountStatus.ACTIVE.value,
    )
    repo.roles[2] = [RoleName.PATIENT]
    repo.patient_ids[2] = 201

    repo.users[(IdentityProvider.ENTRA_ID.value, "adm-001")] = UserAccountRecord(
        user_id=3,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="adm-001",
        email="adm-001@mediconnect.local",
        display_name="Synthetic Hospital Admin 001",
        account_status=AccountStatus.ACTIVE.value,
    )
    repo.roles[3] = [RoleName.HOSPITAL_ADMIN]

    repo.users[(IdentityProvider.ENTRA_ID.value, "sup-001")] = UserAccountRecord(
        user_id=4,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="sup-001",
        email="sup-001@mediconnect.local",
        display_name="Synthetic Super Admin 001",
        account_status=AccountStatus.ACTIVE.value,
    )
    repo.roles[4] = [RoleName.SUPER_ADMIN]
    return repo


@pytest.fixture(autouse=True)
def _reset_token_revocation_store() -> Generator[None, None, None]:
    """Ensure revoked synthetic tokens and cached Settings never leak across test cases."""
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_in_memory_circuit_breaker() -> None:
    clear_in_memory_circuit_breaker()
    store = get_token_revocation_store()
    store.configure_memory_backend(fail_closed=True)
    store.clear()
    store = get_token_revocation_store()
    store.clear()
    yield
    store.clear()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_in_memory_circuit_breaker() -> None:
    clear_in_memory_circuit_breaker()
    store = get_token_revocation_store()
    store.configure_memory_backend(fail_closed=True)
    store.clear()


@pytest.fixture()
def test_settings() -> Settings:
    """Isolated test settings targeting a synthetic Azure SQL URL with mocked auth."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        database_provider="azure_sql",
        database_url=(
            "mssql+pyodbc://@sql-mediconnect-test.database.windows.net:1433/MediConnectTest"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        db_auth_mode="entra_default",
        db_encrypt=True,
        db_trust_server_certificate=False,
        db_auto_create=False,
        db_auto_migrate=False,
        db_auto_seed=False,
        mediconnect_bootstrap_admin_enabled=False,
        token_revocation_backend="memory",
    )


@pytest.fixture()
def identity_repo() -> InMemoryIdentityRepository:
    """Synthetic in-memory identity repository for API tests."""
    return build_default_synthetic_identity_repo()


@pytest.fixture()
def client(
    test_settings: Settings, identity_repo: InMemoryIdentityRepository
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired with deterministic test settings and synthetic identity repo."""
    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_identity_repository] = lambda: identity_repo
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()
