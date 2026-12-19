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


class DepartmentResponse(BaseModel):
    department_id: int
    hospital_id: int
    department_name: str
    description: str | None
    is_active: bool


class DepartmentListResponse(BaseModel):
    items: list[DepartmentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    active_count: int
    inactive_count: int


class SpecializationCreateRequest(BaseModel):
    """Attach a specialization to the current hospital, creating catalogue entry if needed."""

    model_config = ConfigDict(extra="forbid")

    specialization_name: str = Field(min_length=2, max_length=100)

    @field_validator("specialization_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_name(value, "Specialization name")


class SpecializationResponse(BaseModel):
    specialization_id: int
    hospital_id: int
    specialization_name: str
    is_active: bool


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
