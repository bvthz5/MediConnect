"""Unit and API tests for Hospital Configuration (/api/v1/hospital/configuration*)."""

from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app.core.config import Settings, get_settings
from app.core.dependencies import get_token_verifier
from app.core.exceptions import ConflictError, DomainValidationError
from app.core.security import TokenVerifier
from app.integrations.entra.jwks import EntraJwksProvider
from app.main import create_app
from app.modules.hospital.context import HospitalTenantRecord
from app.modules.hospital.dependencies import (
    get_hospital_repository,
    get_hospital_tenant_repository,
)
from app.modules.hospital.registry import (
    CANONICAL_CONFIG_REGISTRY,
    KEY_ADDRESS_LINE2,
    KEY_PROFILE_NAME,
    validate_canonical_key_set,
)
from app.modules.hospital.repository import HospitalConfigurationEntryRecord
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import UserAccountRecord
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.conftest import InMemoryIdentityRepository, build_default_synthetic_identity_repo
from tests.unit.test_hospital_context import FakeHospitalTenantRepository


@dataclass
class InMemoryHospitalRepository:
    """In-memory repository for deterministic tenant-scoped Hospital Configuration API tests."""

    rows: dict[tuple[int, str], HospitalConfigurationEntryRecord] = field(default_factory=dict)
    audit_events: list[dict[str, object]] = field(default_factory=list)
    simulate_conflict: bool = False
    _next_id: int = 1

    def get_canonical_entries(self, *, hospital_id: int) -> list[HospitalConfigurationEntryRecord]:
        return [
            self.rows[(hid, key)] for (hid, key) in sorted(self.rows.keys()) if hid == hospital_id
        ]

    def upsert_canonical_entries(
        self,
        *,
        hospital_id: int,
        entries: dict[str, str],
        optional_keys_to_delete: tuple[str, ...],
        actor_user_id: int | None,
        event_type: str,
        event_summary: str,
        correlation_id: str | None = None,
    ) -> list[HospitalConfigurationEntryRecord]:
        validate_canonical_key_set(list(entries.keys()) + list(optional_keys_to_delete))
        if self.simulate_conflict:
            raise ConflictError("Concurrent hospital configuration update detected. Please retry.")

        now = datetime.now(UTC).replace(tzinfo=None)
        for key, value in entries.items():
            row_key = (hospital_id, key)
            existing = self.rows.get(row_key)
            spec = CANONICAL_CONFIG_REGISTRY[key]
            if existing is not None:
                self.rows[row_key] = HospitalConfigurationEntryRecord(
                    config_id=existing.config_id,
                    config_key=key,
                    config_value=value,
                    description=spec.description,
                    updated_at=now,
                    hospital_id=hospital_id,
                )
            else:
                cid = self._next_id
                self._next_id += 1
                self.rows[row_key] = HospitalConfigurationEntryRecord(
                    config_id=cid,
                    config_key=key,
                    config_value=value,
                    description=spec.description,
                    updated_at=now,
                    hospital_id=hospital_id,
                )

        for key in optional_keys_to_delete:
            self.rows.pop((hospital_id, key), None)

        self.audit_events.append(
            {
                "hospital_id": hospital_id,
                "actor_user_id": actor_user_id,
                "event_type": event_type,
                "entity_name": "HospitalConfiguration",
                "event_summary": event_summary,
                "correlation_id": correlation_id,
            }
        )
        return self.get_canonical_entries(hospital_id=hospital_id)

    def set_activation_status(
        self,
        *,
        hospital_id: int,
        is_active: bool,
        actor_user_id: int | None,
        correlation_id: str | None = None,
    ) -> list[HospitalConfigurationEntryRecord]:
        return self.upsert_canonical_entries(
            hospital_id=hospital_id,
            entries={"hospital.configuration.is_active": "true" if is_active else "false"},
            optional_keys_to_delete=(),
            actor_user_id=actor_user_id,
            event_type=(
                "HospitalConfigurationActivated"
                if is_active
                else "HospitalConfigurationDeactivated"
            ),
            event_summary=(
                "Administrator activated hospital configuration."
                if is_active
                else "Administrator deactivated hospital configuration."
            ),
            correlation_id=correlation_id,
        )


