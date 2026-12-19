"""Deterministic synthetic fixture builders for M2.2H-C3.7B RLS runtime validation."""

from tests.integration.security.fixtures.audit_records import (
    AuditEventSpec,
    build_synthetic_audit_events,
)
from tests.integration.security.fixtures.clinical_records import (
    ClinicalDatasetSpec,
    build_synthetic_clinical_dataset,
)
from tests.integration.security.fixtures.hospitals import (
    HospitalSpec,
    build_synthetic_hospitals,
)
from tests.integration.security.fixtures.hybrid_records import (
    HybridDatasetSpec,
    PatientConsentSpec,
    PatientRecordAccessLogSpec,
    build_synthetic_hybrid_dataset,
)
from tests.integration.security.fixtures.identities import (
    IdentitySpec,
    build_synthetic_identities,
)
from tests.integration.security.fixtures.memberships import (
    HospitalDoctorSpec,
    HospitalMembershipSpec,
    HospitalPatientSpec,
    MembershipDatasetSpec,
    build_synthetic_memberships,
)

__all__ = [
    "AuditEventSpec",
    "ClinicalDatasetSpec",
    "HospitalDoctorSpec",
    "HospitalMembershipSpec",
    "HospitalPatientSpec",
    "HospitalSpec",
    "HybridDatasetSpec",
    "IdentitySpec",
    "MembershipDatasetSpec",
    "PatientConsentSpec",
    "PatientRecordAccessLogSpec",
    "build_synthetic_audit_events",
    "build_synthetic_clinical_dataset",
    "build_synthetic_hospitals",
    "build_synthetic_hybrid_dataset",
    "build_synthetic_identities",
    "build_synthetic_memberships",
]
