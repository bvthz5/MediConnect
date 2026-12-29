"""Pydantic v2 request and response schemas for Doctor Appointment Management."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AppointmentModeValue = Literal["InPerson", "Online"]
AppointmentStatusValue = Literal["Booked", "Completed", "Cancelled", "NoShow"]
DoctorMutableAppointmentStatusValue = Literal["Completed", "Cancelled", "NoShow"]


class DoctorAppointmentItem(BaseModel):
    """Doctor-owned appointment item omitting sensitive patient phone/NationalID."""

    appointment_id: int
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    start_at: datetime
    end_at: datetime
    doctor_id: int
    hospital_id: int
    hospital_name: str
    department_name: str | None = None
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    appointment_mode: str
    appointment_status: str
    created_at: datetime
    updated_at: datetime


class DoctorAppointmentStatusCounts(BaseModel):
    """Hospital-scoped aggregate status counts for the authenticated doctor."""

    booked: int = 0
    completed: int = 0
    cancelled: int = 0
    no_show: int = 0


class DoctorAppointmentListResponse(BaseModel):
    """Paginated list of doctor-owned appointments."""

    items: list[DoctorAppointmentItem] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    status_counts: DoctorAppointmentStatusCounts


class DoctorAppointmentStatusUpdateRequest(BaseModel):
    """Permitted appointment status transition triggered by the owning doctor."""

    model_config = ConfigDict(extra="forbid")

    appointment_status: DoctorMutableAppointmentStatusValue
    reason: str | None = Field(default=None, max_length=250)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None
