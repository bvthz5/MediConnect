"""Pydantic v2 schemas for Patient Hospital Discovery (M3.16)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.shared.utilities.pagination import PaginationMeta


class PatientHospitalDepartmentSummary(BaseModel):
    """Patient-safe active department summary."""

    department_id: int
    department_name: str
    description: str | None = None


class PatientHospitalSpecializationSummary(BaseModel):
    """Patient-safe active specialization summary."""

    specialization_id: int
    specialization_name: str
    description: str | None = None


class PatientHospitalDirectoryItem(BaseModel):
    """Patient-safe summary card for an active participating hospital."""

    hospital_id: int
    hospital_name: str
    hospital_type: str | None = None
    logo_url: str | None = None
    short_description: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    departments: list[PatientHospitalDepartmentSummary] = Field(default_factory=list)
    specializations: list[PatientHospitalSpecializationSummary] = Field(default_factory=list)


class PatientHospitalDirectoryFilterOptions(BaseModel):
    """Available filter values across active participating hospitals."""

    cities: list[str] = Field(default_factory=list)
    districts: list[str] = Field(default_factory=list)
    hospital_types: list[str] = Field(default_factory=list)
    departments: list[PatientHospitalDepartmentSummary] = Field(default_factory=list)
    specializations: list[PatientHospitalSpecializationSummary] = Field(default_factory=list)


class PatientHospitalDirectoryResponse(BaseModel):
    """Paginated response for GET /api/v1/patients/hospitals."""

    items: list[PatientHospitalDirectoryItem]
    meta: PaginationMeta
    filters: PatientHospitalDirectoryFilterOptions


class PatientHospitalDetailResponse(BaseModel):
    """Patient-safe public detail view for GET /api/v1/patients/hospitals/{hospital_id}."""

    hospital_id: int
    hospital_name: str
    hospital_type: str | None = None
    description: str | None = None
    logo_url: str | None = None
    phone: str | None = None
    email: str | None = None
    emergency_phone: str | None = None
    website: str | None = None
    line1: str | None = None
    line2: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    country: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    timezone: str = "UTC"
    departments: list[PatientHospitalDepartmentSummary] = Field(default_factory=list)
    specializations: list[PatientHospitalSpecializationSummary] = Field(default_factory=list)
