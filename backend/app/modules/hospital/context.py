"""Trusted multi-hospital tenant context and membership verification (M2.2B)."""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select, true
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    DomainValidationError,
    ServiceUnavailableError,
)
from app.core.telemetry import SecurityEventName, emit_security_event
from app.modules.hospital.models import (
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
)
from app.modules.identity.models import Role
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, DoctorStatus, HospitalStatus

_CLINICAL_OR_TENANT_ROLES: tuple[RoleName, ...] = (
    RoleName.HOSPITAL_ADMIN,
    RoleName.DOCTOR,
    RoleName.PATIENT,
)


@dataclass(frozen=True, slots=True)
class HospitalContext:
    """Immutable, database-verified tenant context for a single request.

    Never construct this directly from an HTTP header; obtain it exclusively via
    ``HospitalContextService.resolve_context`` or ``require_hospital_context``.
    """

    hospital_id: int
    hospital_code: str
    user_id: int
    effective_role: RoleName
    hospital_name: str | None = None
    doctor_id: int | None = None
    patient_id: int | None = None


@dataclass(frozen=True, slots=True)
class HospitalTenantRecord:
    """Minimal hospital record required for tenant context resolution."""

    hospital_id: int
    hospital_code: str
    hospital_name: str
    hospital_status: HospitalStatus


class HospitalTenantRepositoryProtocol(Protocol):
    """Persistence contract for resolving hospital and membership state."""

    def get_hospital_by_id(self, hospital_id: int) -> HospitalTenantRecord | None: ...

    def has_active_membership(
        self, *, hospital_id: int, user_id: int, role_name: RoleName
    ) -> bool: ...

    def has_active_hospital_doctor(self, *, hospital_id: int, doctor_id: int) -> bool: ...

    def has_active_hospital_patient(self, *, hospital_id: int, patient_id: int) -> bool: ...


