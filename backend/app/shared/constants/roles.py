"""Canonical MediConnect application roles (Multi-Hospital SaaS 4-Role Model).

Exactly four canonical application roles are permitted:
- SuperAdmin: Platform-level SaaS administration (MFA required; no automatic clinical access).
- HospitalAdmin: Hospital-scoped administration (MFA required; SDR-19 clinical restrictions).
- Doctor: Clinical practitioner access (MFA required; care-relationship and hospital scoped).
- Patient: Self-service patient identity and authorized hospital relationships.
"""

from enum import StrEnum


class RoleName(StrEnum):
    SUPER_ADMIN = "SuperAdmin"
    HOSPITAL_ADMIN = "HospitalAdmin"
    DOCTOR = "Doctor"
    PATIENT = "Patient"
