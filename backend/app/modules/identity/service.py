"""Identity resolution, MFA policy, resource authorization, and audit event service."""

from typing import Literal

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.logging import get_logger
from app.core.security import AuthenticatedUser
from app.modules.identity.repository import IdentityRepositoryProtocol, ProvisionPatientResult
from app.modules.identity.schemas import AuthenticatedPrincipal, PatientRegistrationRequest
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

logger = get_logger(__name__)

ResourceKind = Literal[
    "Appointment",
    "AuditEvent",
    "PatientRecordAccessLog",
    "MedicalDocument",
    "ConsultationNote",
    "Prescription",
    "PatientProfile",
    "DoctorSchedule",
]
ResourceAction = Literal["read", "create", "update", "delete"]

_ADMIN_FORBIDDEN_RESOURCES: frozenset[ResourceKind] = frozenset(
    {
        "AuditEvent",
        "PatientRecordAccessLog",
        "MedicalDocument",
        "ConsultationNote",
        "Prescription",
    }
)


class IdentityService:
    """Resolves verified Entra JWTs against UserAccount/UserRole and enforces RBAC + SDR-19/20."""

    def __init__(self, repository: IdentityRepositoryProtocol) -> None:
        self._repository = repository

    def register_patient(
        self,
        token_user: AuthenticatedUser,
        payload: PatientRegistrationRequest,
        *,
        correlation_id: str | None = None,
    ) -> ProvisionPatientResult:
        """Atomically and idempotently provision a Patient account from an Entra External ID JWT."""
        if token_user.identity_provider != IdentityProvider.ENTRA_EXTERNAL_ID:
            logger.warning(
                "patient_registration_provider_rejected",
                identity_provider=token_user.identity_provider.value,
                correlation_id=correlation_id,
            )
            self._repository.record_audit_event(
                actor_user_id=None,
                event_type="AuthzProviderBoundaryDenied",
                entity_name="UserAccount",
                entity_id=None,
                event_summary=(
                    "Rejected patient self-registration from non-patient provider "
                    f"{token_user.identity_provider.value}."
                ),
                correlation_id=correlation_id,
            )
            raise AuthorizationError(
                "Only Microsoft Entra External ID patient accounts may self-register."
            )

        if not payload.privacy_notice_accepted:
            raise AuthorizationError("Privacy Notice acknowledgment is required.")

        display_name = f"{payload.first_name} {payload.last_name}".strip()[:150]
        return self._repository.provision_patient_account(
            identity_provider=token_user.identity_provider.value,
            external_subject_id=token_user.subject_id,
            email=token_user.email,
            display_name=display_name,
            first_name=payload.first_name,
            last_name=payload.last_name,
            sms_reminders_consent=payload.sms_reminders_consent,
            email_reminders_consent=payload.email_reminders_consent,
            correlation_id=correlation_id,
        )

    def resolve_principal(
        self,
        token_user: AuthenticatedUser,
        *,
        correlation_id: str | None = None,
    ) -> AuthenticatedPrincipal:
        """Resolve a verified JWT principal against the database without trusting token roles."""
        account = self._repository.get_user_by_external_identity(
            identity_provider=token_user.identity_provider.value,
            external_subject_id=token_user.subject_id,
        )
        if account is None:
            logger.warning(
                "identity_not_provisioned",
                identity_provider=token_user.identity_provider.value,
                correlation_id=correlation_id,
            )
            self._repository.record_audit_event(
                actor_user_id=None,
                event_type="AuthIdentityNotFound",
                entity_name="UserAccount",
                entity_id=None,
                event_summary=(
                    "Rejected authenticated token with no matching UserAccount for provider "
                    f"{token_user.identity_provider.value}."
                ),
                correlation_id=correlation_id,
            )
            raise AuthenticationError("User account is not provisioned.")

        if account.account_status != AccountStatus.ACTIVE.value:
            logger.warning(
                "identity_account_inactive",
                user_id=account.user_id,
                account_status=account.account_status,
                correlation_id=correlation_id,
            )
            self._repository.record_audit_event(
                actor_user_id=account.user_id,
                event_type="AuthAccountInactive",
                entity_name="UserAccount",
                entity_id=str(account.user_id),
                event_summary=f"Blocked access for {account.account_status} UserAccount.",
                correlation_id=correlation_id,
            )
            raise AuthorizationError("User account is not active.")

        db_roles = frozenset(self._repository.get_active_roles_for_user(user_id=account.user_id))
        if not db_roles:
            logger.warning(
                "identity_no_active_roles",
                user_id=account.user_id,
                correlation_id=correlation_id,
            )
            self._repository.record_audit_event(
                actor_user_id=account.user_id,
                event_type="AuthNoActiveRoles",
                entity_name="UserRole",
                entity_id=str(account.user_id),
                event_summary="Blocked access for UserAccount with no active roles.",
                correlation_id=correlation_id,
            )
            raise AuthorizationError("No active roles assigned to user account.")

        patient_id = (
            self._repository.get_patient_id_for_user(user_id=account.user_id)
            if RoleName.PATIENT in db_roles
            else None
        )
        doctor_id = (
            self._repository.get_doctor_id_for_user(user_id=account.user_id)
            if RoleName.DOCTOR in db_roles
            else None
        )

        return AuthenticatedPrincipal(
            user_id=account.user_id,
            subject_id=account.external_subject_id,
            identity_provider=IdentityProvider(account.identity_provider),
            email=account.email or token_user.email,
            display_name=account.display_name,
            account_status=AccountStatus(account.account_status),
            roles=db_roles,
            mfa_verified=token_user.mfa_verified,
            patient_id=patient_id,
            doctor_id=doctor_id,
        )

    def enforce_principal_roles(
        self,
        principal: AuthenticatedPrincipal,
        allowed_roles: set[RoleName] | frozenset[RoleName],
        *,
        require_mfa: bool = True,
        correlation_id: str | None = None,
    ) -> AuthenticatedPrincipal:
        """Enforce DB-backed role membership and SDR-20 Doctor/Admin MFA requirement."""
        if not principal.has_any_role(allowed_roles):
            self._repository.record_audit_event(
                actor_user_id=principal.user_id,
                event_type="AuthzRoleDenied",
                entity_name="UserRole",
                entity_id=str(principal.user_id),
                event_summary="Denied operation due to insufficient role membership.",
                correlation_id=correlation_id,
            )
            raise AuthorizationError("You do not have permission to perform this operation.")

        if (
            require_mfa
            and (principal.has_role(RoleName.DOCTOR) or principal.has_role(RoleName.ADMIN))
            and not principal.mfa_verified
        ):
            logger.warning(
                "workforce_mfa_rejected",
                identity_provider=principal.identity_provider.value,
                is_doctor=principal.has_role(RoleName.DOCTOR),
                is_admin=principal.has_role(RoleName.ADMIN),
                mfa_verified=principal.mfa_verified,
                correlation_id=correlation_id,
            )
            self._repository.record_audit_event(
                actor_user_id=principal.user_id,
                event_type="AuthzMfaRequired",
                entity_name="UserAccount",
                entity_id=str(principal.user_id),
                event_summary="Denied workforce access due to missing MFA assurance claim.",
                correlation_id=correlation_id,
            )
            raise AuthorizationError(
                "Multi-factor authentication (MFA) is required for doctors and administrators."
            )

        return principal

    def ensure_patient_ownership(
        self,
        principal: AuthenticatedPrincipal,
        target_patient_id: int,
        *,
        correlation_id: str | None = None,
    ) -> None:
        """Ensure a Patient caller can access only their own PatientID."""
        if not principal.has_role(RoleName.PATIENT) or principal.patient_id != target_patient_id:
            self._repository.record_audit_event(
                actor_user_id=principal.user_id,
                event_type="AuthzPatientOwnershipDenied",
                entity_name="Patient",
                entity_id=str(target_patient_id),
                event_summary="Denied cross-patient record access.",
                correlation_id=correlation_id,
            )
            raise AuthorizationError("You may only access your own patient records.")

    def ensure_doctor_ownership(
        self,
        principal: AuthenticatedPrincipal,
        target_doctor_id: int,
        *,
        correlation_id: str | None = None,
    ) -> None:
        """Ensure an MFA-verified Doctor caller can mutate only their own DoctorID."""
        self.enforce_principal_roles(
            principal, {RoleName.DOCTOR}, require_mfa=True, correlation_id=correlation_id
        )
        if principal.doctor_id != target_doctor_id:
            self._repository.record_audit_event(
                actor_user_id=principal.user_id,
                event_type="AuthzDoctorOwnershipDenied",
                entity_name="Doctor",
                entity_id=str(target_doctor_id),
                event_summary="Denied cross-doctor resource access.",
                correlation_id=correlation_id,
            )
            raise AuthorizationError("You may only access your own doctor resources.")

    def ensure_resource_access(
        self,
        principal: AuthenticatedPrincipal,
        resource: ResourceKind,
        action: ResourceAction,
        *,
        owner_patient_id: int | None = None,
        owner_doctor_id: int | None = None,
        has_care_relationship: bool = False,
        correlation_id: str | None = None,
    ) -> None:
        """Enforce SDR-19 Admin restrictions and Patient/Doctor resource-level authorization."""
        if principal.has_role(RoleName.ADMIN):
            self.enforce_principal_roles(
                principal, {RoleName.ADMIN}, require_mfa=True, correlation_id=correlation_id
            )
            if resource in _ADMIN_FORBIDDEN_RESOURCES:
                self._repository.record_audit_event(
                    actor_user_id=principal.user_id,
                    event_type="AuthzAdminBoundaryDenied",
                    entity_name=resource,
                    entity_id=None,
                    event_summary=f"Denied Admin direct access to {resource} (SDR-19).",
                    correlation_id=correlation_id,
                )
                raise AuthorizationError(
                    f"Hospital administrators do not have direct access to {resource}."
                )
            if resource == "Appointment" and action != "read":
                self._repository.record_audit_event(
                    actor_user_id=principal.user_id,
                    event_type="AuthzAdminAppointmentMutationDenied",
                    entity_name="Appointment",
                    entity_id=None,
                    event_summary="Denied Admin write on Appointment (read-only per SDR-19).",
                    correlation_id=correlation_id,
                )
                raise AuthorizationError(
                    "Hospital administrators have read-only access to appointments."
                )
            return

        if principal.has_role(RoleName.DOCTOR):
            self.enforce_principal_roles(
                principal, {RoleName.DOCTOR}, require_mfa=True, correlation_id=correlation_id
            )
            if resource == "DoctorSchedule":
                if owner_doctor_id is not None and principal.doctor_id == owner_doctor_id:
                    return
                raise AuthorizationError("Doctors may only modify their own schedule.")
            if resource in {"AuditEvent", "PatientRecordAccessLog"}:
                raise AuthorizationError(f"Doctors do not have direct access to {resource}.")
            if (owner_doctor_id is not None and principal.doctor_id == owner_doctor_id) or (
                has_care_relationship
            ):
                return
            raise AuthorizationError("Doctor lacks an active care relationship for this record.")

        if principal.has_role(RoleName.PATIENT):
            if resource in {"AuditEvent", "PatientRecordAccessLog", "DoctorSchedule"}:
                raise AuthorizationError(f"Patients do not have access to {resource}.")
            if owner_patient_id is not None and principal.patient_id == owner_patient_id:
                return
            raise AuthorizationError("Patients may only access their own records.")

        raise AuthorizationError("You do not have permission to perform this operation.")
