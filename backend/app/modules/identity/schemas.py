"""Schemas and typed principal context for the identity module."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider

PRIVACY_NOTICE_POLICY_VERSION = "1.0"


@dataclass(frozen=True, slots=True)
class HospitalMembershipRecord:
    """Verified active hospital membership projection for an authenticated principal."""

    hospital_id: int
    hospital_code: str
    hospital_name: str
    hospital_status: HospitalStatus
    role: RoleName
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Database-resolved authenticated user context returned after JWT + DB checks."""

    user_id: int
    subject_id: str
    identity_provider: IdentityProvider
    email: str | None
    display_name: str
    account_status: AccountStatus
    roles: frozenset[RoleName]
    mfa_verified: bool
    patient_id: int | None = None
    doctor_id: int | None = None
    hospital_memberships: tuple[HospitalMembershipRecord, ...] = ()
    auth_method: str = "entra"
    must_change_password: bool = False

    def has_role(self, role: RoleName) -> bool:
        return role in self.roles

    def has_any_role(self, allowed_roles: set[RoleName] | frozenset[RoleName]) -> bool:
        return bool(self.roles & allowed_roles)


class HospitalMembershipSummary(BaseModel):
    """Authorized active hospital membership summary returned by /api/v1/identity/me."""

    hospital_id: int
    hospital_code: str
    hospital_name: str
    hospital_status: HospitalStatus
    role: RoleName
    is_active: bool


class CurrentPrincipalResponse(BaseModel):
    """Verified identity and database-backed role context for the current caller."""

    user_id: int
    subject_id: str
    identity_provider: IdentityProvider
    email: str | None
    display_name: str
    account_status: AccountStatus
    roles: list[RoleName]
    mfa_verified: bool
    mfa_required: bool = False
    patient_id: int | None = None
    doctor_id: int | None = None
    hospital_memberships: list[HospitalMembershipSummary] = Field(default_factory=list)
    auth_method: str = "entra"
    must_change_password: bool = False


class PatientRegistrationRequest(BaseModel):
    """Authenticated patient onboarding payload (SDR-21); rejects identity/role spoofing."""

    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    privacy_notice_accepted: bool
    sms_reminders_consent: bool = False
    email_reminders_consent: bool = False

    @field_validator("first_name", "last_name")
    @classmethod
    def normalize_non_empty_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized

    @field_validator("privacy_notice_accepted")
    @classmethod
    def require_privacy_notice(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Privacy Notice acknowledgment is required to register.")
        return value


class PatientRegistrationResponse(BaseModel):
    """Response returned after atomic, idempotent patient provisioning (SDR-21)."""

    user_id: int
    patient_id: int
    subject_id: str
    identity_provider: IdentityProvider
    email: str | None
    display_name: str
    account_status: AccountStatus
    roles: list[RoleName]
    already_registered: bool


class HospitalAdminInvitationAcceptRequest(BaseModel):
    """Authenticated workforce Entra ID invitation redemption request."""

    model_config = ConfigDict(extra="forbid")

    invitation_id: int | None = Field(default=None, ge=1)


class HospitalAdminInvitationAcceptResponse(BaseModel):
    """Result of verified Microsoft Entra ID HospitalAdmin invitation redemption."""

    invitation_id: int
    membership_id: int
    hospital_id: int
    hospital_code: str
    hospital_name: str
    user_id: int
    email: str
    display_name: str
    roles: list[RoleName]
    invitation_status: Literal["Accepted"]
    delivery_status: str
    already_accepted: bool