def _valid_payload() -> dict[str, Any]:
    return {
        "profile": {
            "name": "MediConnect General Hospital",
            "registration_number": "REG-2026-001",
        },
        "contact": {
            "email": "admin@mediconnect.hospital",
            "phone": "+1 555 234 5678",
        },
        "address": {
            "line1": "100 Medical Center Pkwy",
            "line2": "Building A",
            "city": "Austin",
            "state": "TX",
            "country": "United States",
            "postal_code": "78701",
        },
    }


@pytest.fixture()
def hospital_repo() -> InMemoryHospitalRepository:
    return InMemoryHospitalRepository()


@pytest.fixture()
def hospital_client(
    test_settings: Settings,
    identity_repo: InMemoryIdentityRepository,
    hospital_repo: InMemoryHospitalRepository,
) -> Generator[TestClient, None, None]:
    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_identity_repository] = lambda: identity_repo
    application.dependency_overrides[get_hospital_repository] = lambda: hospital_repo
    application.dependency_overrides[get_hospital_tenant_repository] = lambda: (
        FakeHospitalTenantRepository(
            hospitals={
                1: HospitalTenantRecord(
                    hospital_id=1,
                    hospital_code="HOSP-A",
                    hospital_name="Hospital A",
                    hospital_status=HospitalStatus.ACTIVE,
                )
            },
            memberships={(1, 3, RoleName.HOSPITAL_ADMIN)},
        )
    )
    with TestClient(application) as client:
        yield client
    application.dependency_overrides.clear()


def test_canonical_registry_rejects_unknown_and_duplicate_keys() -> None:
    validate_canonical_key_set([KEY_PROFILE_NAME, KEY_ADDRESS_LINE2])

    with pytest.raises(DomainValidationError, match="Invalid hospital configuration keys"):
        validate_canonical_key_set(["hospital.unknown.key"])

    with pytest.raises(DomainValidationError, match="Invalid hospital configuration keys"):
        validate_canonical_key_set([KEY_PROFILE_NAME, KEY_PROFILE_NAME])


