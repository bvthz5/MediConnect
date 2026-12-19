"""API and authorization tests for GET /api/v1/reporting/admin-dashboard."""

from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.modules.hospital.context import HospitalTenantRecord
from app.modules.hospital.dependencies import get_hospital_tenant_repository
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import UserAccountRecord
from app.modules.reporting.repository import (
    RawAdminDashboardData,
    RawDepartmentDoctorCount,
)
from app.modules.reporting.router import get_reporting_repository
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.conftest import InMemoryIdentityRepository, build_default_synthetic_identity_repo
from tests.unit.test_hospital_context import FakeHospitalTenantRepository


@dataclass
class FakeReportingRepository:
    """In-memory reporting repository for deterministic API and empty-state tests."""

    data: RawAdminDashboardData

    def get_admin_dashboard_data(
        self,
        *,
        hospital_id: int,
        now_utc_naive: datetime,
        trend_start_date: date,
        trend_end_date: date,
    ) -> RawAdminDashboardData:
        _ = (hospital_id, now_utc_naive, trend_start_date, trend_end_date)
        return self.data


def _empty_raw_data() -> RawAdminDashboardData:
    return RawAdminDashboardData(
        total_doctors=0,
        active_doctors=0,
        pending_doctors=0,
        total_departments=0,
        active_departments=0,
        total_specializations=0,
        active_specializations=0,
        upcoming_appointments=0,
        todays_appointments=0,
        total_slots=0,
        available_slots=0,
        reserved_slots=0,
        blocked_slots=0,
        waiting_list_entries=0,
        doctors_by_department=[],
        appointment_counts_by_date={},
    )


def _populated_raw_data() -> RawAdminDashboardData:
    today = datetime.now(UTC).date()
    return RawAdminDashboardData(
        total_doctors=12,
        active_doctors=10,
        pending_doctors=2,
        total_departments=4,
        active_departments=4,
        total_specializations=8,
        active_specializations=7,
        upcoming_appointments=19,
        todays_appointments=5,
        total_slots=40,
        available_slots=24,
        reserved_slots=12,
        blocked_slots=4,
        waiting_list_entries=3,
        doctors_by_department=[
            RawDepartmentDoctorCount(
                department_id=1,
                department_name="Cardiology",
                is_active=True,
                doctor_count=4,
            ),
            RawDepartmentDoctorCount(
                department_id=2,
                department_name="General Medicine",
                is_active=True,
                doctor_count=6,
            ),
        ],
        appointment_counts_by_date={
            today - timedelta(days=2): 3,
            today: 5,
        },
    )


@pytest.fixture()
def reporting_repo() -> FakeReportingRepository:
    return FakeReportingRepository(data=_populated_raw_data())


@pytest.fixture()
def reporting_client(
    test_settings: Settings,
    identity_repo: InMemoryIdentityRepository,
    reporting_repo: FakeReportingRepository,
) -> Generator[TestClient, None, None]:
    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_identity_repository] = lambda: identity_repo
    application.dependency_overrides[get_reporting_repository] = lambda: reporting_repo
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
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()


