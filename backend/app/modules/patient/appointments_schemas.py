"""Pydantic v2 schemas for Patient Appointment Availability, Booking & Management."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.utilities.pagination import PaginationMeta


class PatientAvailableSlotItem(BaseModel):
    """Single bookable appointment slot for a doctor at a hospital."""

    slot_id: int
    start_at: datetime
    end_at: datetime


class PatientAvailableSlotsResponse(BaseModel):
    """Available slots for a doctor at a specific hospital."""

    doctor_id: int
    doctor_name: str
    hospital_id: int
    hospital_name: str
    timezone: str
    is_online_enabled: bool
    items: list[PatientAvailableSlotItem] = Field(default_factory=list)


class PatientBookAppointmentRequest(BaseModel):
    """Request to book an available doctor slot."""

    model_config = ConfigDict(extra="forbid")

    hospital_id: int = Field(ge=1)
    doctor_id: int = Field(ge=1)
    slot_id: int = Field(ge=1)
    appointment_mode: Literal["InPerson", "Online"]


class PatientCancelAppointmentRequest(BaseModel):
    """Optional cancellation reason for a booked appointment."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=300)


class PatientAppointmentItem(BaseModel):
    """Patient-safe appointment summary and detail."""

    appointment_id: int
    hospital_id: int
    hospital_name: str
    hospital_timezone: str
    doctor_id: int
    doctor_name: str
    doctor_qualifications: str | None = None
    slot_id: int
    start_at: datetime
    end_at: datetime
    appointment_mode: str
    appointment_status: str
    created_at: datetime
    updated_at: datetime


class PatientAppointmentListResponse(BaseModel):
    """Paginated list of the patient's own appointments."""

    items: list[PatientAppointmentItem]
    meta: PaginationMeta