def test_empty_configuration_and_lifecycle_create_update_activate_deactivate(
    hospital_client: TestClient,
    hospital_repo: InMemoryHospitalRepository,
) -> None:
    headers = {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": "1",
    }

    # 1. Empty state
    empty_resp = hospital_client.get("/api/v1/hospital/configuration", headers=headers)
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {
        "is_configured": False,
        "is_active": False,
        "is_complete": False,
        "completion_percentage": 0,
        "missing_required_fields": [
            "hospital.profile.name",
            "hospital.profile.registration_number",
            "hospital.contact.email",
            "hospital.contact.phone",
            "hospital.address.line1",
            "hospital.address.city",
            "hospital.address.state",
            "hospital.address.country",
            "hospital.address.postal_code",
        ],
        "hospital_identity": None,
        "profile": None,
        "contact": None,
        "address": None,
        "last_updated_at": None,
    }

    # Activating or deactivating before creation fails safely
    assert (
        hospital_client.post("/api/v1/hospital/configuration/activate", headers=headers).status_code
        == 422
    )
    assert (
        hospital_client.post(
            "/api/v1/hospital/configuration/deactivate", headers=headers
        ).status_code
        == 404
    )

    # 2. Validate endpoint (does not persist)
    val_resp = hospital_client.post(
        "/api/v1/hospital/configuration/validate",
        headers=headers,
        json=_valid_payload(),
    )
    assert val_resp.status_code == 200
    assert val_resp.json() == {"valid": True, "is_complete": True, "errors": []}
    assert hospital_repo.rows == {}

    # 3. Create configuration via PUT
    create_resp = hospital_client.put(
        "/api/v1/hospital/configuration",
        headers=headers,
        json=_valid_payload(),
    )
    assert create_resp.status_code == 200
    created = create_resp.json()
    assert created["is_configured"] is True
    assert created["is_complete"] is True
    assert created["is_active"] is False
    assert created["profile"]["name"] == "MediConnect General Hospital"
    assert created["contact"]["email"] == "admin@mediconnect.hospital"
    assert created["address"]["line2"] == "Building A"
    assert hospital_repo.audit_events[-1]["event_type"] == "HospitalConfigurationCreated"

    # 4. Activate configuration
    act_resp = hospital_client.post("/api/v1/hospital/configuration/activate", headers=headers)
    assert act_resp.status_code == 200
    assert act_resp.json()["is_active"] is True
    assert hospital_repo.audit_events[-1]["event_type"] == "HospitalConfigurationActivated"

    # 5. Update configuration (clear optional line2; is_active stays True)
    updated_payload = _valid_payload()
    updated_payload["profile"]["name"] = "MediConnect Specialty Medical Center"
    updated_payload["address"]["line2"] = None
    upd_resp = hospital_client.put(
        "/api/v1/hospital/configuration",
        headers=headers,
        json=updated_payload,
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["profile"]["name"] == "MediConnect Specialty Medical Center"
    assert upd_resp.json()["address"]["line2"] is None
    assert upd_resp.json()["is_active"] is True
    assert (1, KEY_ADDRESS_LINE2) not in hospital_repo.rows
    assert hospital_repo.audit_events[-1]["event_type"] == "HospitalConfigurationUpdated"

    # 6. Deactivate configuration
    deact_resp = hospital_client.post("/api/v1/hospital/configuration/deactivate", headers=headers)
    assert deact_resp.status_code == 200
    assert deact_resp.json()["is_active"] is False
    assert hospital_repo.audit_events[-1]["event_type"] == "HospitalConfigurationDeactivated"


def test_validation_rejects_invalid_email_phone_missing_and_unknown_fields(
    hospital_client: TestClient,
    hospital_repo: InMemoryHospitalRepository,
) -> None:
    headers = {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": "1",
    }

    # Invalid email
    bad_email = _valid_payload()
    bad_email["contact"]["email"] = "not-an-email"
    assert (
        hospital_client.put(
            "/api/v1/hospital/configuration", headers=headers, json=bad_email
        ).status_code
        == 422
    )

    # Invalid phone
    bad_phone = _valid_payload()
    bad_phone["contact"]["phone"] = "abc-123"
    assert (
        hospital_client.put(
            "/api/v1/hospital/configuration", headers=headers, json=bad_phone
        ).status_code
        == 422
    )

    # Missing required field
    missing_city = _valid_payload()
    del missing_city["address"]["city"]
    assert (
        hospital_client.put(
            "/api/v1/hospital/configuration", headers=headers, json=missing_city
        ).status_code
        == 422
    )

    # Unknown extra field rejected
    unknown_field = _valid_payload()
    unknown_field["unexpected_key"] = "hack"
    assert (
        hospital_client.put(
            "/api/v1/hospital/configuration", headers=headers, json=unknown_field
        ).status_code
        == 422
    )

    # Verify nothing was partially persisted
    assert hospital_repo.rows == {}


def test_concurrent_update_conflict_returns_409(
    hospital_client: TestClient,
    hospital_repo: InMemoryHospitalRepository,
) -> None:
    headers = {
        "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
        "X-Hospital-ID": "1",
    }
    hospital_repo.simulate_conflict = True
    resp = hospital_client.put(
        "/api/v1/hospital/configuration",
        headers=headers,
        json=_valid_payload(),
    )
    assert resp.status_code == 409


def test_hospital_configuration_authorization_and_mfa_enforcement(
    hospital_client: TestClient,
    test_settings: Settings,
    hospital_repo: InMemoryHospitalRepository,
) -> None:
    # Unauthenticated
    assert hospital_client.get("/api/v1/hospital/configuration").status_code == 401

    # Admin without MFA
    assert (
        hospital_client.get(
            "/api/v1/hospital/configuration",
            headers={"Authorization": "Bearer dev:hospitaladmin:adm-001"},
        ).status_code
        == 403
    )

    # Doctor with MFA
    assert (
        hospital_client.put(
            "/api/v1/hospital/configuration",
            headers={"Authorization": "Bearer dev:doctor:doc-001:mfa"},
            json=_valid_payload(),
        ).status_code
        == 403
    )

    # Patient
    assert (
        hospital_client.post(
            "/api/v1/hospital/configuration/activate",
            headers={"Authorization": "Bearer dev:patient:pat-001"},
        ).status_code
        == 403
    )

    # Inactive Admin
    repo = build_default_synthetic_identity_repo()
    repo.users[(IdentityProvider.ENTRA_ID.value, "adm-inactive")] = UserAccountRecord(
        user_id=77,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="adm-inactive",
        email="inactive@mediconnect.local",
        display_name="Inactive Admin",
        account_status=AccountStatus.DISABLED.value,
    )
    repo.roles[77] = [RoleName.HOSPITAL_ADMIN]
    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_identity_repository] = lambda: repo
    app.dependency_overrides[get_hospital_repository] = lambda: hospital_repo
    with TestClient(app) as client:
        assert (
            client.get(
                "/api/v1/hospital/configuration",
                headers={"Authorization": "Bearer dev:hospitaladmin:adm-inactive:mfa"},
            ).status_code
            == 403
        )
    app.dependency_overrides.clear()

    # Invalid JWT in entra mode
    entra_settings = test_settings.model_copy(
        update={
            "auth_mode": "entra",
            "dev_auth_allow_insecure_local": False,
            "entra_staff_tenant_id": "0fce2308-ea37-48d6-9489-e2f6db9686ca",
            "entra_staff_client_id": "4103395f-96a3-4b31-98ba-3af1b69ddfc8",
            "entra_staff_audience": "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8",
        }
    )
    entra_app = create_app(settings=entra_settings)
    entra_app.dependency_overrides[get_settings] = lambda: entra_settings
    entra_app.dependency_overrides[get_identity_repository] = lambda: repo
    entra_app.dependency_overrides[get_hospital_repository] = lambda: hospital_repo
    with TestClient(entra_app) as client:
        assert (
            client.get(
                "/api/v1/hospital/configuration",
                headers={"Authorization": "Bearer invalid-jwt"},
            ).status_code
            == 401
        )
    entra_app.dependency_overrides.clear()