class SqlHospitalTenantRepository:
    """SQLAlchemy-backed repository for M1 hospital and membership tables."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_hospital_by_id(self, hospital_id: int) -> HospitalTenantRecord | None:
        stmt = select(Hospital).where(Hospital.hospital_id == hospital_id)
        hospital = self._session.execute(stmt).scalar_one_or_none()
        if hospital is None:
            return None
        return HospitalTenantRecord(
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            hospital_status=HospitalStatus(hospital.hospital_status),
        )

    def has_active_membership(self, *, hospital_id: int, user_id: int, role_name: RoleName) -> bool:
        stmt = (
            select(HospitalMembership.membership_id)
            .join(Role, HospitalMembership.role_id == Role.role_id)
            .where(
                HospitalMembership.hospital_id == hospital_id,
                HospitalMembership.user_id == user_id,
                Role.role_name == role_name.value,
                HospitalMembership.is_active == true(),
            )
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def has_active_hospital_doctor(self, *, hospital_id: int, doctor_id: int) -> bool:
        stmt = select(HospitalDoctor.hospital_doctor_id).where(
            HospitalDoctor.hospital_id == hospital_id,
            HospitalDoctor.doctor_id == doctor_id,
            HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def has_active_hospital_patient(self, *, hospital_id: int, patient_id: int) -> bool:
        stmt = select(HospitalPatient.hospital_patient_id).where(
            HospitalPatient.hospital_id == hospital_id,
            HospitalPatient.patient_id == patient_id,
            HospitalPatient.is_active == true(),
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None


def parse_hospital_id_header(raw_hospital_id: str | None) -> int:
    """Strictly parse X-Hospital-ID as a positive integer (> 0)."""
    if raw_hospital_id is None:
        raise DomainValidationError(
            "X-Hospital-ID header is required.",
            error_code="missing_hospital_id",
        )
    if not raw_hospital_id or not raw_hospital_id.isascii() or not raw_hospital_id.isdigit():
        raise DomainValidationError(
            "X-Hospital-ID must be a positive integer.",
            error_code="invalid_hospital_id",
        )
    hospital_id = int(raw_hospital_id)
    if hospital_id <= 0:
        raise DomainValidationError(
            "X-Hospital-ID must be a positive integer.",
            error_code="invalid_hospital_id",
        )
    return hospital_id


class HospitalContextService:
    """Fail-closed resolver that builds a trusted HospitalContext from principal + DB state."""

    def __init__(self, repository: HospitalTenantRepositoryProtocol) -> None:
        self._repository = repository

    def resolve_context(
        self,
        *,
        principal: AuthenticatedPrincipal,
        raw_hospital_id: str | None,
        allowed_roles: frozenset[RoleName] | None = None,
        correlation_id: str | None = None,
    ) -> HospitalContext:
        if principal.has_role(RoleName.SUPER_ADMIN):
            emit_security_event(
                SecurityEventName.AUTHZ_SUPERADMIN_CLINICAL_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="superadmin_hospital_context_denied",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
            )
            raise AuthorizationError(
                "SuperAdmin accounts cannot access hospital-scoped endpoints.",
                error_code="superadmin_hospital_context_denied",
            )

        if principal.account_status != AccountStatus.ACTIVE:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="inactive_account_hospital_context_denied",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
            )
            raise AuthorizationError(
                "Active account status is required for hospital access.",
                error_code="inactive_account",
            )

        try:
            hospital_id = parse_hospital_id_header(raw_hospital_id)
        except DomainValidationError as exc:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code=exc.error_code,
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
            )
            raise

        effective_allowed_roles = (
            frozenset(r for r in allowed_roles if r != RoleName.SUPER_ADMIN)
            if allowed_roles is not None
            else frozenset(_CLINICAL_OR_TENANT_ROLES)
        )
        candidate_roles = [
            role
            for role in _CLINICAL_OR_TENANT_ROLES
            if role in effective_allowed_roles and principal.has_role(role)
        ]
        if not candidate_roles:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="role_not_permitted_for_hospital_context",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                metadata={"hospital_id": hospital_id},
            )
            raise AuthorizationError(
                "Insufficient role permissions for this hospital endpoint.",
                error_code="insufficient_role",
            )

        try:
            resolved_role = self._resolve_active_role(
                principal=principal,
                hospital_id=hospital_id,
                candidate_roles=candidate_roles,
            )
        except (SQLAlchemyError, RuntimeError) as exc:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="HIGH",
                outcome="FAILED",
                reason_code="hospital_membership_lookup_failed",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                metadata={"hospital_id": hospital_id},
            )
            raise ServiceUnavailableError(
                "Unable to verify hospital membership at this time."
            ) from exc

        if resolved_role is None:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="hospital_access_denied",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                metadata={"hospital_id": hospital_id},
            )
            raise AuthorizationError(
                "Access to the requested hospital is denied.",
                error_code="hospital_access_denied",
            )

        if principal.must_change_password:
            raise AuthorizationError(
                "You must change your password before accessing hospital clinical resources.",
                error_code="PASSWORD_CHANGE_REQUIRED",
            )

        doctor_local_mfa_enforced = (
            resolved_role == RoleName.DOCTOR and get_settings().doctor_mfa_required
        )
        if (
            (
                principal.auth_method not in ("local_password", "google_oauth")
                or doctor_local_mfa_enforced
            )
            and resolved_role in {RoleName.HOSPITAL_ADMIN, RoleName.DOCTOR}
            and principal.mfa_verified is not True
        ):
            emit_security_event(
                SecurityEventName.AUTHENTICATION_MFA_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="WORKFORCE_MFA_REQUIRED",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                target_identity_ref=f"UserAccount:{principal.user_id}",
                metadata={"hospital_id": hospital_id, "role": resolved_role.value},
            )
            raise AuthorizationError(
                "Multi-factor authentication (MFA) is required for doctors and administrators.",
                error_code="mfa_required",
            )

        try:
            hospital = self._repository.get_hospital_by_id(hospital_id)
        except (SQLAlchemyError, RuntimeError) as exc:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="HIGH",
                outcome="FAILED",
                reason_code="hospital_lookup_failed",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                metadata={"hospital_id": hospital_id},
            )
            raise ServiceUnavailableError(
                "Unable to verify hospital context at this time."
            ) from exc

        if hospital is None:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="hospital_access_denied",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                metadata={"hospital_id": hospital_id},
            )
            raise AuthorizationError(
                "Access to the requested hospital is denied.",
                error_code="hospital_access_denied",
            )

        if hospital.hospital_status != HospitalStatus.ACTIVE:
            emit_security_event(
                SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="hospital_not_active",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                metadata={
                    "hospital_id": hospital_id,
                    "hospital_status": hospital.hospital_status.value,
                },
            )
            raise AuthorizationError(
                "Requested hospital is not active.",
                error_code="hospital_not_active",
            )

        return HospitalContext(
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            user_id=principal.user_id,
            effective_role=resolved_role,
            hospital_name=hospital.hospital_name,
            doctor_id=principal.doctor_id if resolved_role == RoleName.DOCTOR else None,
            patient_id=principal.patient_id if resolved_role == RoleName.PATIENT else None,
        )

    def _resolve_active_role(
        self,
        *,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        candidate_roles: list[RoleName],
    ) -> RoleName | None:
        for role in candidate_roles:
            if role == RoleName.HOSPITAL_ADMIN:
                if self._repository.has_active_membership(
                    hospital_id=hospital_id,
                    user_id=principal.user_id,
                    role_name=RoleName.HOSPITAL_ADMIN,
                ):
                    return RoleName.HOSPITAL_ADMIN
            elif (
                role == RoleName.DOCTOR
                and principal.doctor_id is not None
                and self._repository.has_active_hospital_doctor(
                    hospital_id=hospital_id,
                    doctor_id=principal.doctor_id,
                )
                and self._repository.has_active_membership(
                    hospital_id=hospital_id,
                    user_id=principal.user_id,
                    role_name=RoleName.DOCTOR,
                )
            ):
                return RoleName.DOCTOR
            elif (
                role == RoleName.PATIENT
                and principal.patient_id is not None
                and self._repository.has_active_hospital_patient(
                    hospital_id=hospital_id,
                    patient_id=principal.patient_id,
                )
            ):
                return RoleName.PATIENT
        return None


def validate_hospital_id_value(hospital_id: int) -> int:
    """Validate that a programmatic hospital_id is a positive integer (rejects bool/<=0)."""
    if isinstance(hospital_id, bool) or not isinstance(hospital_id, int) or hospital_id <= 0:
        raise DomainValidationError(
            "Valid positive hospital_id is required.",
            error_code="invalid_hospital_id",
        )
    return hospital_id


def ensure_same_hospital_ownership(
    *,
    expected_hospital_id: int,
    related_hospital_ids: dict[str, int | None],
    actor_user_id: int | None = None,
    correlation_id: str | None = None,
) -> None:
    """Fail-closed guard ensuring all related records belong to expected_hospital_id."""
    validate_hospital_id_value(expected_hospital_id)
    mismatched = [
        name
        for name, actual_id in related_hospital_ids.items()
        if actual_id is None
        or isinstance(actual_id, bool)
        or not isinstance(actual_id, int)
        or actual_id != expected_hospital_id
    ]
    if mismatched:
        emit_security_event(
            SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
            severity="WARNING",
            outcome="DENIED",
            reason_code="cross_hospital_resource_reference_denied",
            correlation_id=correlation_id,
            actor_user_id=actor_user_id,
            metadata={
                "expected_hospital_id": expected_hospital_id,
                "mismatched_resources": mismatched,
            },
        )
        raise AuthorizationError(
            "Cross-hospital resource reference is not permitted.",
            error_code="cross_hospital_resource_reference_denied",
        )
