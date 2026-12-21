"""Pydantic v2 schemas and server-side validation for Hospital Configuration."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.exceptions import ErrorDetail

_EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\-\s()]{5,18}[0-9]$")


def _normalize_required_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    normalized = " ".join(value.strip().split())
    if len(normalized) < min_len:
        raise ValueError(f"{field_label} must be at least {min_len} characters.")
    if len(normalized) > max_len:
        raise ValueError(f"{field_label} must be at most {max_len} characters.")
    return normalized


class HospitalProfilePayload(BaseModel):
    """Hospital identity fields mapped to canonical ConfigKey entries."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=150)
    registration_number: str = Field(min_length=2, max_length=80)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _normalize_required_text(value, field_label="Hospital name", min_len=2, max_len=150)

    @field_validator("registration_number")
    @classmethod
    def validate_registration_number(cls, value: str) -> str:
        return _normalize_required_text(
            value, field_label="Registration number", min_len=2, max_len=80
        )


class HospitalContactPayload(BaseModel):
    """Hospital contact fields mapped to canonical ConfigKey entries."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(min_length=7, max_length=20)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if len(cleaned) > 254 or not _EMAIL_PATTERN.match(cleaned):
            raise ValueError("Hospital contact email address is invalid.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 7 or len(cleaned) > 20 or not _PHONE_PATTERN.match(cleaned):
            raise ValueError("Hospital telephone number format is invalid.")
        return cleaned


class HospitalAddressPayload(BaseModel):
    """Hospital facility address fields mapped to canonical ConfigKey entries."""

    model_config = ConfigDict(extra="forbid")

    line1: str = Field(min_length=2, max_length=250)
    line2: str | None = Field(default=None, max_length=250)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    country: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(min_length=2, max_length=20)

    @field_validator("line1")
    @classmethod
    def validate_line1(cls, value: str) -> str:
        return _normalize_required_text(value, field_label="Address line 1", min_len=2, max_len=250)

    @field_validator("line2")
    @classmethod
    def validate_line2(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if not normalized:
            return None
        if len(normalized) > 250:
            raise ValueError("Address line 2 must be at most 250 characters.")
        return normalized

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str) -> str:
        return _normalize_required_text(value, field_label="City", min_len=2, max_len=100)

    @field_validator("state")
    @classmethod
    def validate_state(cls, value: str) -> str:
        return _normalize_required_text(value, field_label="State", min_len=2, max_len=100)

    @field_validator("country")
    @classmethod
    def validate_country(cls, value: str) -> str:
        return _normalize_required_text(value, field_label="Country", min_len=2, max_len=100)

    @field_validator("postal_code")
    @classmethod
    def validate_postal_code(cls, value: str) -> str:
        return _normalize_required_text(value, field_label="Postal code", min_len=2, max_len=20)


class HospitalIdentityInfo(BaseModel):
    """Authoritative read-only hospital identity sourced from dbo.Hospital."""

    model_config = ConfigDict(extra="forbid")

    hospital_id: int
    hospital_code: str
    hospital_name: str
    registration_number: str
    hospital_status: str


class PartialContactPayload(BaseModel):
    """Partial/draft contact payload allowing incremental configuration saves."""

    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if len(cleaned) > 254 or not _EMAIL_PATTERN.match(cleaned):
            raise ValueError("Hospital contact email address is invalid.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            return None
        if len(cleaned) < 7 or len(cleaned) > 20 or not _PHONE_PATTERN.match(cleaned):
            raise ValueError("Hospital telephone number format is invalid.")
        return cleaned


class PartialAddressPayload(BaseModel):
    """Partial/draft address payload allowing incremental configuration saves."""

    model_config = ConfigDict(extra="forbid")

    line1: str | None = Field(default=None, max_length=250)
    line2: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)

    @field_validator("line1", "line2", "city", "state", "country", "postal_code")
    @classmethod
    def normalize_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class HospitalConfigurationDraftRequest(BaseModel):
    """Draft save payload for permitted Hospital Configuration fields (excludes name/code)."""

    model_config = ConfigDict(extra="forbid")

    contact: PartialContactPayload | None = None
    address: PartialAddressPayload | None = None


class HospitalConfigurationUpsertRequest(BaseModel):
    """Atomic create/update payload for structured Hospital Configuration."""

    model_config = ConfigDict(extra="forbid")

    profile: HospitalProfilePayload
    contact: HospitalContactPayload
    address: HospitalAddressPayload


class HospitalConfigurationResponse(BaseModel):
    """Structured Hospital Configuration response from dbo.Hospital + HospitalConfiguration."""

    model_config = ConfigDict(extra="forbid")

    is_configured: bool
    is_active: bool
    is_complete: bool
    completion_percentage: int = 0
    missing_required_fields: list[str]
    hospital_identity: HospitalIdentityInfo | None = None
    profile: HospitalProfilePayload | None
    contact: HospitalContactPayload | PartialContactPayload | None
    address: HospitalAddressPayload | PartialAddressPayload | None
    last_updated_at: datetime | None


class HospitalConfigurationValidationResponse(BaseModel):
    """Non-persisting validation result for proposed Hospital Configuration."""

    model_config = ConfigDict(extra="forbid")

    valid: bool
    is_complete: bool
    errors: list[ErrorDetail] = Field(default_factory=list)