def _call_endpoint(
    client: TestClient,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
) -> int:
    if method == "GET":
        response = client.get(path, headers=headers)
    elif method == "PUT":
        response = client.put(path, headers=headers, json=_valid_payload())
    elif path.endswith("/validate"):
        response = client.post(path, headers=headers, json=_valid_payload())
    else:
        response = client.post(path, headers=headers)
    return int(response.status_code)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/hospital/configuration"),
        ("PUT", "/api/v1/hospital/configuration"),
        ("POST", "/api/v1/hospital/configuration/validate"),
        ("POST", "/api/v1/hospital/configuration/activate"),
        ("POST", "/api/v1/hospital/configuration/deactivate"),
    ],
)
def test_all_five_endpoints_enforce_auth_roles_mfa_and_expired_jwt(
    method: str,
    path: str,
    test_settings: Settings,
    hospital_repo: InMemoryHospitalRepository,
) -> None:
    repo = build_default_synthetic_identity_repo()
    repo.users[(IdentityProvider.ENTRA_ID.value, "adm-disabled")] = UserAccountRecord(
        user_id=88,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="adm-disabled",
        email="disabled@mediconnect.local",
        display_name="Disabled Admin",
        account_status=AccountStatus.DISABLED.value,
    )
    repo.roles[88] = [RoleName.HOSPITAL_ADMIN]

    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_identity_repository] = lambda: repo
    app.dependency_overrides[get_hospital_repository] = lambda: hospital_repo
    with TestClient(app) as client:
        # Missing token -> 401
        assert _call_endpoint(client, method, path) == 401
        # Admin without MFA -> 403
        assert (
            _call_endpoint(
                client, method, path, headers={"Authorization": "Bearer dev:hospitaladmin:adm-001"}
            )
            == 403
        )
        # Doctor with MFA -> 403
        assert (
            _call_endpoint(
                client, method, path, headers={"Authorization": "Bearer dev:doctor:doc-001:mfa"}
            )
            == 403
        )
        # Patient -> 403
        assert (
            _call_endpoint(
                client, method, path, headers={"Authorization": "Bearer dev:patient:pat-001"}
            )
            == 403
        )
        # SuperAdmin with MFA -> 403 (must not implicitly inherit HospitalAdmin permissions)
        assert (
            _call_endpoint(
                client,
                method,
                path,
                headers={"Authorization": "Bearer dev:superadmin:sup-001:mfa"},
            )
            == 403
        )
        # Inactive HospitalAdmin -> 403
        assert (
            _call_endpoint(
                client,
                method,
                path,
                headers={"Authorization": "Bearer dev:hospitaladmin:adm-disabled:mfa"},
            )
            == 403
        )
    app.dependency_overrides.clear()

    # Expired RS256 JWT in Entra mode -> 401 across all 5 endpoints
    import json
    import time

    tenant_id = "0fce2308-ea37-48d6-9489-e2f6db9686ca"
    issuer = f"https://login.microsoftonline.com/{tenant_id}/v2.0"
    audience = "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8"
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "hc4-kid"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"

    expired_token = jwt.encode(
        {
            "iss": issuer,
            "aud": audience,
            "tid": tenant_id,
            "oid": "adm-001",
            "sub": "adm-001",
            "amr": ["pwd", "mfa"],
            "iat": int(time.time()) - 7200,
            "nbf": int(time.time()) - 7200,
            "exp": int(time.time()) - 3600,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "hc4-kid"},
    )

    entra_settings = test_settings.model_copy(
        update={
            "auth_mode": "entra",
            "dev_auth_allow_insecure_local": False,
            "entra_staff_tenant_id": tenant_id,
            "entra_staff_client_id": "4103395f-96a3-4b31-98ba-3af1b69ddfc8",
            "entra_staff_audience": audience,
            "entra_staff_issuer": issuer,
            "entra_staff_jwks_url": "https://login.microsoftonline.com/mock/keys",
        }
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"keys": [jwk]}))
    jwks_provider = EntraJwksProvider(
        cache_ttl_seconds=300,
        client_factory=lambda: httpx.AsyncClient(transport=transport),
    )
    verifier = TokenVerifier(settings=entra_settings, jwks_provider=jwks_provider)

    entra_app = create_app(settings=entra_settings)
    entra_app.dependency_overrides[get_settings] = lambda: entra_settings
    entra_app.dependency_overrides[get_token_verifier] = lambda: verifier
    entra_app.dependency_overrides[get_identity_repository] = lambda: repo
    entra_app.dependency_overrides[get_hospital_repository] = lambda: hospital_repo
    with TestClient(entra_app) as client:
        assert (
            _call_endpoint(
                client, method, path, headers={"Authorization": f"Bearer {expired_token}"}
            )
            == 401
        )
        assert (
            _call_endpoint(
                client, method, path, headers={"Authorization": "Bearer malformed.jwt.token"}
            )
            == 401
        )
    entra_app.dependency_overrides.clear()
