"""Deterministic synthetic hospital definitions for two-hospital RLS validation."""

from dataclasses import dataclass

from app.shared.constants.statuses import HospitalStatus

SYNTHETIC_HOSPITAL_KEY_PREFIX = "SYNTH_RLS_"


@dataclass(frozen=True, slots=True)
class HospitalSpec:
    """Deterministic synthetic Hospital specification (never assumes live DB identity)."""

    fixture_key: str
    hospital_code: str
    hospital_name: str
    hospital_status: HospitalStatus
    synthetic_tag: str = "M2.2H_C3_7B_SYNTHETIC"


def build_synthetic_hospitals() -> tuple[HospitalSpec, HospitalSpec]:
    """Return deterministic Hospital A and Hospital B synthetic specifications."""
    hospital_a = HospitalSpec(
        fixture_key="HOSP_A",
        hospital_code="SYNTH_RLS_HOSP_A",
        hospital_name="MediConnect Synthetic Test Hospital Alpha",
        hospital_status=HospitalStatus.ACTIVE,
    )
    hospital_b = HospitalSpec(
        fixture_key="HOSP_B",
        hospital_code="SYNTH_RLS_HOSP_B",
        hospital_name="MediConnect Synthetic Test Hospital Beta",
        hospital_status=HospitalStatus.ACTIVE,
    )
    return hospital_a, hospital_b
