"""Pydantic v2 request and response schemas for Patient Profile & Consent Management."""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ConsentTypeLiteral = Literal["PrivacyNotice", "SmsReminders", "EmailReminders"]

_PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\-\s()]{6,18}[0-9]$")


class PatientProfileResponse(BaseModel):
    """Patient demographic profile returned to the authenticated owner (excludes NationalID)."""

    patient_id: int
    user_id: int
    first_name: str
    last_name: str
    date_of_birth: date | None
    phone: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PatientProfileUpdateRequest(BaseModel):
    """Validated partial update for approved patient profile fields only."""

    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    date_of_birth: date | None = None
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, value: date | None) -> date | None:
        if value is None:
            return None
        if value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        if value < date(1900, 1, 1):
            raise ValueError("Date of birth must be on or after 1900-01-01.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) > 20 or not _PHONE_PATTERN.match(cleaned):
            raise ValueError("Phone number format is invalid.")
        return cleaned

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "PatientProfileUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided.")
        return self


class ConsentRecordResponse(BaseModel):
    """Single immutable PatientConsent record."""

    consent_id: int
    patient_id: int
    consent_type: ConsentTypeLiteral
    policy_version: str
    is_granted: bool
    recorded_at: datetime


class PatientConsentsResponse(BaseModel):
    """Current effective consent preferences and full append-only consent history."""

    patient_id: int
    current_preferences: dict[str, bool]
    history: list[ConsentRecordResponse]


class PatientConsentUpdateRequest(BaseModel):
    """Append-only update for optional SMS/Email reminder consent preferences."""

    model_config = ConfigDict(extra="forbid")

    sms_reminders_consent: bool | None = None
    email_reminders_consent: bool | None = None
    policy_version: str = Field(default="1.0", min_length=1, max_length=30)

    @field_validator("policy_version")
    @classmethod
    def validate_policy_version(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Policy version must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def require_at_least_one_preference(self) -> "PatientConsentUpdateRequest":
        if self.sms_reminders_consent is None and self.email_reminders_consent is None:
            raise ValueError(
                "At least one consent preference (sms_reminders_consent or "
                "email_reminders_consent) must be provided."
            )
        return self
