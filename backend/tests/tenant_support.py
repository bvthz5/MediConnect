"""Shared synthetic two-hospital world for M2.2F tenant-isolation tests (no database).

Hospital A (HospitalID=1, MEDICONNECT_A) and Hospital B (HospitalID=2, MEDICONNECT_B)
each own one HospitalAdmin, one Doctor and one Patient. All identities are synthetic and
reuse the shared ``build_default_synthetic_identity_repo`` users where possible.

Identity map (dev_mock token subject -> UserID / profile):
  adm-001 (3)  HospitalAdmin of A          adm-002 (7)  HospitalAdmin of B
  doc-001 (1)  Doctor 101 of A             doc-002 (5)  Doctor 102 of B
  pat-001 (2)  Patient 201 of A            pat-002 (6)  Patient 202 of B
  sup-001 (4)  SuperAdmin (no hospital)
"""

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.integrations.email import (
    DisabledEntraDirectoryProvider,
    DisabledEntraInvitationProvider,
)
from app.main import create_app
from app.modules.hospital.context import HospitalTenantRecord
from app.modules.hospital.dependencies import (
    get_hospital_repository,
    get_hospital_tenant_repository,
)
from app.modules.identity.dependencies import get_identity_repository
from app.modules.identity.repository import UserAccountRecord
from app.modules.platform.router import get_directory_provider, get_invitation_provider
from app.modules.reporting.repository import RawAdminDashboardData, RawDepartmentDoctorCount
from app.modules.reporting.router import get_reporting_repository
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider
from tests.api.test_hospital_configuration import InMemoryHospitalRepository
from tests.conftest import InMemoryIdentityRepository, build_default_synthetic_identity_repo
from tests.unit.test_hospital_context import FakeHospitalTenantRepository
from tests.unit.test_m2_2c_tenant_isolation import MultiHospitalReportingRepository

HOSPITAL_A = 1
HOSPITAL_B = 2
NAME_A = "Alpha Tenant Hospital"
NAME_B = "Beta Tenant Hospital"

TOKENS = {
    "admin_a": "dev:hospitaladmin:adm-001:mfa",
    "admin_b": "dev:hospitaladmin:adm-002:mfa",
    "admin_a_no_mfa": "dev:hospitaladmin:adm-001",
    "doctor_a": "dev:doctor:doc-001:mfa",
    "doctor_b": "dev:doctor:doc-002:mfa",
    "patient_a": "dev:patient:pat-001",
    "patient_b": "dev:patient:pat-002",
    "superadmin": "dev:superadmin:sup-001:mfa",
}


def headers(token_key: str, hospital_id: object | None = None) -> dict[str, str]:
    result = {"Authorization": f"Bearer {TOKENS[token_key]}"}
    if hospital_id is not None:
        result["X-Hospital-ID"] = str(hospital_id)
    return result


def build_two_hospital_identity_repo() -> InMemoryIdentityRepository:
    repo = build_default_synthetic_identity_repo()

    def _add(subject: str, user_id: int, provider: IdentityProvider, role: RoleName) -> None:
        repo.users[(provider.value, subject)] = UserAccountRecord(
            user_id=user_id,
            identity_provider=provider.value,
            external_subject_id=subject,
            email=f"{subject}@mediconnect.invalid",
            display_name=f"Synthetic {subject}",
            account_status=AccountStatus.ACTIVE.value,
        )
        repo.roles[user_id] = [role]

    _add("doc-002", 5, IdentityProvider.ENTRA_ID, RoleName.DOCTOR)
    repo.doctor_ids[5] = 102
    _add("pat-002", 6, IdentityProvider.ENTRA_EXTERNAL_ID, RoleName.PATIENT)
    repo.patient_ids[6] = 202
    _add("adm-002", 7, IdentityProvider.ENTRA_ID, RoleName.HOSPITAL_ADMIN)
    return repo


