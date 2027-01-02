"""Pydantic v2 schemas for Patient Doctor Discovery (M3.17)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.patient.hospital_discovery_schemas import (
    PatientHospitalDepartmentSummary,
    PatientHospitalSpecializationSummary,
)
from app.shared.utilities.pagination import PaginationMeta


class PatientDoctorHospitalAffiliation(BaseModel):
    """Active hospital affiliation for a patient-visible doctor."""

    hospital_id: int
    hospital_name: str
    is_online_enabled: bool = False


class PatientDoctorDirectoryItem(BaseModel):
    """Patient-safe summary card for an active participating doctor."""

    doctor_id: int
    full_name: str
    qualifications: str | None = None
    experience_years: int | None = None
    languages_spoken: list[str] = Field(default_factory=list)
    profile_summary: str | None = None
    has_profile_photo: bool = False
    profile_photo_url: str | None = None
    is_online_enabled: bool = False
    hospitals: list[PatientDoctorHospitalAffiliation] = Field(default_factory=list)
    departments: list[PatientHospitalDepartmentSummary] = Field(default_factory=list)
    specializations: list[PatientHospitalSpecializationSummary] = Field(default_factory=list)


class PatientDoctorDirectoryFilterOptions(BaseModel):
    """Available filter values across active participating doctors."""

    hospitals: list[PatientDoctorHospitalAffiliation] = Field(default_factory=list)
    departments: list[PatientHospitalDepartmentSummary] = Field(default_factory=list)
    specializations: list[PatientHospitalSpecializationSummary] = Field(default_factory=list)


class PatientDoctorDirectoryResponse(BaseModel):
    """Paginated response for GET /api/v1/patients/doctors."""

    items: list[PatientDoctorDirectoryItem]
    meta: PaginationMeta
    filters: PatientDoctorDirectoryFilterOptions


class PatientDoctorDetailResponse(BaseModel):
    """Patient-safe public detail view for GET /api/v1/patients/doctors/{doctor_id}."""

    doctor_id: int
    full_name: str
    qualifications: str | None = None
    experience_years: int | None = None
    languages_spoken: list[str] = Field(default_factory=list)
    profile_summary: str | None = None
    has_profile_photo: bool = False
    profile_photo_url: str | None = None
    is_online_enabled: bool = False
    hospitals: list[PatientDoctorHospitalAffiliation] = Field(default_factory=list)
    departments: list[PatientHospitalDepartmentSummary] = Field(default_factory=list)
    specializations: list[PatientHospitalSpecializationSummary] = Field(default_factory=list)
