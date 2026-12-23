"""Pydantic request and response schemas for Doctor Portal dual auth & password lifecycle."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or "@" not in cleaned or len(cleaned) > 254:
        raise ValueError("A valid email address is required.")
    return cleaned


class DoctorPasswordLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class DoctorPasswordLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    must_change_password: bool
    user_id: int
    email: str
    display_name: str
    auth_method: Literal["local_password"] = "local_password"


class DoctorActivationStatusResponse(BaseModel):
    status: Literal["valid", "expired", "revoked", "consumed", "invalid"]
    email_masked: str | None = None
    hospital_name: str | None = None
    doctor_name: str | None = None
    expires_at: datetime | None = None
    detail: str


class DoctorActivateAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class DoctorActivateAccountResponse(BaseModel):
    status: Literal["activated"] = "activated"
    email: str
    hospital_name: str | None = None
    message: str


class DoctorChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class DoctorChangePasswordResponse(BaseModel):
    status: Literal["password_updated"] = "password_updated"
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    must_change_password: bool = False
    message: str


class DoctorForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class DoctorGenericMessageResponse(BaseModel):
    status: str
    message: str


class DoctorResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class DoctorLinkLocalPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class DoctorLinkLocalPasswordResponse(BaseModel):
    status: Literal["local_password_linked"] = "local_password_linked"
    email: str
    entra_oid_preserved: bool = True
    message: str
