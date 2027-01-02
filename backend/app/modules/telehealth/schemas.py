"""Pydantic v2 request and response schemas for Doctor Telehealth sessions."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TelehealthSessionStatus = Literal["Scheduled", "Started", "Completed", "Failed"]


class DoctorTelehealthSessionItem(BaseModel):
    """Online appointment paired with its TelehealthSession metadata (if initialized)."""

    appointment_id: int
    telehealth_session_id: int | None = None
    consultation_id: int | None = None
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    slot_date: date
    start_time: time
    end_time: time
    start_at: datetime
    end_at: datetime
    appointment_status: str
    session_status: TelehealthSessionStatus | None = None
    provider_session_ref: str | None = None
    scheduled_start_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    recording_enabled: bool = False


class DoctorTelehealthSessionListResponse(BaseModel):
    """Hospital-scoped list of eligible telehealth sessions for the authenticated doctor."""

    hospital_id: int
    acs_configured: bool
    acs_status_message: str
    total: int
    items: list[DoctorTelehealthSessionItem] = Field(default_factory=list)


class DoctorTelehealthSessionCreateRequest(BaseModel):
    """Initialize a telehealth session for an eligible Online appointment."""

    model_config = ConfigDict(extra="forbid")

    appointment_id: int = Field(gt=0)


class DoctorTelehealthSessionStatusUpdateRequest(BaseModel):
    """Transition a telehealth session status (Scheduled -> Started -> Completed/Failed)."""

    model_config = ConfigDict(extra="forbid")

    session_status: Literal["Started", "Completed", "Failed"]


class DoctorTelehealthJoinTokenResponse(BaseModel):
    """Short-lived Azure Communication Services VoIP join token for an authorized doctor."""

    telehealth_session_id: int
    appointment_id: int
    provider_session_ref: str
    acs_user_id: str
    token: str
    expires_on: datetime
    recording_enabled: bool = False


class PatientTelehealthSessionResponse(BaseModel):
    """Telehealth room metadata for an authenticated patient's Online appointment."""

    telehealth_session_id: int
    appointment_id: int
    provider_session_ref: str
    session_status: TelehealthSessionStatus
    doctor_name: str
    hospital_name: str
    start_at: datetime
    end_at: datetime
    recording_enabled: bool = False


class PatientTelehealthSessionListResponse(BaseModel):
    """List of patient Online appointments and any active incoming video call."""

    total: int
    active_incoming_call: PatientTelehealthSessionResponse | None = None
    items: list[PatientTelehealthSessionResponse] = Field(default_factory=list)
