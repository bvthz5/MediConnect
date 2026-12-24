"""Pydantic request and response schemas for HospitalAdmin local & Google OAuth auth."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.email_validation import normalize_email_address


def _normalize_email(value: str) -> str:
    cleaned = normalize_email_address(value)
    if not cleaned or "@" not in cleaned or len(cleaned) > 254:
        raise ValueError("A valid email address is required.")
    return cleaned


class HospitalAdminPasswordLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class HospitalAdminAuthLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    must_change_password: bool = False
    user_id: int
    email: str
    display_name: str
    auth_method: Literal["local_password", "google_oauth"]


class HospitalAdminActivationStatusResponse(BaseModel):
    status: Literal["valid", "expired", "revoked", "consumed", "invalid"]
    email_masked: str | None = None
    hospital_name: str | None = None
    admin_name: str | None = None
    expires_at: datetime | None = None
    detail: str


class HospitalAdminActivateAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)
    accept_terms: bool = True


class HospitalAdminActivateAccountResponse(BaseModel):
    status: Literal["activated"] = "activated"
    email: str
    hospital_name: str | None = None
    message: str


class HospitalAdminChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class HospitalAdminChangePasswordResponse(BaseModel):
    status: Literal["password_updated"] = "password_updated"
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    must_change_password: bool = False
    message: str


class HospitalAdminForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class HospitalAdminGenericMessageResponse(BaseModel):
    status: str
    message: str


class HospitalAdminResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class GoogleOAuthConfigResponse(BaseModel):
    enabled: bool
    provider: Literal["google"] = "google"


class GoogleOAuthAuthorizeResponse(BaseModel):
    authorize_url: str
    state: str


class GoogleOAuthCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=4, max_length=2048)
    state: str = Field(min_length=16, max_length=2048)
