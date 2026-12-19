"""Non-database unit and FastAPI API tests for M2.2B HospitalContext foundation."""

from dataclasses import FrozenInstanceError
from typing import Annotated
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import (
    AuthorizationError,
    DomainValidationError,
    ServiceUnavailableError,
    register_exception_handlers,
)
from app.core.telemetry import SecurityEventName
from app.database.session import get_db_session
from app.modules.hospital.context import (
    HospitalContext,
    HospitalContextService,
    HospitalTenantRecord,
)
from app.modules.hospital.dependencies import (
    get_hospital_tenant_repository,
    require_doctor_hospital_context,
    require_hospital_admin_context,
    require_hospital_context,
    require_hospital_roles,
    require_patient_hospital_context,
)
from app.modules.identity.dependencies import get_current_principal
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider


class FakeHospitalTenantRepository:
    """In-memory tenant repository for deterministic non-DB tests."""

    def __init__(
        self,
        *,
        hospitals: dict[int, HospitalTenantRecord] | None = None,
        memberships: set[tuple[int, int, RoleName]] | None = None,
        active_doctors: set[tuple[int, int]] | None = None,
        active_patients: set[tuple[int, int]] | None = None,
        raise_on_hospital_lookup: Exception | None = None,
        raise_on_membership_lookup: Exception | None = None,
    ) -> None:
        self.hospitals = hospitals or {}
        self.memberships = memberships or set()
        self.active_doctors = active_doctors or set()
        self.active_patients = active_patients or set()
        self.raise_on_hospital_lookup = raise_on_hospital_lookup
        self.raise_on_membership_lookup = raise_on_membership_lookup
        self.lookup_calls: list[int] = []

    def get_hospital_by_id(self, hospital_id: int) -> HospitalTenantRecord | None:
        self.lookup_calls.append(hospital_id)
        if self.raise_on_hospital_lookup is not None:
            raise self.raise_on_hospital_lookup
        return self.hospitals.get(hospital_id)

    def has_active_membership(self, *, hospital_id: int, user_id: int, role_name: RoleName) -> bool:
        if self.raise_on_membership_lookup is not None:
            raise self.raise_on_membership_lookup
        return (hospital_id, user_id, role_name) in self.memberships

    def has_active_hospital_doctor(self, *, hospital_id: int, doctor_id: int) -> bool:
        if self.raise_on_membership_lookup is not None:
            raise self.raise_on_membership_lookup
        return (hospital_id, doctor_id) in self.active_doctors

    def has_active_hospital_patient(self, *, hospital_id: int, patient_id: int) -> bool:
        if self.raise_on_membership_lookup is not None:
            raise self.raise_on_membership_lookup
        return (hospital_id, patient_id) in self.active_patients


def _make_principal(
    *,
    user_id: int = 10,
    roles: frozenset[RoleName],
    mfa_verified: bool = True,
    account_status: AccountStatus = AccountStatus.ACTIVE,
    doctor_id: int | None = None,
    patient_id: int | None = None,
) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=user_id,
        subject_id=str(uuid4()),
        identity_provider=(
            IdentityProvider.ENTRA_EXTERNAL_ID
            if RoleName.PATIENT in roles
            else IdentityProvider.ENTRA_ID
        ),
        email="user@mediconnect.invalid",
        display_name="Test User",
        account_status=account_status,
        roles=roles,
        mfa_verified=mfa_verified,
        doctor_id=doctor_id,
        patient_id=patient_id,
    )


def _active_hospital(hospital_id: int = 1, code: str = "HOSP-A") -> HospitalTenantRecord:
    return HospitalTenantRecord(
        hospital_id=hospital_id,
        hospital_code=code,
        hospital_name=f"Hospital {code}",
        hospital_status=HospitalStatus.ACTIVE,
    )


def test_hospital_context_is_immutable() -> None:
    ctx = HospitalContext(
        hospital_id=1,
        hospital_code="HOSP-A",
        user_id=10,
        effective_role=RoleName.HOSPITAL_ADMIN,
    )
    with pytest.raises(FrozenInstanceError):
        ctx.hospital_id = 2  # type: ignore[misc]


def test_valid_hospital_admin_resolves_context() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1, "HOSP-A")},
        memberships={(1, 10, RoleName.HOSPITAL_ADMIN)},
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}))

    ctx = service.resolve_context(principal=principal, raw_hospital_id="1")

    assert ctx.hospital_id == 1
    assert ctx.hospital_code == "HOSP-A"
    assert ctx.user_id == 10
    assert ctx.effective_role == RoleName.HOSPITAL_ADMIN
    assert ctx.doctor_id is None
    assert ctx.patient_id is None


