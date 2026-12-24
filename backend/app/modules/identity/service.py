"""Identity resolution, MFA policy, resource authorization, and audit event service."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from sqlalchemy import select

from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, DomainValidationError, NotFoundError
from app.core.logging import get_logger
from app.core.security import AuthenticatedUser
from app.core.telemetry import SecurityEventName, emit_security_event
from app.modules.identity.repository import IdentityRepositoryProtocol, ProvisionPatientResult
from app.modules.identity.schemas import (
    AuthenticatedPrincipal,
    HospitalAdminInvitationAcceptRequest,
    HospitalAdminInvitationAcceptResponse,
    PatientRegistrationRequest,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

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

_MFA_REQUIRED_ROLES: frozenset[RoleName] = frozenset(
    {RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN, RoleName.DOCTOR}
)

_ADMIN_FORBIDDEN_RESOURCES: frozenset[ResourceKind] = frozenset(
    {
        "AuditEvent",
        "PatientRecordAccessLog",
        "MedicalDocument",
        "ConsultationNote",
        "Prescription",
    }
)

_SUPER_ADMIN_FORBIDDEN_RESOURCES: frozenset[ResourceKind] = frozenset(
    {
        "Appointment",
        "AuditEvent",
        "PatientRecordAccessLog",
        "MedicalDocument",
        "ConsultationNote",
        "Prescription",
        "PatientProfile",
        "DoctorSchedule",
    }
)


def _token_email_matches_invited_email(
    token_user: AuthenticatedUser,
    invited_email: str,
) -> bool:
    """Verify token email/UPN claims match the invited recipient (including Entra B2B #EXT# UPN)."""
    target = invited_email.strip().lower()
    target_ext_prefix = f"{target.replace('@', '_')}#ext#@"
    candidates = {
        str(val).strip().lower()
        for val in (
            token_user.email,
            token_user.raw_claims.get("email"),
            token_user.raw_claims.get("preferred_username"),
            token_user.raw_claims.get("upn"),
        )
        if isinstance(val, str) and val.strip()
    }
    if not candidates:
        return True
    return any(c == target or c.startswith(target_ext_prefix) for c in candidates)


class IdentityService:
    """Resolves verified Entra JWTs against UserAccount/UserRole and enforces RBAC + SDR-19/20."""

    def __init__(
        self,
        repository: IdentityRepositoryProtocol,
        session: "Session | None" = None,
        *,
        manage_transactions: bool = True,
    ) -> None:
        self._repository = repository
        self._session = session
        self._manage_transactions = manage_transactions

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
        try:
            result = self._repository.provision_patient_account(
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
        except Exception:
            if self._manage_transactions and self._session is not None:
                self._session.rollback()
            raise

        if self._manage_transactions and self._session is not None:
            self._session.commit()
        return result

    def accept_hospital_admin_invitation(
        self,
        token_user: AuthenticatedUser,
        payload: HospitalAdminInvitationAcceptRequest,
        *,
        correlation_id: str | None = None,
    ) -> HospitalAdminInvitationAcceptResponse:
        """Verify an authenticated Workforce Entra token against a pending invitation.

        Security invariants:
        - Requires Workforce Entra ID (`EntraID`) token (never `EntraExternalID`).
        - Matches strictly on immutable Entra OID (`invited_user_entra_oid == subject_id`),
          never by email alone.
        - Rejects expired, revoked, failed, or mismatched invitations with audit logging.
        - Assigns only `HospitalAdmin` and activates `HospitalMembership` after verification.
        """
        if token_user.identity_provider != IdentityProvider.ENTRA_ID:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="AuthzProviderBoundaryDenied",
                entity_name="UserAccount",
                entity_id=None,
                event_summary=(
                    "Rejected HospitalAdmin invitation acceptance from non-workforce provider "
                    f"{token_user.identity_provider.value}."
                ),
                correlation_id=correlation_id,
            )
            raise AuthorizationError(
                "HospitalAdmin invitations require a Microsoft Entra ID workforce account."
            )

        if not token_user.mfa_verified:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="AuthzMfaRequired",
                entity_name="HospitalAdminInvitation",
                entity_id=str(payload.invitation_id) if payload.invitation_id else None,
                event_summary=(
                    "Rejected HospitalAdmin invitation redemption due to missing MFA assurance."
                ),
                correlation_id=correlation_id,
            )
            emit_security_event(
                SecurityEventName.AUTHENTICATION_MFA_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="INVITATION_MFA_REQUIRED",
                correlation_id=correlation_id,
                metadata={"identity_provider": token_user.identity_provider.value},
            )
            raise AuthorizationError(
                "Multi-factor authentication (MFA) is required to redeem a HospitalAdmin "
                "invitation."
            )

        if self._session is None:
            raise AuthorizationError("Database session is unavailable for invitation verification.")

        from sqlalchemy import func

        from app.modules.hospital.models import (
            Hospital,
            HospitalAdminInvitation,
            HospitalMembership,
        )
        from app.modules.identity.models import Role, UserAccount, UserRole

        normalized_subject = token_user.subject_id.strip().lower()
        if payload.invitation_id is not None:
            inv = self._session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invitation_id == payload.invitation_id
                )
            ).scalar_one_or_none()
        else:
            inv = self._session.execute(
                select(HospitalAdminInvitation)
                .where(
                    func.lower(HospitalAdminInvitation.invited_user_entra_oid)
                    == normalized_subject,
                )
                .order_by(HospitalAdminInvitation.invitation_id.desc())
            ).scalar_one_or_none()

        if inv is None:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="HospitalAdminInvitationIdentityMismatch",
                entity_name="HospitalAdminInvitation",
                entity_id=str(payload.invitation_id) if payload.invitation_id else None,
                event_summary=(
                    "Rejected HospitalAdmin invitation acceptance: no invitation matched "
                    "the verified Microsoft Entra Object ID."
                ),
                correlation_id=correlation_id,
            )
            raise NotFoundError("No matching HospitalAdmin invitation was found for your identity.")

        if not inv.invited_user_entra_oid:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="HospitalAdminInvitationUnbound",
                entity_name="HospitalAdminInvitation",
                entity_id=str(inv.invitation_id),
                event_summary=(
                    "Blocked email-only invitation acceptance because no Entra Object ID "
                    "is bound to the invitation."
                ),
                correlation_id=correlation_id,
                hospital_id=inv.hospital_id,
            )
            raise AuthorizationError(
                "This invitation has not been bound to a verified Microsoft Entra Object ID."
            )

        if inv.invited_user_entra_oid.strip().lower() != normalized_subject:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="HospitalAdminInvitationIdentityMismatch",
                entity_name="HospitalAdminInvitation",
                entity_id=str(inv.invitation_id),
                event_summary=(
                    "Rejected invitation acceptance: authenticated Entra OID does not match "
                    "the invited Entra guest identity."
                ),
                correlation_id=correlation_id,
                hospital_id=inv.hospital_id,
            )
            raise AuthorizationError(
                "Your Microsoft Entra identity does not match this invitation."
            )

        if not _token_email_matches_invited_email(token_user, inv.invited_email):
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="HospitalAdminInvitationEmailMismatch",
                entity_name="HospitalAdminInvitation",
                entity_id=str(inv.invitation_id),
                event_summary=(
                    "Rejected invitation acceptance: authenticated email claim does not match "
                    "the invitation recipient."
                ),
                correlation_id=correlation_id,
                hospital_id=inv.hospital_id,
            )
            raise AuthorizationError("Authenticated email does not match the invitation recipient.")

        now = datetime.now(UTC)
        if inv.invitation_status == "Revoked":
            raise AuthorizationError("This HospitalAdmin invitation has been revoked.")

        if inv.invitation_status == "Failed" and (
            not inv.invited_user_entra_oid or not inv.graph_invitation_id
        ):
            raise DomainValidationError("This invitation failed delivery and cannot be redeemed.")

        exp = (
            inv.expires_at.replace(tzinfo=UTC)
            if inv.expires_at.tzinfo is None
            else inv.expires_at
        )
        if inv.invitation_status == "Expired" or (
            inv.invitation_status in ("Pending", "Failed") and exp <= now
        ):
            if inv.invitation_status != "Expired":
                inv.invitation_status = "Expired"
                inv.updated_at = now
                if self._manage_transactions:
                    self._session.commit()
            raise AuthorizationError("This HospitalAdmin invitation has expired.")

        hospital = self._session.execute(
            select(Hospital).where(Hospital.hospital_id == inv.hospital_id)
        ).scalar_one_or_none()
        membership = self._session.execute(
            select(HospitalMembership).where(
                HospitalMembership.membership_id == inv.membership_id
            )
        ).scalar_one_or_none()
        user = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == inv.user_id)
        ).scalar_one_or_none()
        if hospital is None or membership is None or user is None:
            raise NotFoundError("Invitation target hospital, membership, or user was not found.")
        role = self._session.execute(
            select(Role).where(Role.role_id == membership.role_id)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError("Invitation target role was not found.")

        allowed_invitation_roles = {RoleName.HOSPITAL_ADMIN.value, RoleName.DOCTOR.value}
        if role.role_name not in allowed_invitation_roles:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="InvitationDisallowedRoleBlocked",
                entity_name="HospitalAdminInvitation",
                entity_id=str(inv.invitation_id),
                event_summary=(
                    f"Blocked invitation redemption targeting disallowed role '{role.role_name}'."
                ),
                correlation_id=correlation_id,
                hospital_id=hospital.hospital_id,
            )
            raise AuthorizationError(
                f"Invitations cannot activate the '{role.role_name}' role."
            )

        target_role = RoleName(role.role_name)
        role_prefix = (
            "HospitalAdmin" if target_role == RoleName.HOSPITAL_ADMIN else "Doctor"
        )

        if hospital.hospital_status in ("Suspended", "Inactive"):
            raise AuthorizationError(
                f"Cannot activate {target_role.value} access while hospital "
                f"'{hospital.hospital_code}' is {hospital.hospital_status}."
            )

        existing_super_admin = self._session.execute(
            select(UserRole.user_role_id)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(
                UserRole.user_id == user.user_id,
                Role.role_name == RoleName.SUPER_ADMIN.value,
                UserRole.is_active == True,  # noqa: E712
            )
        ).scalar_one_or_none()
        if existing_super_admin is not None:
            raise AuthorizationError(
                f"SuperAdmin accounts cannot automatically activate {target_role.value} "
                "invitations."
            )

        if inv.invitation_status == "Accepted" and membership.is_active:
            return HospitalAdminInvitationAcceptResponse(
                invitation_id=inv.invitation_id,
                membership_id=membership.membership_id,
                hospital_id=hospital.hospital_id,
                hospital_code=hospital.hospital_code,
                hospital_name=hospital.hospital_name,
                user_id=user.user_id,
                email=user.email or inv.invited_email,
                display_name=user.display_name,
                roles=[target_role],
                invitation_status="Accepted",
                delivery_status=inv.delivery_status,
                already_accepted=True,
            )

        oid_owner = self._session.execute(
            select(UserAccount.user_id).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.external_subject_id) == normalized_subject,
                UserAccount.user_id != user.user_id,
            )
        ).scalar_one_or_none()
        if oid_owner is not None:
            self._record_denial_audit_safely(
                actor_user_id=None,
                event_type="HospitalAdminInvitationIdentityConflict",
                entity_name="HospitalAdminInvitation",
                entity_id=str(inv.invitation_id),
                event_summary=(
                    "Blocked invitation linking because the verified Entra OID is already "
                    "bound to another UserAccount."
                ),
                correlation_id=correlation_id,
                hospital_id=hospital.hospital_id,
            )
            raise AuthorizationError(
                "This Microsoft Entra identity is already linked to another MediConnect account."
            )

        user.external_subject_id = token_user.subject_id.strip()
        user.account_status = AccountStatus.ACTIVE.value
        existing_role = self._session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id,
                UserRole.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        if existing_role is None:
            self._session.add(UserRole(user_id=user.user_id, role_id=role.role_id, is_active=True))
        elif not existing_role.is_active:
            existing_role.is_active = True

        membership.is_active = True
        inv.invitation_status = "Accepted"
        inv.delivery_status = "membership_active"
        inv.delivery_detail = "Invitation redeemed and verified via Microsoft Entra ID."
        inv.redeemed_at = now
        inv.updated_at = now

        for evt, summary in (
            (
                f"{role_prefix}InvitationAccepted",
                f"Invitee '{inv.invited_email}' accepted invitation #{inv.invitation_id}.",
            ),
            (
                f"{role_prefix}IdentityLinked",
                f"Linked verified Entra OID '{token_user.subject_id}' for '{inv.invited_email}'.",
            ),
            (
                f"{role_prefix}MembershipActivated",
                f"Activated {target_role.value} membership #{membership.membership_id} at "
                f"'{hospital.hospital_code}'.",
            ),
        ):
            self._repository.record_audit_event(
                actor_user_id=user.user_id,
                event_type=evt,
                entity_name="HospitalMembership",
                entity_id=str(membership.membership_id),
                event_summary=summary,
                correlation_id=correlation_id,
                hospital_id=hospital.hospital_id,
            )

        if self._manage_transactions:
            self._session.commit()

        return HospitalAdminInvitationAcceptResponse(
            invitation_id=inv.invitation_id,
            membership_id=membership.membership_id,
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            user_id=user.user_id,
            email=user.email or inv.invited_email,
            display_name=user.display_name,
            roles=[target_role],
            invitation_status="Accepted",
            delivery_status=inv.delivery_status,
            already_accepted=False,
        )

    def resolve_principal(
        self,
        token_user: AuthenticatedUser,
        *,
        correlation_id: str | None = None,
    ) -> AuthenticatedPrincipal:
        """Resolve a verified JWT principal against the database without trusting token roles."""
        must_change_password = False
        if token_user.auth_method == "local_password":
            if token_user.local_user_id is None:
                raise AuthorizationError("Invalid local authentication principal.")
            account = self._repository.get_user_by_id(user_id=token_user.local_user_id)
            cred_state = self._repository.get_local_credential_state(
                user_id=token_user.local_user_id
            )
            if account is None or cred_state is None or not cred_state[0]:
                self._record_denial_audit_safely(
                    actor_user_id=token_user.local_user_id,
                    event_type="AuthLocalCredentialDisabled",
                    entity_name="UserLocalCredential",
                    entity_id=str(token_user.local_user_id),
                    event_summary="Rejected local-password token with disabled/missing credential.",
                    correlation_id=correlation_id,
                )
                raise AuthorizationError(
                    "Local password authentication is not enabled for this account."
                )
            must_change_password = cred_state[1]
        elif token_user.auth_method == "google_oauth":
            if token_user.local_user_id is None or self._session is None:
                raise AuthorizationError("Invalid Google OAuth authentication principal.")
            from app.modules.identity.models import UserOAuthIdentity

            account = self._repository.get_user_by_id(user_id=token_user.local_user_id)
            oauth_link = self._session.execute(
                select(UserOAuthIdentity).where(
                    UserOAuthIdentity.user_id == token_user.local_user_id,
                    UserOAuthIdentity.provider == "Google",
                )
            ).scalar_one_or_none()
            if account is None or oauth_link is None:
                raise AuthorizationError("Google identity is not linked to this account.")
        else:
            account = self._repository.get_user_by_external_identity(
                identity_provider=token_user.identity_provider.value,
                external_subject_id=token_user.subject_id,
            )
        if account is None:
            if (
                token_user.identity_provider == IdentityProvider.ENTRA_ID
                and self._session is not None
            ):
                from sqlalchemy import func

                from app.modules.hospital.models import HospitalAdminInvitation

                normalized_subject = token_user.subject_id.strip().lower()
                pending_inv = self._session.execute(
                    select(HospitalAdminInvitation)
                    .where(
                        func.lower(HospitalAdminInvitation.invited_user_entra_oid)
                        == normalized_subject,
                        HospitalAdminInvitation.revoked_at.is_(None),
                        HospitalAdminInvitation.invitation_status.in_(("Pending", "Failed")),
                    )
                    .order_by(HospitalAdminInvitation.invitation_id.desc())
                ).scalar_one_or_none()
                if pending_inv is not None and pending_inv.graph_invitation_id:
                    now = datetime.now(UTC)
                    exp = (
                        pending_inv.expires_at.replace(tzinfo=UTC)
                        if pending_inv.expires_at.tzinfo is None
                        else pending_inv.expires_at
                    )
                    if exp > now:
                        logger.info(
                            "identity_invitation_acceptance_required",
                            invitation_id=pending_inv.invitation_id,
                            correlation_id=correlation_id,
                        )
                        self._record_denial_audit_safely(
                            actor_user_id=None,
                            event_type="AuthInvitationAcceptanceRequired",
                            entity_name="HospitalAdminInvitation",
                            entity_id=str(pending_inv.invitation_id),
                            event_summary=(
                                "Authenticated Entra OID matches a pending invitation awaiting "
                                "onboarding verification."
                            ),
                            correlation_id=correlation_id,
                            hospital_id=pending_inv.hospital_id,
                        )
                        raise AuthorizationError(
                            "Your Microsoft Entra ID invitation is ready to complete. "
                            "Continue to invitation onboarding to verify MFA and activate "
                            "your MediConnect workspace.",
                            error_code="INVITATION_ACCEPTANCE_REQUIRED",
                        )

            logger.warning(
                "identity_not_provisioned",
                identity_provider=token_user.identity_provider.value,
                correlation_id=correlation_id,
            )
            self._record_denial_audit_safely(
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
            raise AuthorizationError(
                "Your Microsoft Entra ID account is authenticated, but no MediConnect user "
                "account is provisioned for it yet.",
                error_code="ACCOUNT_NOT_PROVISIONED",
            )

        if account.account_status != AccountStatus.ACTIVE.value:
            logger.warning(
                "identity_account_inactive",
                user_id=account.user_id,
                account_status=account.account_status,
                correlation_id=correlation_id,
            )
            self._record_denial_audit_safely(
                actor_user_id=account.user_id,
                event_type="AuthAccountInactive",
                entity_name="UserAccount",
                entity_id=str(account.user_id),
                event_summary=f"Blocked access for {account.account_status} UserAccount.",
                correlation_id=correlation_id,
            )
            if account.account_status == AccountStatus.SUSPENDED.value:
                raise AuthorizationError(
                    "User account is suspended and not active. Contact a platform administrator."
                )
            if account.account_status == AccountStatus.DEPROVISIONED.value:
                raise AuthorizationError(
                    "User account has been deprovisioned and is not active."
                )
            raise AuthorizationError("User account is not active.")

        db_roles = frozenset(self._repository.get_active_roles_for_user(user_id=account.user_id))
        if (
            token_user.auth_method in ("local_password", "google_oauth")
            and RoleName.SUPER_ADMIN in db_roles
        ):
            raise AuthorizationError(
                "Platform SuperAdmin accounts must authenticate with Microsoft Entra ID and MFA.",
                error_code="SUPERADMIN_ENTRA_REQUIRED",
            )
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
        hospital_memberships = (
            ()
            if RoleName.SUPER_ADMIN in db_roles
            else tuple(
                self._repository.get_hospital_memberships_for_user(
                    user_id=account.user_id,
                    roles=db_roles,
                    patient_id=patient_id,
                    doctor_id=doctor_id,
                )
            )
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
            hospital_memberships=hospital_memberships,
            auth_method=token_user.auth_method,
            must_change_password=must_change_password,
        )

    def _record_denial_audit_safely(
        self,
        *,
        actor_user_id: int | None,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        event_summary: str,
        correlation_id: str | None,
        hospital_id: int | None = None,
    ) -> None:
        """Persist authorization-denial audit without letting audit failures mask HTTP 403."""
        try:
            self._repository.record_audit_event(
                actor_user_id=actor_user_id,
                event_type=event_type,
                entity_name=entity_name,
                entity_id=entity_id,
                event_summary=event_summary,
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
        except Exception as exc:
            logger.error(
                "authz_denial_audit_write_failed",
                event_type=event_type,
                entity_name=entity_name,
                exc_type=type(exc).__name__,
                correlation_id=correlation_id,
            )

    def enforce_principal_roles(
        self,
        principal: AuthenticatedPrincipal,
        allowed_roles: set[RoleName] | frozenset[RoleName],
        *,
        require_mfa: bool = True,
        allow_pending_password_change: bool = False,
        correlation_id: str | None = None,
        hospital_id: int | None = None,
    ) -> AuthenticatedPrincipal:
        """Enforce DB-backed role membership and SDR-20 Doctor/Admin MFA requirement."""
        if not principal.has_any_role(allowed_roles):
            self._record_denial_audit_safely(
                actor_user_id=principal.user_id,
                event_type="AuthzRoleDenied",
                entity_name="UserRole",
                entity_id=str(principal.user_id),
                event_summary="Denied operation due to insufficient role membership.",
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            raise AuthorizationError("You do not have permission to perform this operation.")

        if principal.must_change_password and not allow_pending_password_change:
            self._record_denial_audit_safely(
                actor_user_id=principal.user_id,
                event_type="AuthzPasswordChangeRequired",
                entity_name="UserLocalCredential",
                entity_id=str(principal.user_id),
                event_summary=(
                    "Blocked access until mandatory first-login password change completes."
                ),
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            raise AuthorizationError(
                "You must change your password before accessing MediConnect.",
                error_code="PASSWORD_CHANGE_REQUIRED",
            )

        doctor_local_mfa_enforced = (
            principal.has_role(RoleName.DOCTOR) and get_settings().doctor_mfa_required
        )
        if (
            (
                principal.auth_method not in ("local_password", "google_oauth")
                or doctor_local_mfa_enforced
            )
            and require_mfa
            and principal.has_any_role(_MFA_REQUIRED_ROLES)
            and not principal.mfa_verified
        ):
            logger.warning(
                "workforce_mfa_rejected",
                identity_provider=principal.identity_provider.value,
                is_doctor=principal.has_role(RoleName.DOCTOR),
                is_hospital_admin=principal.has_role(RoleName.HOSPITAL_ADMIN),
                is_super_admin=principal.has_role(RoleName.SUPER_ADMIN),
                mfa_verified=principal.mfa_verified,
                correlation_id=correlation_id,
            )
            self._record_denial_audit_safely(
                actor_user_id=principal.user_id,
                event_type="AuthzMfaRequired",
                entity_name="UserAccount",
                entity_id=str(principal.user_id),
                event_summary="Denied workforce access due to missing MFA assurance claim.",
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            emit_security_event(
                SecurityEventName.AUTHENTICATION_MFA_DENIED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="WORKFORCE_MFA_REQUIRED",
                correlation_id=correlation_id,
                actor_user_id=principal.user_id,
                target_identity_ref=f"UserAccount:{principal.user_id}",
                metadata={"identity_provider": principal.identity_provider.value},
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
        hospital_id: int | None = None,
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
                hospital_id=hospital_id,
            )
            raise AuthorizationError("You may only access your own patient records.")

    def ensure_doctor_ownership(
        self,
        principal: AuthenticatedPrincipal,
        target_doctor_id: int,
        *,
        correlation_id: str | None = None,
        hospital_id: int | None = None,
    ) -> None:
        """Ensure an MFA-verified Doctor caller can mutate only their own DoctorID."""
        self.enforce_principal_roles(
            principal,
            {RoleName.DOCTOR},
            require_mfa=True,
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        if principal.doctor_id != target_doctor_id:
            self._repository.record_audit_event(
                actor_user_id=principal.user_id,
                event_type="AuthzDoctorOwnershipDenied",
                entity_name="Doctor",
                entity_id=str(target_doctor_id),
                event_summary="Denied cross-doctor resource access.",
                correlation_id=correlation_id,
                hospital_id=hospital_id,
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
        hospital_id: int | None = None,
    ) -> None:
        """Enforce SDR-19 HospitalAdmin/SuperAdmin restrictions and Patient/Doctor authorization."""
        if principal.has_role(RoleName.SUPER_ADMIN):
            self.enforce_principal_roles(
                principal,
                {RoleName.SUPER_ADMIN},
                require_mfa=True,
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            if resource in _SUPER_ADMIN_FORBIDDEN_RESOURCES:
                self._repository.record_audit_event(
                    actor_user_id=principal.user_id,
                    event_type="AuthzSuperAdminClinicalDenied",
                    entity_name=resource,
                    entity_id=None,
                    event_summary=(
                        f"Denied SuperAdmin direct access to clinical/operational {resource}."
                    ),
                    correlation_id=correlation_id,
                    hospital_id=hospital_id,
                )
                emit_security_event(
                    SecurityEventName.AUTHZ_SUPERADMIN_CLINICAL_DENIED,
                    severity="HIGH",
                    outcome="DENIED",
                    reason_code="SDR19_SUPERADMIN_CLINICAL_DENIED",
                    correlation_id=correlation_id,
                    actor_user_id=principal.user_id,
                    target_identity_ref=f"Resource:{resource}",
                    metadata={"resource": resource, "action": action},
                )
                raise AuthorizationError(
                    f"Platform super administrators do not have direct access to {resource}."
                )

        if principal.has_role(RoleName.HOSPITAL_ADMIN):
            self.enforce_principal_roles(
                principal,
                {RoleName.HOSPITAL_ADMIN},
                require_mfa=True,
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            if resource in _ADMIN_FORBIDDEN_RESOURCES:
                self._repository.record_audit_event(
                    actor_user_id=principal.user_id,
                    event_type="AuthzAdminBoundaryDenied",
                    entity_name=resource,
                    entity_id=None,
                    event_summary=f"Denied HospitalAdmin direct access to {resource} (SDR-19).",
                    correlation_id=correlation_id,
                    hospital_id=hospital_id,
                )
                emit_security_event(
                    SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                    severity="WARNING",
                    outcome="DENIED",
                    reason_code="SDR19_HOSPITAL_ADMIN_FORBIDDEN_RESOURCE",
                    correlation_id=correlation_id,
                    actor_user_id=principal.user_id,
                    target_identity_ref=f"Resource:{resource}",
                    metadata={"resource": resource, "action": action},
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
                    event_summary=(
                        "Denied HospitalAdmin write on Appointment (read-only per SDR-19)."
                    ),
                    correlation_id=correlation_id,
                    hospital_id=hospital_id,
                )
                emit_security_event(
                    SecurityEventName.AUTHZ_HOSPITAL_ADMIN_ACCESS_DENIED,
                    severity="WARNING",
                    outcome="DENIED",
                    reason_code="SDR19_HOSPITAL_ADMIN_APPOINTMENT_READONLY",
                    correlation_id=correlation_id,
                    actor_user_id=principal.user_id,
                    target_identity_ref="Resource:Appointment",
                    metadata={"resource": resource, "action": action},
                )
                raise AuthorizationError(
                    "Hospital administrators have read-only access to appointments."
                )
            return

        if principal.has_role(RoleName.DOCTOR):
            self.enforce_principal_roles(
                principal,
                {RoleName.DOCTOR},
                require_mfa=True,
                correlation_id=correlation_id,
                hospital_id=hospital_id,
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

    def record_logout(
        self,
        principal: AuthenticatedPrincipal,
        *,
        correlation_id: str | None = None,
    ) -> None:
        """Audit explicit sign-out and emit structured security telemetry."""
        role_list = ", ".join(sorted(r.value for r in principal.roles)) or "Unassigned"
        try:
            self._repository.record_audit_event(
                actor_user_id=principal.user_id,
                event_type="UserSignedOut",
                entity_name="UserAccount",
                entity_id=str(principal.user_id) if principal.user_id is not None else None,
                event_summary=f"Signed out and revoked active access token (roles={role_list}).",
                correlation_id=correlation_id,
                hospital_id=None,
            )
        except Exception as exc:
            # Never block explicit user sign-out if global audit stored proc is behind migration
            logger.warning(
                "logout_audit_record_skipped",
                user_id=principal.user_id,
                exc_type=type(exc).__name__,
            )
        emit_security_event(
            SecurityEventName.SESSION_SIGNED_OUT,
            severity="INFO",
            outcome="SUCCESS",
            reason_code="USER_SIGNED_OUT",
            correlation_id=correlation_id,
            actor_user_id=principal.user_id,
            metadata={"roles": role_list},
        )
