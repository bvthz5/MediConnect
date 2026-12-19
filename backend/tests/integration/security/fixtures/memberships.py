"""Deterministic synthetic hospital membership, doctor, and patient link specs."""

from dataclasses import dataclass

from app.shared.constants.roles import RoleName


@dataclass(frozen=True, slots=True)
class HospitalMembershipSpec:
    """Synthetic HospitalMembership mapping."""

    fixture_key: str
    hospital_key: str
    identity_key: str
    role: RoleName
    membership_status: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class HospitalDoctorSpec:
    """Synthetic HospitalDoctor mapping."""

    fixture_key: str
    hospital_key: str
    identity_key: str
    relationship_status: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class HospitalPatientSpec:
    """Synthetic HospitalPatient mapping."""

    fixture_key: str
    hospital_key: str
    identity_key: str
    registration_status: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class MembershipDatasetSpec:
    """Complete membership and hospital-link fixture dataset."""

    memberships: tuple[HospitalMembershipSpec, ...]
    hospital_doctors: tuple[HospitalDoctorSpec, ...]
    hospital_patients: tuple[HospitalPatientSpec, ...]


def build_synthetic_memberships() -> MembershipDatasetSpec:
    """Return deterministic active and suspended hospital membership specifications."""
    memberships = (
        HospitalMembershipSpec(
            fixture_key="MEM_ADMIN_A",
            hospital_key="HOSP_A",
            identity_key="HOSP_ADMIN_A",
            role=RoleName.HOSPITAL_ADMIN,
            membership_status="Active",
            is_active=True,
        ),
        HospitalMembershipSpec(
            fixture_key="MEM_ADMIN_B",
            hospital_key="HOSP_B",
            identity_key="HOSP_ADMIN_B",
            role=RoleName.HOSPITAL_ADMIN,
            membership_status="Active",
            is_active=True,
        ),
        HospitalMembershipSpec(
            fixture_key="MEM_DOC_A",
            hospital_key="HOSP_A",
            identity_key="DOCTOR_A",
            role=RoleName.DOCTOR,
            membership_status="Active",
            is_active=True,
        ),
        HospitalMembershipSpec(
            fixture_key="MEM_DOC_B",
            hospital_key="HOSP_B",
            identity_key="DOCTOR_B",
            role=RoleName.DOCTOR,
            membership_status="Active",
            is_active=True,
        ),
        HospitalMembershipSpec(
            fixture_key="MEM_PAT_A",
            hospital_key="HOSP_A",
            identity_key="PATIENT_A",
            role=RoleName.PATIENT,
            membership_status="Active",
            is_active=True,
        ),
        HospitalMembershipSpec(
            fixture_key="MEM_PAT_B",
            hospital_key="HOSP_B",
            identity_key="PATIENT_B",
            role=RoleName.PATIENT,
            membership_status="Active",
            is_active=True,
        ),
        HospitalMembershipSpec(
            fixture_key="MEM_SUSPENDED_A",
            hospital_key="HOSP_A",
            identity_key="SUSPENDED_MEMBER_A",
            role=RoleName.DOCTOR,
            membership_status="Suspended",
            is_active=False,
        ),
    )
    hospital_doctors = (
        HospitalDoctorSpec(
            fixture_key="HDOC_A",
            hospital_key="HOSP_A",
            identity_key="DOCTOR_A",
            relationship_status="Active",
            is_active=True,
        ),
        HospitalDoctorSpec(
            fixture_key="HDOC_B",
            hospital_key="HOSP_B",
            identity_key="DOCTOR_B",
            relationship_status="Active",
            is_active=True,
        ),
        HospitalDoctorSpec(
            fixture_key="HDOC_SUSPENDED_A",
            hospital_key="HOSP_A",
            identity_key="SUSPENDED_MEMBER_A",
            relationship_status="Suspended",
            is_active=False,
        ),
    )
    hospital_patients = (
        HospitalPatientSpec(
            fixture_key="HPAT_A",
            hospital_key="HOSP_A",
            identity_key="PATIENT_A",
            registration_status="Active",
            is_active=True,
        ),
        HospitalPatientSpec(
            fixture_key="HPAT_B",
            hospital_key="HOSP_B",
            identity_key="PATIENT_B",
            registration_status="Active",
            is_active=True,
        ),
    )
    return MembershipDatasetSpec(
        memberships=memberships,
        hospital_doctors=hospital_doctors,
        hospital_patients=hospital_patients,
    )