def test_valid_doctor_resolves_context() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1, "HOSP-A")},
        memberships={(1, 20, RoleName.DOCTOR)},
        active_doctors={(1, 200)},
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=20, roles=frozenset({RoleName.DOCTOR}), doctor_id=200)

    ctx = service.resolve_context(principal=principal, raw_hospital_id="1")

    assert ctx.hospital_id == 1
    assert ctx.effective_role == RoleName.DOCTOR
    assert ctx.doctor_id == 200


def test_valid_patient_resolves_context() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1, "HOSP-A")},
        active_patients={(1, 300)},
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=30, roles=frozenset({RoleName.PATIENT}), patient_id=300)

    ctx = service.resolve_context(principal=principal, raw_hospital_id="1")

    assert ctx.hospital_id == 1
    assert ctx.effective_role == RoleName.PATIENT
    assert ctx.patient_id == 300


def test_superadmin_is_rejected_from_hospital_context_and_emits_telemetry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[tuple[SecurityEventName, dict[str, object]]] = []

    def _capture(event_name: SecurityEventName, **kwargs: object) -> None:
        captured.append((event_name, kwargs))

    monkeypatch.setattr("app.modules.hospital.context.emit_security_event", _capture)
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1, "HOSP-A")},
        memberships={(1, 99, RoleName.SUPER_ADMIN)},
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=99, roles=frozenset({RoleName.SUPER_ADMIN}))

    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=principal, raw_hospital_id="1")

    assert repo.lookup_calls == []
    assert any(
        event_name == SecurityEventName.AUTHZ_SUPERADMIN_CLINICAL_DENIED
        and kwargs.get("reason_code") == "superadmin_hospital_context_denied"
        for event_name, kwargs in captured
    )


@pytest.mark.parametrize("raw_header", [None, "", "   ", "abc", "1.5", "+1", "0", "-1", "-42"])
def test_missing_or_invalid_hospital_id_header_rejected_before_db(
    raw_header: str | None,
) -> None:
    repo = FakeHospitalTenantRepository(hospitals={1: _active_hospital(1)})
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}))

    with pytest.raises(DomainValidationError):
        service.resolve_context(principal=principal, raw_hospital_id=raw_header)

    assert repo.lookup_calls == []


def test_non_existent_hospital_raises_uniform_authorization_error() -> None:
    repo = FakeHospitalTenantRepository(hospitals={1: _active_hospital(1)})
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}))

    with pytest.raises(AuthorizationError) as exc:
        service.resolve_context(principal=principal, raw_hospital_id="999")
    assert exc.value.error_code == "hospital_access_denied"


@pytest.mark.parametrize(
    "hospital_status",
    [HospitalStatus.PENDING, HospitalStatus.SUSPENDED, HospitalStatus.INACTIVE],
)
def test_inactive_hospital_rejected(hospital_status: HospitalStatus) -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={
            2: HospitalTenantRecord(
                hospital_id=2,
                hospital_code="HOSP-B",
                hospital_name="Hospital B",
                hospital_status=hospital_status,
            )
        },
        memberships={(2, 10, RoleName.HOSPITAL_ADMIN)},
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}))

    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=principal, raw_hospital_id="2")


def test_cross_hospital_membership_denied() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={
            1: _active_hospital(1, "HOSP-A"),
            2: _active_hospital(2, "HOSP-B"),
        },
        memberships={(1, 10, RoleName.HOSPITAL_ADMIN)},
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}))

    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=principal, raw_hospital_id="2")


def test_doctor_without_active_hospital_doctor_row_denied() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1)},
        memberships={(1, 20, RoleName.DOCTOR)},
        active_doctors=set(),
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=20, roles=frozenset({RoleName.DOCTOR}), doctor_id=200)

    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=principal, raw_hospital_id="1")


def test_patient_without_active_hospital_patient_row_denied() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1)},
        active_patients=set(),
    )
    service = HospitalContextService(repo)
    principal = _make_principal(user_id=30, roles=frozenset({RoleName.PATIENT}), patient_id=300)

    with pytest.raises(AuthorizationError):
        service.resolve_context(principal=principal, raw_hospital_id="1")


def test_repository_failure_fails_closed_with_service_unavailable() -> None:
    principal = _make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}))

    membership_fail_repo = FakeHospitalTenantRepository(
        raise_on_membership_lookup=SQLAlchemyError("connection lost"),
    )
    with pytest.raises(ServiceUnavailableError):
        HospitalContextService(membership_fail_repo).resolve_context(
            principal=principal, raw_hospital_id="1"
        )

    hospital_fail_repo = FakeHospitalTenantRepository(
        memberships={(1, 10, RoleName.HOSPITAL_ADMIN)},
        raise_on_hospital_lookup=SQLAlchemyError("connection lost"),
    )
    with pytest.raises(ServiceUnavailableError):
        HospitalContextService(hospital_fail_repo).resolve_context(
            principal=principal, raw_hospital_id="1"
        )


