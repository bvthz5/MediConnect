"""M2.2C non-database tenant isolation tests for HospitalConfiguration, Reporting, and APIs."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, DomainValidationError
from app.main import create_app
from app.modules.hospital.context import (
    HospitalContext,
    HospitalTenantRecord,
    ensure_same_hospital_ownership,
)
from app.modules.hospital.dependencies import (
    get_hospital_repository,
    get_hospital_tenant_repository,
)
from app.modules.hospital.repository import SqlHospitalRepository
from app.modules.hospital.service import HospitalConfigurationService
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import UserAccountRecord
from app.modules.reporting.repository import (
    RawAdminDashboardData,
    RawDepartmentDoctorCount,
    SqlReportingRepository,
)
from app.modules.reporting.router import get_reporting_repository
from app.modules.reporting.service import ReportingService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.api.test_hospital_configuration import InMemoryHospitalRepository
from tests.conftest import build_default_synthetic_identity_repo
from tests.unit.test_hospital_context import FakeHospitalTenantRepository


class MultiHospitalReportingRepository:
    """In-memory reporting repo keyed strictly by hospital_id."""

    def __init__(self, by_hospital: dict[int, RawAdminDashboardData]) -> None:
        self._by_hospital = by_hospital
        self.requested_hospital_ids: list[int] = []

    def get_admin_dashboard_data(
        self,
        *,
        hospital_id: int,
        now_utc_naive: datetime,
        trend_start_date: date,
        trend_end_date: date,
    ) -> RawAdminDashboardData:
        _ = (now_utc_naive, trend_start_date, trend_end_date)
        self.requested_hospital_ids.append(hospital_id)
        return self._by_hospital[hospital_id]


def _config_payload(name: str, reg: str) -> dict[str, object]:
    return {
        "profile": {"name": name, "registration_number": reg},
        "contact": {"email": f"admin@{reg.lower()}.invalid", "phone": "+1 555 010 9999"},
        "address": {
            "line1": "100 Tenant Way",
            "line2": None,
            "city": "Austin",
            "state": "TX",
            "country": "United States",
            "postal_code": "78701",
        },
    }


def _dashboard_data(
    *,
    doctors: int,
    departments: int,
    appointments: int,
    dept_name: str,
) -> RawAdminDashboardData:
    today = datetime.now(UTC).date()
    return RawAdminDashboardData(
        total_doctors=doctors,
        active_doctors=doctors,
        pending_doctors=0,
        total_departments=departments,
        active_departments=departments,
        total_specializations=2,
        active_specializations=2,
        upcoming_appointments=appointments,
        todays_appointments=appointments,
        total_slots=10,
        available_slots=5,
        reserved_slots=5,
        blocked_slots=0,
        waiting_list_entries=1,
        doctors_by_department=[
            RawDepartmentDoctorCount(
                department_id=1,
                department_name=dept_name,
                is_active=True,
                doctor_count=doctors,
            )
        ],
        appointment_counts_by_date={today: appointments},
    )


def _setup_two_hospital_app(
    test_settings: Settings,
) -> tuple[TestClient, InMemoryHospitalRepository, MultiHospitalReportingRepository]:
    identity_repo = build_default_synthetic_identity_repo()
    identity_repo.users[(IdentityProvider.ENTRA_ID.value, "adm-002")] = UserAccountRecord(
        user_id=5,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="adm-002",
        email="adm-002@mediconnect.invalid",
        display_name="Synthetic Hospital Admin 002",
        account_status=AccountStatus.ACTIVE.value,
    )
    identity_repo.roles[5] = [RoleName.HOSPITAL_ADMIN]

    tenant_repo = FakeHospitalTenantRepository(
        hospitals={
            1: HospitalTenantRecord(
                hospital_id=1,
                hospital_code="HOSP-A",
                hospital_name="Hospital Alpha",
                hospital_status=HospitalStatus.ACTIVE,
            ),
            2: HospitalTenantRecord(
                hospital_id=2,
                hospital_code="HOSP-B",
                hospital_name="Hospital Beta",
                hospital_status=HospitalStatus.ACTIVE,
            ),
        },
        memberships={
            (1, 3, RoleName.HOSPITAL_ADMIN),  # adm-001 -> Hospital 1 only
            (2, 5, RoleName.HOSPITAL_ADMIN),  # adm-002 -> Hospital 2 only
            (1, 1, RoleName.DOCTOR),  # doc-001 -> Hospital 1 only
        },
        active_doctors={(1, 101)},
        active_patients={(1, 201)},
    )
    hospital_repo = InMemoryHospitalRepository()
    reporting_repo = MultiHospitalReportingRepository(
        {
            1: _dashboard_data(doctors=5, departments=2, appointments=7, dept_name="Cardiology A"),
            2: _dashboard_data(doctors=99, departments=12, appointments=88, dept_name="Oncology B"),
        }
    )

    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_identity_repository] = lambda: identity_repo
    app.dependency_overrides[get_hospital_tenant_repository] = lambda: tenant_repo
    app.dependency_overrides[get_hospital_repository] = lambda: hospital_repo
    app.dependency_overrides[get_reporting_repository] = lambda: reporting_repo
    return TestClient(app), hospital_repo, reporting_repo


def test_cross_hospital_configuration_isolation_read_update_activate_deactivate(
    test_settings: Settings,
) -> None:
    client, _repo, _ = _setup_two_hospital_app(test_settings)
    admin_a_h1 = {"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa", "X-Hospital-ID": "1"}
    admin_a_h2 = {"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa", "X-Hospital-ID": "2"}
    admin_b_h2 = {"Authorization": "Bearer dev:hospitaladmin:adm-002:mfa", "X-Hospital-ID": "2"}

    # Seed Hospital A and Hospital B independently
    assert (
        client.put(
            "/api/v1/hospital/configuration",
            headers=admin_a_h1,
            json=_config_payload("Alpha General", "REG-A"),
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/hospital/configuration",
            headers=admin_b_h2,
            json=_config_payload("Beta Medical", "REG-B"),
        ).status_code
        == 200
    )
    assert (
        client.post("/api/v1/hospital/configuration/activate", headers=admin_b_h2).status_code
        == 200
    )

    # 1. Admin A reads Hospital A config
    resp_a = client.get("/api/v1/hospital/configuration", headers=admin_a_h1)
    assert resp_a.status_code == 200
    assert resp_a.json()["profile"]["name"] == "Alpha General"

    # 2-4. Admin A cannot read, update, activate, or deactivate Hospital B config
    assert client.get("/api/v1/hospital/configuration", headers=admin_a_h2).status_code == 403
    assert (
        client.put(
            "/api/v1/hospital/configuration",
            headers=admin_a_h2,
            json=_config_payload("Hijacked Beta", "REG-HIJACK"),
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/hospital/configuration/activate", headers=admin_a_h2).status_code
        == 403
    )
    assert (
        client.post("/api/v1/hospital/configuration/deactivate", headers=admin_a_h2).status_code
        == 403
    )

    # Verify Hospital B remains untouched and active
    resp_b = client.get("/api/v1/hospital/configuration", headers=admin_b_h2)
    assert resp_b.status_code == 200
    assert resp_b.json()["profile"]["name"] == "Beta Medical"
    assert resp_b.json()["is_active"] is True


def test_admin_dashboard_isolation_between_hospital_a_and_hospital_b(
    test_settings: Settings,
) -> None:
    client, _, reporting_repo = _setup_two_hospital_app(test_settings)
    admin_a_h1 = {"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa", "X-Hospital-ID": "1"}
    admin_a_h2 = {"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa", "X-Hospital-ID": "2"}
    admin_b_h2 = {"Authorization": "Bearer dev:hospitaladmin:adm-002:mfa", "X-Hospital-ID": "2"}

    # Hospital A sees only Hospital A KPIs (Hospital B's 99 doctors do not leak)
    resp_a = client.get("/api/v1/reporting/admin-dashboard", headers=admin_a_h1)
    assert resp_a.status_code == 200
    assert resp_a.json()["kpis"]["total_doctors"] == 5
    assert resp_a.json()["doctors_by_department"][0]["department_name"] == "Cardiology A"

    # Hospital B sees only Hospital B KPIs
    resp_b = client.get("/api/v1/reporting/admin-dashboard", headers=admin_b_h2)
    assert resp_b.status_code == 200
    assert resp_b.json()["kpis"]["total_doctors"] == 99
    assert resp_b.json()["doctors_by_department"][0]["department_name"] == "Oncology B"

    # Admin A cannot view Hospital B dashboard
    assert client.get("/api/v1/reporting/admin-dashboard", headers=admin_a_h2).status_code == 403
    assert reporting_repo.requested_hospital_ids == [1, 2]


def test_missing_or_invalid_context_cannot_bypass_service_or_repository() -> None:
    hospital_repo = InMemoryHospitalRepository()
    config_service = HospitalConfigurationService(hospital_repo)
    reporting_service = ReportingService(
        MultiHospitalReportingRepository(
            {1: _dashboard_data(doctors=1, departments=1, appointments=1, dept_name="D")}
        )
    )

    with pytest.raises(AuthorizationError):
        config_service.get_configuration(None)  # type: ignore[arg-type]
    with pytest.raises(AuthorizationError):
        reporting_service.get_admin_dashboard(None)  # type: ignore[arg-type]

    non_admin_ctx = HospitalContext(
        hospital_id=1,
        hospital_code="HOSP-A",
        user_id=10,
        effective_role=RoleName.DOCTOR,
        doctor_id=100,
    )
    with pytest.raises(AuthorizationError):
        config_service.get_configuration(non_admin_ctx)
    with pytest.raises(AuthorizationError):
        reporting_service.get_admin_dashboard(non_admin_ctx)

    bad_ctx = HospitalContext(
        hospital_id=0,
        hospital_code="BAD",
        user_id=10,
        effective_role=RoleName.HOSPITAL_ADMIN,
    )
    with pytest.raises(DomainValidationError):
        config_service.get_configuration(bad_ctx)
    with pytest.raises(DomainValidationError):
        reporting_service.get_admin_dashboard(bad_ctx)

    sql_repo = SqlHospitalRepository(MagicMock())
    with pytest.raises(DomainValidationError):
        sql_repo.get_canonical_entries(hospital_id=0)
    with pytest.raises(DomainValidationError):
        sql_repo.get_canonical_entries(hospital_id=True)  # type: ignore[arg-type]

    sql_reporting = SqlReportingRepository(MagicMock())
    now = datetime.now(UTC).replace(tzinfo=None)
    with pytest.raises(DomainValidationError):
        sql_reporting.get_admin_dashboard_data(
            hospital_id=-1,
            now_utc_naive=now,
            trend_start_date=now.date(),
            trend_end_date=now.date(),
        )


@pytest.mark.parametrize(
    "related_ids",
    [
        {"doctor_department.hospital_id": 1, "department.hospital_id": 2},
        {"appointment.hospital_id": 1, "slot.hospital_id": 2},
        {"consultation.hospital_id": 1, "appointment.hospital_id": 2},
        {"prescription.hospital_id": 1, "consultation.hospital_id": 2},
        {"prescription_item.hospital_id": 1, "prescription.hospital_id": 2},
        {"notification_delivery.hospital_id": 1, "notification.hospital_id": 2},
        {"medical_document.hospital_id": None},
    ],
)
def test_cross_hospital_related_resource_references_are_rejected(
    related_ids: dict[str, int | None],
) -> None:
    with pytest.raises(AuthorizationError):
        ensure_same_hospital_ownership(
            expected_hospital_id=1,
            related_hospital_ids=related_ids,
            actor_user_id=3,
        )


def test_role_isolation_mfa_and_db_failure_fail_closed(test_settings: Settings) -> None:
    client, _, _ = _setup_two_hospital_app(test_settings)

    # Missing X-Hospital-ID -> 422
    assert (
        client.get(
            "/api/v1/reporting/admin-dashboard",
            headers={"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa"},
        ).status_code
        == 422
    )
    # Missing MFA -> 403
    assert (
        client.get(
            "/api/v1/reporting/admin-dashboard",
            headers={"Authorization": "Bearer dev:hospitaladmin:adm-001", "X-Hospital-ID": "1"},
        ).status_code
        == 403
    )
    # Doctor, Patient, SuperAdmin denied HospitalAdmin endpoints -> 403
    for token in (
        "dev:doctor:doc-001:mfa",
        "dev:patient:pat-001",
        "dev:superadmin:sup-001:mfa",
    ):
        assert (
            client.get(
                "/api/v1/reporting/admin-dashboard",
                headers={"Authorization": f"Bearer {token}", "X-Hospital-ID": "1"},
            ).status_code
            == 403
        )

    # DB failure during tenant lookup fails closed with 503
    failing_tenant_repo = FakeHospitalTenantRepository(
        raise_on_membership_lookup=SQLAlchemyError("db down")
    )
    app = client.app
    app.dependency_overrides[get_hospital_tenant_repository] = lambda: failing_tenant_repo  # type: ignore[union-attr]
    assert (
        client.get(
            "/api/v1/reporting/admin-dashboard",
            headers={"Authorization": "Bearer dev:hospitaladmin:adm-001:mfa", "X-Hospital-ID": "1"},
        ).status_code
        == 503
    )
