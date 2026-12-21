"""Pydantic contracts for hospital-scoped department and specialization management."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _clean_name(value: str, label: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{label} must not be blank.")
    return cleaned


class DepartmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)

    @field_validator("department_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_name(value, "Department name")

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class DepartmentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)

    @field_validator("department_name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_name(value, "Department name")

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None

    @model_validator(mode="after")
    def require_changes(self) -> "DepartmentUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one department field must be provided.")
        return self


class DepartmentRef(BaseModel):
    department_id: int
    department_name: str
    is_active: bool


class SpecializationRef(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool
    source_type: Literal["Global", "HospitalLocal"] = "Global"


class DepartmentResponse(BaseModel):
    department_id: int
    hospital_id: int
    department_name: str
    description: str | None
    is_active: bool
    doctor_count: int = 0
    associated_specializations: list[SpecializationRef] = Field(default_factory=list)


class DepartmentListResponse(BaseModel):
    items: list[DepartmentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    active_count: int
    inactive_count: int


class SpecializationCreateRequest(BaseModel):
    """Adopt a SuperAdmin-managed global specialization or create a hospital-local one."""

    model_config = ConfigDict(extra="forbid")

    specialization_id: int | None = Field(default=None, ge=1)
    specialization_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    is_active: bool = True
    department_ids: list[int] = Field(default_factory=list)

    @field_validator("specialization_name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_name(value, "Specialization name")

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None

    @model_validator(mode="after")
    def validate_identifier(self) -> "SpecializationCreateRequest":
        if self.specialization_id is None and not self.specialization_name:
            raise ValueError("Provide either specialization_id or specialization_name.")
        return self


class SpecializationUpdateRequest(BaseModel):
    """Update a hospital-local specialization (Global specializations are SuperAdmin-managed)."""

    model_config = ConfigDict(extra="forbid")

    specialization_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None
    department_ids: list[int] | None = None

    @field_validator("specialization_name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_name(value, "Specialization name")

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None

    @model_validator(mode="after")
    def require_any_field(self) -> "SpecializationUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one specialization field must be provided.")
        return self


class SpecializationDepartmentsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_ids: list[int] = Field(default_factory=list)


class DepartmentSpecializationsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialization_ids: list[int] = Field(default_factory=list)


class GlobalSpecializationCatalogItem(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool
    adopted: bool
    hospital_is_active: bool | None = None


class GlobalSpecializationCatalogResponse(BaseModel):
    items: list[GlobalSpecializationCatalogItem]
    total: int


class SpecializationResponse(BaseModel):
    specialization_id: int
    hospital_id: int
    specialization_name: str
    description: str | None = None
    source_type: Literal["Global", "HospitalLocal"] = "Global"
    is_active: bool
    doctor_count: int = 0
    departments: list[DepartmentRef] = Field(default_factory=list)


class SpecializationListResponse(BaseModel):
    items: list[SpecializationResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    active_count: int
    inactive_count: int


DepartmentSortField = Literal["department_name", "is_active", "department_id"]
SpecializationSortField = Literal["specialization_name", "is_active", "specialization_id"]
SortDirection = Literal["asc", "desc"]