def build_two_hospital_tenant_repo(
    *, hospital_b_status: HospitalStatus = HospitalStatus.ACTIVE
) -> FakeHospitalTenantRepository:
    return FakeHospitalTenantRepository(
        hospitals={
            HOSPITAL_A: HospitalTenantRecord(
                hospital_id=HOSPITAL_A,
                hospital_code="MEDICONNECT_A",
                hospital_name="MediConnect Test Hospital A",
                hospital_status=HospitalStatus.ACTIVE,
            ),
            HOSPITAL_B: HospitalTenantRecord(
                hospital_id=HOSPITAL_B,
                hospital_code="MEDICONNECT_B",
                hospital_name="MediConnect Test Hospital B",
                hospital_status=hospital_b_status,
            ),
        },
        memberships={
            (HOSPITAL_A, 3, RoleName.HOSPITAL_ADMIN),
            (HOSPITAL_B, 7, RoleName.HOSPITAL_ADMIN),
            (HOSPITAL_A, 1, RoleName.DOCTOR),
            (HOSPITAL_B, 5, RoleName.DOCTOR),
        },
        active_doctors={(HOSPITAL_A, 101), (HOSPITAL_B, 102)},
        active_patients={(HOSPITAL_A, 201), (HOSPITAL_B, 202)},
    )


def dashboard_data(*, doctors: int, departments: int, appointments: int, dept: str):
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
                department_id=1, department_name=dept, is_active=True, doctor_count=doctors
            )
        ],
        appointment_counts_by_date={},
    )


class TwoHospitalWorld:
    """Wired TestClient plus the in-memory repositories it runs against."""

    def __init__(
        self, settings: Settings, *, hospital_b_status: HospitalStatus = HospitalStatus.ACTIVE
    ):
        self.tenant_repo = build_two_hospital_tenant_repo(hospital_b_status=hospital_b_status)
        self.hospital_repo = InMemoryHospitalRepository()
        self.reporting_repo = MultiHospitalReportingRepository(
            {
                HOSPITAL_A: dashboard_data(
                    doctors=5, departments=2, appointments=7, dept="Cardiology-A"
                ),
                HOSPITAL_B: dashboard_data(
                    doctors=99, departments=12, appointments=88, dept="Oncology-B"
                ),
            }
        )
        identity_repo = build_two_hospital_identity_repo()
        self.app = create_app(settings=settings)
        self.app.dependency_overrides[get_settings] = lambda: settings
        self.app.dependency_overrides[get_identity_repository] = lambda: identity_repo
        self.app.dependency_overrides[get_hospital_tenant_repository] = lambda: self.tenant_repo
        self.app.dependency_overrides[get_hospital_repository] = lambda: self.hospital_repo
        self.app.dependency_overrides[get_reporting_repository] = lambda: self.reporting_repo
        self.app.dependency_overrides[get_invitation_provider] = (
            lambda: DisabledEntraInvitationProvider()
        )
        self.app.dependency_overrides[get_directory_provider] = (
            lambda: DisabledEntraDirectoryProvider()
        )
        self.client = TestClient(self.app)

    def config_payload(self, name: str, reg: str) -> dict[str, object]:
        return {
            "profile": {"name": name, "registration_number": reg},
            "contact": {"email": f"admin@{reg.lower()}.invalid", "phone": "+1 555 010 9999"},
            "address": {
                "line1": "1 Synthetic Way",
                "line2": None,
                "city": "Austin",
                "state": "TX",
                "country": "United States",
                "postal_code": "78701",
            },
        }

    def seed_both_configurations(self) -> None:
        """Create distinct, activated configurations for A and B through the real API."""
        for token, hid, name, reg in (
            ("admin_a", HOSPITAL_A, NAME_A, "REG-A"),
            ("admin_b", HOSPITAL_B, NAME_B, "REG-B"),
        ):
            put = self.client.put(
                "/api/v1/hospital/configuration",
                headers=headers(token, hid),
                json=self.config_payload(name, reg),
            )
            assert put.status_code == 200, put.text
            act = self.client.post(
                "/api/v1/hospital/configuration/activate", headers=headers(token, hid)
            )
            assert act.status_code == 200, act.text

    def snapshot_rows(self) -> dict[tuple[int, str], tuple[str, object]]:
        return {k: (v.config_value, v.updated_at) for k, v in self.hospital_repo.rows.items()}