def _build_test_app(
    *,
    principal: AuthenticatedPrincipal,
    repo: FakeHospitalTenantRepository,
) -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_hospital_tenant_repository] = lambda: repo
    app.dependency_overrides[get_db_session] = lambda: MagicMock()

    @app.get("/tenant/any")
    def _any_tenant(
        ctx: Annotated[HospitalContext, Depends(require_hospital_context)],
    ) -> dict[str, object]:
        return {
            "hospital_id": ctx.hospital_id,
            "hospital_code": ctx.hospital_code,
            "user_id": ctx.user_id,
            "effective_role": ctx.effective_role.value,
        }

    @app.get("/tenant/admin")
    def _admin_tenant(
        ctx: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    ) -> dict[str, object]:
        return {"hospital_id": ctx.hospital_id, "role": ctx.effective_role.value}

    @app.get("/tenant/doctor")
    def _doctor_tenant(
        ctx: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    ) -> dict[str, object]:
        return {"hospital_id": ctx.hospital_id, "doctor_id": ctx.doctor_id}

    @app.get("/tenant/patient")
    def _patient_tenant(
        ctx: Annotated[HospitalContext, Depends(require_patient_hospital_context)],
    ) -> dict[str, object]:
        return {"hospital_id": ctx.hospital_id, "patient_id": ctx.patient_id}

    staff_dep = require_hospital_roles(RoleName.HOSPITAL_ADMIN, RoleName.DOCTOR)

    @app.get("/tenant/staff")
    def _staff_tenant(
        ctx: Annotated[HospitalContext, Depends(staff_dep)],
    ) -> dict[str, object]:
        return {"hospital_id": ctx.hospital_id, "role": ctx.effective_role.value}

    return app


def test_api_hospital_context_end_to_end_with_dependency_overrides() -> None:
    repo = FakeHospitalTenantRepository(
        hospitals={1: _active_hospital(1, "HOSP-A"), 2: _active_hospital(2, "HOSP-B")},
        memberships={(1, 10, RoleName.HOSPITAL_ADMIN), (1, 20, RoleName.DOCTOR)},
        active_doctors={(1, 200)},
        active_patients={(1, 300)},
    )

    admin_client = TestClient(
        _build_test_app(
            principal=_make_principal(user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN})),
            repo=repo,
        )
    )
    assert admin_client.get("/tenant/any", headers={"X-Hospital-ID": "1"}).status_code == 200
    assert admin_client.get("/tenant/admin", headers={"X-Hospital-ID": "1"}).status_code == 200
    assert admin_client.get("/tenant/staff", headers={"X-Hospital-ID": "1"}).status_code == 200
    assert admin_client.get("/tenant/any", headers={"X-Hospital-ID": "2"}).status_code == 403
    assert admin_client.get("/tenant/any").status_code == 422
    assert admin_client.get("/tenant/any", headers={"X-Hospital-ID": "abc"}).status_code == 422
    assert admin_client.get("/tenant/any", headers={"X-Hospital-ID": "999"}).status_code == 403

    no_mfa_admin_client = TestClient(
        _build_test_app(
            principal=_make_principal(
                user_id=10, roles=frozenset({RoleName.HOSPITAL_ADMIN}), mfa_verified=False
            ),
            repo=repo,
        )
    )
    assert (
        no_mfa_admin_client.get("/tenant/admin", headers={"X-Hospital-ID": "1"}).status_code == 403
    )

    doctor_client = TestClient(
        _build_test_app(
            principal=_make_principal(
                user_id=20, roles=frozenset({RoleName.DOCTOR}), doctor_id=200
            ),
            repo=repo,
        )
    )
    assert doctor_client.get("/tenant/doctor", headers={"X-Hospital-ID": "1"}).status_code == 200
    assert doctor_client.get("/tenant/admin", headers={"X-Hospital-ID": "1"}).status_code == 403

    patient_client = TestClient(
        _build_test_app(
            principal=_make_principal(
                user_id=30, roles=frozenset({RoleName.PATIENT}), patient_id=300
            ),
            repo=repo,
        )
    )
    assert patient_client.get("/tenant/patient", headers={"X-Hospital-ID": "1"}).status_code == 200
    assert patient_client.get("/tenant/staff", headers={"X-Hospital-ID": "1"}).status_code == 403

    superadmin_client = TestClient(
        _build_test_app(
            principal=_make_principal(user_id=99, roles=frozenset({RoleName.SUPER_ADMIN})),
            repo=repo,
        )
    )
    assert superadmin_client.get("/tenant/any", headers={"X-Hospital-ID": "1"}).status_code == 403
