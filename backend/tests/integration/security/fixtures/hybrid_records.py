"""Deterministic synthetic hybrid-table fixtures (PatientConsent & PatientRecordAccessLog)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PatientConsentSpec:
    """Synthetic PatientConsent record (global HospitalID=None or hospital-scoped)."""

    fixture_key: str
    patient_identity_key: str
    hospital_key: str | None
    consent_type: str
    is_granted: bool
    synthetic_tag: str = "M2.2H_C3_7B_SYNTHETIC"


@dataclass(frozen=True, slots=True)
class PatientRecordAccessLogSpec:
    """Synthetic PatientRecordAccessLog record (global HospitalID=None or hospital-scoped)."""

    fixture_key: str
    patient_identity_key: str
    actor_identity_key: str
    actor_role: str
    hospital_key: str | None
    resource_type: str
    access_action: str
    synthetic_tag: str = "M2.2H_C3_7B_SYNTHETIC"


@dataclass(frozen=True, slots=True)
class HybridDatasetSpec:
    """Complete synthetic hybrid dataset covering global and hospital-scoped rows."""

    patient_consents: tuple[PatientConsentSpec, ...]
    access_logs: tuple[PatientRecordAccessLogSpec, ...]


def build_synthetic_hybrid_dataset() -> HybridDatasetSpec:
    """Return deterministic global and hospital-scoped hybrid fixtures for Patient A & B."""
    patient_consents = (
        PatientConsentSpec(
            fixture_key="CONSENT_PAT_A_GLOBAL",
            patient_identity_key="PATIENT_A",
            hospital_key=None,
            consent_type="EmailReminders",
            is_granted=True,
        ),
        PatientConsentSpec(
            fixture_key="CONSENT_PAT_A_HOSP_A",
            patient_identity_key="PATIENT_A",
            hospital_key="HOSP_A",
            consent_type="ClinicalTreatment",
            is_granted=True,
        ),
        PatientConsentSpec(
            fixture_key="CONSENT_PAT_B_GLOBAL",
            patient_identity_key="PATIENT_B",
            hospital_key=None,
            consent_type="EmailReminders",
            is_granted=False,
        ),
        PatientConsentSpec(
            fixture_key="CONSENT_PAT_B_HOSP_B",
            patient_identity_key="PATIENT_B",
            hospital_key="HOSP_B",
            consent_type="ClinicalTreatment",
            is_granted=True,
        ),
    )
    access_logs = (
        PatientRecordAccessLogSpec(
            fixture_key="PRAL_PAT_A_GLOBAL",
            patient_identity_key="PATIENT_A",
            actor_identity_key="PATIENT_A",
            actor_role="Patient",
            hospital_key=None,
            resource_type="SyntheticPatientProfile",
            access_action="View",
        ),
        PatientRecordAccessLogSpec(
            fixture_key="PRAL_PAT_A_HOSP_A",
            patient_identity_key="PATIENT_A",
            actor_identity_key="DOCTOR_A",
            actor_role="Doctor",
            hospital_key="HOSP_A",
            resource_type="SyntheticConsultation",
            access_action="View",
        ),
        PatientRecordAccessLogSpec(
            fixture_key="PRAL_PAT_B_GLOBAL",
            patient_identity_key="PATIENT_B",
            actor_identity_key="PATIENT_B",
            actor_role="Patient",
            hospital_key=None,
            resource_type="SyntheticPatientProfile",
            access_action="View",
        ),
        PatientRecordAccessLogSpec(
            fixture_key="PRAL_PAT_B_HOSP_B",
            patient_identity_key="PATIENT_B",
            actor_identity_key="DOCTOR_B",
            actor_role="Doctor",
            hospital_key="HOSP_B",
            resource_type="SyntheticConsultation",
            access_action="View",
        ),
    )
    return HybridDatasetSpec(patient_consents=patient_consents, access_logs=access_logs)
