"""Pydantic v2 request and response schemas for Patient Portal authentication."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _normalize_email_input(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or "@" not in cleaned or len(cleaned) > 254:
        raise ValueError("Enter a valid email address.")
    return cleaned


class PatientRegisterRequest(BaseModel):
    """Self-service registration payload for a new Patient account."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=256)
    confirm_password: str = Field(min_length=8, max_length=256)
    privacy_consent: bool
    terms_consent: bool

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return normalized

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)

    @model_validator(mode="after")
    def validate_passwords_and_consent(self) -> PatientRegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("Password and confirmation password must match.")
        if not self.privacy_consent or not self.terms_consent:
            raise ValueError("You must agree to the Terms and Privacy Policy.")
        return self


class PatientRegisterResponse(BaseModel):
    """Safe public registration response without leaking account existence or tokens."""

    message: str
    next_step: Literal["email_verification", "login"]


class PatientVerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)


class PatientVerifyEmailResponse(BaseModel):
    status: Literal["verified", "already_verified"]
    message: str


class PatientResendVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class PatientGenericMessageResponse(BaseModel):
    status: str
    message: str


class PatientPasswordLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class PatientLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user_id: int
    patient_id: int
    email: str
    display_name: str
    auth_method: Literal["local_password", "google_oauth"]
    onboarding_completed: bool


class PatientForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email_input(value)


class PatientResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=8, max_length=256)
    confirm_password: str = Field(min_length=8, max_length=256)

    @model_validator(mode="after")
    def validate_passwords_match(self) -> PatientResetPasswordRequest:
        if self.new_password != self.confirm_password:
            raise ValueError("New password and confirmation password must match.")
        return self


class PatientChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)
    confirm_password: str = Field(min_length=8, max_length=256)

    @model_validator(mode="after")
    def validate_passwords_match(self) -> PatientChangePasswordRequest:
        if self.new_password != self.confirm_password:
            raise ValueError("New password and confirmation password must match.")
        return self


class PatientChangePasswordResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    message: str


class PatientGoogleOAuthConfigResponse(BaseModel):
    enabled: bool


class PatientGoogleOAuthAuthorizeResponse(BaseModel):
    authorize_url: str
    state: str


class PatientGoogleOAuthCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=1, max_length=2048)
