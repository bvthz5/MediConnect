"""Pydantic v2 request and response schemas for Patient Profile, Onboarding, Dashboard & Consent."""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ConsentTypeLiteral = Literal["PrivacyNotice", "SmsReminders", "EmailReminders"]

_PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\-\s()]{6,18}[0-9]$")


def _clean_optional_text(value: str | None, *, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned[:max_len]


class PatientProfileResponse(BaseModel):
    """Patient demographic, contact, emergency, and patient-reported health profile."""

    patient_id: int
    user_id: int
    first_name: str
    last_name: str
    date_of_birth: date | None
    phone: str | None
    gender: str | None = None
    preferred_language: str | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_relationship: str | None = None
    emergency_contact_phone: str | None = None
    blood_group: str | None = None
    known_allergies_note: str | None = None
    chronic_conditions_note: str | None = None
    current_medications_note: str | None = None
    onboarding_completed: bool = False
    onboarding_completed_at: datetime | None = None
    profile_completion: int = 0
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
    gender: str | None = Field(default=None, max_length=30)
    preferred_language: str | None = Field(default=None, max_length=40)
    address_line1: str | None = Field(default=None, max_length=250)
    address_line2: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, max_length=100)
    emergency_contact_name: str | None = Field(default=None, max_length=150)
    emergency_contact_relationship: str | None = Field(default=None, max_length=60)
    emergency_contact_phone: str | None = Field(default=None, max_length=20)
    blood_group: str | None = Field(default=None, max_length=10)
    known_allergies_note: str | None = Field(default=None, max_length=1000)
    chronic_conditions_note: str | None = Field(default=None, max_length=1000)
    current_medications_note: str | None = Field(default=None, max_length=1000)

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

    @field_validator("phone", "emergency_contact_phone")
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

    @field_validator(
        "gender",
        "preferred_language",
        "address_line1",
        "address_line2",
        "city",
        "district",
        "state",
        "postal_code",
        "country",
        "emergency_contact_name",
        "emergency_contact_relationship",
        "blood_group",
        "known_allergies_note",
        "chronic_conditions_note",
        "current_medications_note",
    )
    @classmethod
    def normalize_optional_strings(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, max_len=1000)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "PatientProfileUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided.")
        return self


class PatientOnboardingRequest(BaseModel):
    """Multi-step onboarding completion payload for a verified Patient."""

    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    date_of_birth: date
    phone: str = Field(min_length=7, max_length=20)
    gender: str | None = Field(default=None, max_length=30)
    preferred_language: str | None = Field(default=None, max_length=40)
    address_line1: str | None = Field(default=None, max_length=250)
    address_line2: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default="India", max_length=100)
    emergency_contact_name: str | None = Field(default=None, max_length=150)
    emergency_contact_relationship: str | None = Field(default=None, max_length=60)
    emergency_contact_phone: str | None = Field(default=None, max_length=20)
    blood_group: str | None = Field(default=None, max_length=10)
    known_allergies_note: str | None = Field(default=None, max_length=1000)
    chronic_conditions_note: str | None = Field(default=None, max_length=1000)
    current_medications_note: str | None = Field(default=None, max_length=1000)
    privacy_notice_accepted: bool = True
    sms_reminders_consent: bool = False
    email_reminders_consent: bool = True

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_required_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        if value < date(1900, 1, 1):
            raise ValueError("Date of birth must be on or after 1900-01-01.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_required_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) > 20 or not _PHONE_PATTERN.match(cleaned):
            raise ValueError("Phone number format is invalid.")
        return cleaned

    @field_validator("emergency_contact_phone")
    @classmethod
    def validate_optional_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) > 20 or not _PHONE_PATTERN.match(cleaned):
            raise ValueError("Emergency contact phone number format is invalid.")
        return cleaned

    @model_validator(mode="after")
    def require_privacy_notice(self) -> "PatientOnboardingRequest":
        if not self.privacy_notice_accepted:
            raise ValueError("Privacy notice acknowledgement is required.")
        return self


class PatientProfileCompletionResponse(BaseModel):
    percentage: int
    onboarding_completed: bool
    completed_fields: list[str]
    missing_fields: list[str]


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


class PatientDashboardPatientSummary(BaseModel):
    patient_id: int
    display_name: str
    first_name: str
    last_name: str
    email: str | None
    email_verified: bool
    onboarding_completed: bool
    profile_completion: int


class PatientDashboardStatistics(BaseModel):
    upcoming_appointments: int
    total_appointments: int
    prescriptions: int
    medical_records: int


class PatientNextAppointmentSummary(BaseModel):
    appointment_id: int
    doctor_name: str
    hospital_name: str
    department_name: str | None = None
    scheduled_at: datetime
    appointment_mode: str
    status: str


class PatientNotificationItem(BaseModel):
    notification_id: int
    notification_type: str
    channel: str
    status: str
    scheduled_at: datetime
    created_at: datetime
    read_at: datetime | None = None
    is_read: bool


class PatientNotificationsResponse(BaseModel):
    unread_count: int
    items: list[PatientNotificationItem]


class PatientDashboardResponse(BaseModel):
    patient: PatientDashboardPatientSummary
    statistics: PatientDashboardStatistics
    next_appointment: PatientNextAppointmentSummary | None
    unread_notifications_count: int
    recent_notifications: list[PatientNotificationItem]
