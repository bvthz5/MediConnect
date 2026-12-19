"""Deterministic synthetic identity definitions for M2.2H-C3.7B RLS validation."""

from dataclasses import dataclass

from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

SYNTHETIC_SUBJECT_PREFIX = "synth-rls-"
SYNTHETIC_EMAIL_DOMAIN = "rls-test.mediconnect.invalid"


@dataclass(frozen=True, slots=True)
class IdentitySpec:
    """Synthetic user/actor specification decoupled from live SQL Server IDs."""

    fixture_key: str
    hospital_key: str | None
    role: RoleName
    identity_provider: IdentityProvider
    external_subject_id: str
    email: str
    display_name: str
    account_status: AccountStatus
    membership_status: str
    has_doctor_profile: bool = False
    has_patient_profile: bool = False
    synthetic_tag: str = "M2.2H_C3_7B_SYNTHETIC"


def build_synthetic_identities() -> tuple[IdentitySpec, ...]:
    """Return all 8 deterministic synthetic test identities."""
    return (
        IdentitySpec(
            fixture_key="HOSP_ADMIN_A",
            hospital_key="HOSP_A",
            role=RoleName.HOSPITAL_ADMIN,
            identity_provider=IdentityProvider.ENTRA_ID,
            external_subject_id="synth-rls-admin-a-0001",
            email="synth-admin-a@rls-test.mediconnect.invalid",
            display_name="Synthetic HospitalAdmin Alpha",
            account_status=AccountStatus.ACTIVE,
            membership_status="Active",
        ),
        IdentitySpec(
            fixture_key="HOSP_ADMIN_B",
            hospital_key="HOSP_B",
            role=RoleName.HOSPITAL_ADMIN,
            identity_provider=IdentityProvider.ENTRA_ID,
            external_subject_id="synth-rls-admin-b-0002",
            email="synth-admin-b@rls-test.mediconnect.invalid",
            display_name="Synthetic HospitalAdmin Beta",
            account_status=AccountStatus.ACTIVE,
            membership_status="Active",
        ),
        IdentitySpec(
            fixture_key="DOCTOR_A",
            hospital_key="HOSP_A",
            role=RoleName.DOCTOR,
            identity_provider=IdentityProvider.ENTRA_ID,
            external_subject_id="synth-rls-doctor-a-0003",
            email="synth-doctor-a@rls-test.mediconnect.invalid",
            display_name="Synthetic Doctor Alpha",
            account_status=AccountStatus.ACTIVE,
            membership_status="Active",
            has_doctor_profile=True,
        ),
        IdentitySpec(
            fixture_key="DOCTOR_B",
            hospital_key="HOSP_B",
            role=RoleName.DOCTOR,
            identity_provider=IdentityProvider.ENTRA_ID,
            external_subject_id="synth-rls-doctor-b-0004",
            email="synth-doctor-b@rls-test.mediconnect.invalid",
            display_name="Synthetic Doctor Beta",
            account_status=AccountStatus.ACTIVE,
            membership_status="Active",
            has_doctor_profile=True,
        ),
        IdentitySpec(
            fixture_key="PATIENT_A",
            hospital_key="HOSP_A",
            role=RoleName.PATIENT,
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
            external_subject_id="synth-rls-patient-a-0005",
            email="synth-patient-a@rls-test.mediconnect.invalid",
            display_name="Synthetic Patient Alpha",
            account_status=AccountStatus.ACTIVE,
            membership_status="Active",
            has_patient_profile=True,
        ),
        IdentitySpec(
            fixture_key="PATIENT_B",
            hospital_key="HOSP_B",
            role=RoleName.PATIENT,
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID,
            external_subject_id="synth-rls-patient-b-0006",
            email="synth-patient-b@rls-test.mediconnect.invalid",
            display_name="Synthetic Patient Beta",
            account_status=AccountStatus.ACTIVE,
            membership_status="Active",
            has_patient_profile=True,
        ),
        IdentitySpec(
            fixture_key="SUPER_ADMIN",
            hospital_key=None,
            role=RoleName.SUPER_ADMIN,
            identity_provider=IdentityProvider.ENTRA_ID,
            external_subject_id="synth-rls-superadmin-0007",
            email="synth-superadmin@rls-test.mediconnect.invalid",
            display_name="Synthetic Platform SuperAdmin",
            account_status=AccountStatus.ACTIVE,
            membership_status="Platform",
        ),
        IdentitySpec(
            fixture_key="SUSPENDED_MEMBER_A",
            hospital_key="HOSP_A",
            role=RoleName.DOCTOR,
            identity_provider=IdentityProvider.ENTRA_ID,
            external_subject_id="synth-rls-suspended-a-0008",
            email="synth-suspended-a@rls-test.mediconnect.invalid",
            display_name="Synthetic Suspended Member Alpha",
            account_status=AccountStatus.ACTIVE,
            membership_status="Suspended",
            has_doctor_profile=True,
        ),
    )