def test_admin_dashboard_returns_metrics_for_mfa_verified_admin(
    reporting_client: TestClient,
) -> None:
    response = reporting_client.get(
        "/api/v1/reporting/admin-dashboard",
        headers={
            "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
            "X-Hospital-ID": "1",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["kpis"] == {
        "total_doctors": 12,
        "active_doctors": 10,
        "total_departments": 4,
        "total_specializations": 8,
        "upcoming_appointments": 19,
        "todays_appointments": 5,
    }
    assert len(body["doctors_by_department"]) == 2
    assert body["doctors_by_department"][0]["department_name"] == "Cardiology"
    assert body["doctors_by_department"][0]["doctor_count"] == 4
    assert len(body["appointment_trends"]) == 7
    assert body["appointment_trends"][-1]["total_appointments"] == 5
    assert body["operational_overview"] == {
        "total_slots": 40,
        "available_slots": 24,
        "reserved_slots": 12,
        "blocked_slots": 4,
        "pending_doctors": 2,
        "active_departments": 4,
        "active_specializations": 7,
        "waiting_list_entries": 3,
    }


def test_admin_dashboard_handles_empty_database(
    reporting_client: TestClient,
    reporting_repo: FakeReportingRepository,
) -> None:
    reporting_repo.data = _empty_raw_data()
    response = reporting_client.get(
        "/api/v1/reporting/admin-dashboard",
        headers={
            "Authorization": "Bearer dev:hospitaladmin:adm-001:mfa",
            "X-Hospital-ID": "1",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["kpis"] == {
        "total_doctors": 0,
        "active_doctors": 0,
        "total_departments": 0,
        "total_specializations": 0,
        "upcoming_appointments": 0,
        "todays_appointments": 0,
    }
    assert body["doctors_by_department"] == []
    assert len(body["appointment_trends"]) == 7
    assert all(point["total_appointments"] == 0 for point in body["appointment_trends"])
    assert body["operational_overview"]["total_slots"] == 0


def test_admin_dashboard_rejects_unauthenticated_request(
    reporting_client: TestClient,
) -> None:
    response = reporting_client.get("/api/v1/reporting/admin-dashboard")
    assert response.status_code == 401


def test_admin_dashboard_rejects_admin_without_mfa(
    reporting_client: TestClient,
) -> None:
    response = reporting_client.get(
        "/api/v1/reporting/admin-dashboard",
        headers={"Authorization": "Bearer dev:hospitaladmin:adm-001"},
    )
    assert response.status_code == 403


def test_admin_dashboard_rejects_doctor_and_patient_roles(
    reporting_client: TestClient,
) -> None:
    doc_response = reporting_client.get(
        "/api/v1/reporting/admin-dashboard",
        headers={"Authorization": "Bearer dev:doctor:doc-001:mfa"},
    )
    assert doc_response.status_code == 403

    pat_response = reporting_client.get(
        "/api/v1/reporting/admin-dashboard",
        headers={"Authorization": "Bearer dev:patient:pat-001"},
    )
    assert pat_response.status_code == 403

    # SuperAdmin does not automatically inherit HospitalAdmin dashboard permissions
    sup_response = reporting_client.get(
        "/api/v1/reporting/admin-dashboard",
        headers={"Authorization": "Bearer dev:superadmin:sup-001:mfa"},
    )
    assert sup_response.status_code == 403


def test_admin_dashboard_rejects_inactive_admin(
    test_settings: Settings,
    reporting_repo: FakeReportingRepository,
) -> None:
    repo = build_default_synthetic_identity_repo()
    repo.users[(IdentityProvider.ENTRA_ID.value, "adm-disabled")] = UserAccountRecord(
        user_id=99,
        identity_provider=IdentityProvider.ENTRA_ID.value,
        external_subject_id="adm-disabled",
        email="disabled@mediconnect.local",
        display_name="Disabled Admin",
        account_status=AccountStatus.DISABLED.value,
    )
    repo.roles[99] = [RoleName.HOSPITAL_ADMIN]

    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_identity_repository] = lambda: repo
    application.dependency_overrides[get_reporting_repository] = lambda: reporting_repo
    with TestClient(application) as client:
        response = client.get(
            "/api/v1/reporting/admin-dashboard",
            headers={"Authorization": "Bearer dev:hospitaladmin:adm-disabled:mfa"},
        )
        assert response.status_code == 403
    application.dependency_overrides.clear()


def test_admin_dashboard_rejects_malformed_jwt_in_entra_mode(
    test_settings: Settings,
    identity_repo: InMemoryIdentityRepository,
    reporting_repo: FakeReportingRepository,
) -> None:
    entra_settings = test_settings.model_copy(
        update={
            "auth_mode": "entra",
            "dev_auth_allow_insecure_local": False,
            "entra_staff_tenant_id": "0fce2308-ea37-48d6-9489-e2f6db9686ca",
            "entra_staff_client_id": "4103395f-96a3-4b31-98ba-3af1b69ddfc8",
            "entra_staff_audience": "api://4103395f-96a3-4b31-98ba-3af1b69ddfc8",
        }
    )
    application = create_app(settings=entra_settings)
    application.dependency_overrides[get_settings] = lambda: entra_settings
    application.dependency_overrides[get_identity_repository] = lambda: identity_repo
    application.dependency_overrides[get_reporting_repository] = lambda: reporting_repo
    with TestClient(application) as client:
        response = client.get(
            "/api/v1/reporting/admin-dashboard",
            headers={"Authorization": "Bearer not-a-valid-jwt"},
        )
        assert response.status_code == 401
    application.dependency_overrides.clear()
