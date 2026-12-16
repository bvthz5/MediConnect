"""Pydantic v2 response schemas for read-only Admin operational reporting."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class AdminDashboardKpis(BaseModel):
    """Aggregate non-clinical KPI counts for the Hospital Admin dashboard."""

    model_config = ConfigDict(extra="forbid")

    total_doctors: int = Field(ge=0)
    active_doctors: int = Field(ge=0)
    total_departments: int = Field(ge=0)
    total_specializations: int = Field(ge=0)
    upcoming_appointments: int = Field(ge=0)
    todays_appointments: int = Field(ge=0)


class DepartmentDoctorCount(BaseModel):
    """Distinct active doctor count grouped by hospital department."""

    model_config = ConfigDict(extra="forbid")

    department_id: int
    department_name: str
    is_active: bool
    doctor_count: int = Field(ge=0)


class AppointmentTrendPoint(BaseModel):
    """Daily outpatient appointment volume for a UTC reporting date."""

    model_config = ConfigDict(extra="forbid")

    trend_date: date
    label: str
    total_appointments: int = Field(ge=0)


class OperationalOverview(BaseModel):
    """Read-only slot capacity and operational readiness counts (non-clinical)."""

    model_config = ConfigDict(extra="forbid")

    total_slots: int = Field(ge=0)
    available_slots: int = Field(ge=0)
    reserved_slots: int = Field(ge=0)
    blocked_slots: int = Field(ge=0)
    pending_doctors: int = Field(ge=0)
    active_departments: int = Field(ge=0)
    active_specializations: int = Field(ge=0)
    waiting_list_entries: int = Field(ge=0)


class AdminDashboardResponse(BaseModel):
    """Complete Stage A3 payload for GET /api/v1/reporting/admin-dashboard."""

    model_config = ConfigDict(extra="forbid")

    generated_at_utc: datetime
    kpis: AdminDashboardKpis
    doctors_by_department: list[DepartmentDoctorCount]
    appointment_trends: list[AppointmentTrendPoint]
    operational_overview: OperationalOverview
