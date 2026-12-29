"""Pydantic v2 schemas for Doctor Secure Messaging."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DoctorMessageThreadCreateRequest(BaseModel):
    """Create a new doctor-patient secure conversation thread."""

    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(gt=0)
    consultation_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=2, max_length=200)
    initial_message: str = Field(min_length=1, max_length=2000)

    @field_validator("subject", "initial_message")
    @classmethod
    def require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class DoctorMessageSendRequest(BaseModel):
    """Send a reply message in an existing Open thread."""

    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message body cannot be blank.")
        return cleaned


class ThreadMessageItem(BaseModel):
    """Single message within a ConversationThread."""

    message_id: int
    thread_id: int
    sender_user_id: int
    sender_role: Literal["Doctor", "Patient"]
    body: str
    is_read: bool
    sent_at: datetime


class DoctorMessageThreadSummary(BaseModel):
    """Summary of a hospital-scoped doctor-patient thread (non-PII)."""

    thread_id: int
    hospital_id: int
    doctor_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    consultation_id: int | None = None
    subject: str
    thread_status: Literal["Open", "Closed"]
    unread_count: int = 0
    last_message_preview: str | None = None
    created_at: datetime
    last_message_at: datetime


class DoctorMessageThreadListResponse(BaseModel):
    """List of secure conversation threads for the authenticated doctor."""

    items: list[DoctorMessageThreadSummary] = Field(default_factory=list)
    total: int


class DoctorMessageThreadDetailResponse(DoctorMessageThreadSummary):
    """Full thread detail with ordered message history."""

    messages: list[ThreadMessageItem] = Field(default_factory=list)
