"""Repository and service layer for SuperAdmin platform governance endpoints."""

from __future__ import annotations

import math
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, inspect, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

import app.database.models  # noqa: F401
from app.api.v1.health import REGISTERED_MODULES
from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    MediConnectError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.core.password_hashing import generate_secure_token, hash_action_token
from app.core.token_revocation import get_token_revocation_store
from app.database.bootstrap import (
    CANONICAL_ROLES,
    REQUIRED_PROCEDURES,
    REQUIRED_SCHEMAS,
    REQUIRED_TABLES,
    DatabaseInitializationError,
    get_alembic_head_revision,
)
from app.integrations.email import (
    DisabledEntraDirectoryProvider,
    DisabledEntraInvitationProvider,
    EntraB2BInvitationProvider,
    EntraDirectoryUserProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
    MicrosoftGraphDirectoryProvider,
    MicrosoftGraphInvitationProvider,
)
from app.integrations.email.circuit_breaker import (
    admin_reset as reset_graph_circuit_breaker,
)
from app.integrations.email.circuit_breaker import (
    dispatch_graph_invitation_with_circuit_breaker,
)
from app.integrations.email.circuit_breaker import (
    get_status as get_graph_circuit_breaker_status,
)
from app.integrations.email.microsoft_graph import TENANT_INVITATIONS_BLOCKED_MESSAGE
from app.modules.appointment.models import Appointment, WaitingListEntry
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.invitation_selector import (
    acquire_db_invitation_write_lock,
    acquire_identity_write_lock,
    acquire_invitation_resend_slot,
    build_graph_gateway_error,
    claim_invitation_dispatch_slot,
    derive_invitation_record_status,
    format_public_delivery_detail,
    make_dispatch_lock_detail,
    release_invitation_dispatch_slot_if_unfinalized,
    select_current_hospital_admin_invitation,
)
from app.modules.hospital.invitation_selector import protect_redeem_url as _protect_redeem_url
from app.modules.hospital.invitation_selector import unprotect_redeem_url as _unprotect_redeem_url
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalAdminInvitation,
    HospitalConfiguration,
    HospitalDoctor,
    HospitalMembership,
    HospitalNameChangeRequest,
    HospitalPatient,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.models import AuthActionToken, Role, UserAccount, UserRole
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notifications.email_service import MediConnectEmailService
from app.modules.patient.models import Patient
from app.modules.platform.schemas import (
    AuditLogItem,
    AuditLogListResponse,
    AuditOutcomeValue,
    AuthProviderHealth,
    EmailDeliveryStateValue,
    EntraInvitationStateValue,
    HealthStateValue,
    InvitationLifecycleStageValue,
    InvitationRecordStatusValue,
    PlatformAssignHospitalAdminRequest,
    PlatformDashboardResponse,
    PlatformEntraUserStatusResponse,
    PlatformGraphCircuitBreakerStatusResponse,
    PlatformHealthSnapshot,
    PlatformHospitalAdminInviteRequest,
    PlatformHospitalAdminInviteResponse,
    PlatformHospitalAdminListResponse,
    PlatformHospitalAdminMembershipItem,
    PlatformHospitalConfigurationItem,
    PlatformHospitalCreateRequest,
    PlatformHospitalDepartmentItem,
    PlatformHospitalDependencySummary,
    PlatformHospitalDetailResponse,
    PlatformHospitalDoctorItem,
    PlatformHospitalListResponse,
    PlatformHospitalOperationalStats,
    PlatformHospitalSpecializationItem,
    PlatformHospitalSummary,
    PlatformHospitalUpdateRequest,
    PlatformInvitationEmailResendResponse,
    PlatformInvitationRedemptionCheckResponse,
    PlatformLinkAdminIdentityRequest,
    PlatformNameChangeRequestItem,
    PlatformNameChangeRequestListResponse,
    PlatformNotificationItem,
    PlatformNotificationsResponse,
    PlatformPendingAccountDeleteResponse,
    PlatformPendingInvitationDeleteRequest,
    PlatformPendingInvitationDeleteResponse,
    PlatformReportsResponse,
    PlatformRoleAssignmentItem,
    PlatformRolesResponse,
    PlatformSettingsResponse,
    PlatformSpecializationCreateRequest,
    PlatformSpecializationHospitalUsage,
    PlatformSpecializationItem,
    PlatformSpecializationListResponse,
    PlatformSpecializationUpdateRequest,
    PlatformSystemHealthResponse,
    PlatformUserDeprovisionRequest,
    PlatformUserDetailResponse,
    PlatformUserHospitalMembershipItem,
    PlatformUserListResponse,
    PlatformUserRestoreRequest,
    PlatformUserSummary,
    RedemptionStateValue,
    RoleCatalogItem,
    SafeEnvironmentInfo,
    SchemaVerificationStatus,
    ServiceHealthItem,
    SortDirection,
    StatusBreakdownItem,
    TimeSeriesPoint,
)
from app.modules.scheduling.models import AppointmentSlot, DoctorLeave, DoctorWorkingHour
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus, IdentityProvider

PENDING_INVITE_PREFIX = "pending-invite:"
_INVITE_EMAIL_LOCKS_GUARD = threading.Lock()
_INVITE_EMAIL_LOCKS: dict[str, threading.Lock] = {}


def _get_invite_email_lock(email: str) -> threading.Lock:
    key = email.strip().lower()
    with _INVITE_EMAIL_LOCKS_GUARD:
        lock = _INVITE_EMAIL_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _INVITE_EMAIL_LOCKS[key] = lock
        return lock

ROLE_CANONICAL_ORDER: dict[str, int] = {
    RoleName.SUPER_ADMIN.value: 0,
    RoleName.HOSPITAL_ADMIN.value: 1,
    RoleName.DOCTOR.value: 2,
    RoleName.PATIENT.value: 3,
}

ROLE_POLICY_DETAILS: dict[str, dict[str, Any]] = {
    RoleName.SUPER_ADMIN.value: {
        "scope": "Platform",
        "identity_provider": "Microsoft Entra ID (Workforce)",
        "mfa_required": True,
        "portal": "Admin Portal (/platform/*)",
        "restrictions": (
            "Platform-scoped governance and clinical directory administration only. Blocked from "
            "patient clinical PHI (consultation notes, prescriptions, medical documents — SDR-19). "
            "Cannot self-assign or self-escalate roles."
        ),
    },
    RoleName.HOSPITAL_ADMIN.value: {
        "scope": "Hospital",
        "identity_provider": "Microsoft Entra ID (Workforce)",
        "mfa_required": True,
        "portal": "Admin Portal (/hospital/*)",
        "restrictions": (
            "Strictly scoped to assigned active HospitalMembership via X-Hospital-ID. "
            "Blocked from /platform/* and clinical notes/prescriptions (SDR-19)."
        ),
    },
    RoleName.DOCTOR.value: {
        "scope": "Hospital",
        "identity_provider": "Microsoft Entra ID (Workforce)",
        "mfa_required": True,
        "portal": "Doctor Portal",
        "restrictions": (
            "Requires verified MFA and active hospital assignment. Restricted to assigned "
            "clinical schedule, consultations, and prescriptions."
        ),
    },
    RoleName.PATIENT.value: {
        "scope": "Self-Service",
        "identity_provider": "Microsoft Entra External ID (CIAM)",
        "mfa_required": False,
        "portal": "Patient Portal",
        "restrictions": (
            "Self-service ownership only (PatientID == caller). Cannot access workforce, "
            "hospital admin, or platform administration APIs."
        ),
    },
}

ROLE_CATALOG_METADATA: dict[str, tuple[str, list[str]]] = {
    RoleName.SUPER_ADMIN.value: (
        "Platform-wide governance, hospital onboarding, people & access lifecycle, "
        "clinical directory administration, and platform audit.",
        [
            "platform:dashboard:read",
            "platform:hospitals:manage",
            "platform:hospital_admins:manage",
            "platform:users:manage",
            "platform:roles:manage",
            "platform:clinical:departments:manage",
            "platform:clinical:doctors:manage",
            "platform:specializations:manage",
            "platform:audit:read",
            "platform:reports:read",
            "platform:system:read",
        ],
    ),
    RoleName.HOSPITAL_ADMIN.value: (
        "Hospital-scoped administration for departments, specializations, doctors, "
        "slots, configuration, and local audit.",
        [
            "hospital:dashboard:read",
            "hospital:departments:manage",
            "hospital:specializations:manage",
            "hospital:doctors:manage",
            "hospital:schedules:manage",
            "hospital:appointments:read",
            "hospital:settings:manage",
        ],
    ),
    RoleName.DOCTOR.value: (
        "Clinical schedule, consultation notes, prescription issuing, and assigned patient care.",
        [
            "doctor:appointments:read",
            "doctor:consultations:write",
            "doctor:prescriptions:write",
            "doctor:availability:manage",
        ],
    ),
    RoleName.PATIENT.value: (
        "Self-service appointment booking, medical profile, consent management, and notifications.",
        [
            "patient:profile:manage",
            "patient:consent:manage",
            "patient:appointments:manage",
            "patient:prescriptions:read",
        ],
    ),
}

SECURITY_EVENT_PREFIXES = (
    "Auth",
    "PlatformUser",
    "PlatformHospital",
    "PlatformAdmin",
    "PlatformRole",
    "PlatformDoctor",
    "PlatformDepartment",
    "HospitalAdmin",
    "StaffAccount",
)

DENIED_EVENT_TOKENS = (
    "Denied",
    "Blocked",
    "MfaRequired",
    "NoActiveRoles",
    "AccountInactive",
    "NotFound",
    "Revoked",
)


def derive_audit_outcome(event_type: str) -> AuditOutcomeValue:
    """Derive a structured audit outcome from canonical event naming without extra columns."""
    if any(token in event_type for token in ("Failed", "Error")):
        return "Failure"
    if any(
        token in event_type
        for token in ("Denied", "MfaRequired", "NoActiveRoles", "AccountInactive", "NotFound")
    ):
        return "Denied"
    return "Success"


def _as_utc_date(value: datetime) -> date:
    if value.tzinfo is not None:
        return value.astimezone(UTC).date()
    return value.date()


def _build_daily_series(timestamps: list[datetime], days: int) -> list[TimeSeriesPoint]:
    end_day = datetime.now(UTC).date()
    start_day = end_day - timedelta(days=days - 1)
    counts = Counter(_as_utc_date(ts) for ts in timestamps)
    return [
        TimeSeriesPoint(
            label=(start_day + timedelta(days=offset)).isoformat(),
            count=counts.get(start_day + timedelta(days=offset), 0),
        )
        for offset in range(days)
    ]


def enrich_audit_events(session: Session, events: list[AuditEvent]) -> list[AuditLogItem]:
    """Convert AuditEvent ORM rows into enriched AuditLogItems with actor and hospital metadata."""
    if not events:
        return []

    actor_ids = {e.actor_user_id for e in events if e.actor_user_id is not None}
    hospital_ids = {e.hospital_id for e in events if e.hospital_id is not None}

    actor_map: dict[int, tuple[str, str | None]] = {}
    if actor_ids:
        for uid, name, email in session.execute(
            select(UserAccount.user_id, UserAccount.display_name, UserAccount.email).where(
                UserAccount.user_id.in_(actor_ids)
            )
        ).all():
            actor_map[int(uid)] = (str(name), str(email) if email else None)

    hospital_map: dict[int, tuple[str, str]] = {}
    if hospital_ids:
        for hid, code, name in session.execute(
            select(Hospital.hospital_id, Hospital.hospital_code, Hospital.hospital_name).where(
                Hospital.hospital_id.in_(hospital_ids)
            )
        ).all():
            hospital_map[int(hid)] = (str(code), str(name))

    result: list[AuditLogItem] = []
    for ev in events:
        actor_info = actor_map.get(ev.actor_user_id) if ev.actor_user_id is not None else None
        hosp_info = hospital_map.get(ev.hospital_id) if ev.hospital_id is not None else None
        result.append(
            AuditLogItem(
                audit_event_id=ev.audit_event_id,
                actor_user_id=ev.actor_user_id,
                actor_display_name=actor_info[0] if actor_info else None,
                actor_email=actor_info[1] if actor_info else None,
                event_type=ev.event_type,
                entity_name=ev.entity_name,
                entity_id=ev.entity_id,
                event_summary=ev.event_summary,
                occurred_at=ev.occurred_at,
                hospital_id=ev.hospital_id,
                hospital_code=hosp_info[0] if hosp_info else None,
                hospital_name=hosp_info[1] if hosp_info else None,
                correlation_id=str(ev.correlation_id) if ev.correlation_id else None,
                outcome=derive_audit_outcome(ev.event_type),
            )
        )
    return result


def _hospital_to_summary(
    row: Hospital,
    *,
    active_admin_count: int = 0,
    department_count: int = 0,
    doctor_count: int = 0,
    specialization_count: int = 0,
) -> PlatformHospitalSummary:
    return PlatformHospitalSummary(
        hospital_id=row.hospital_id,
        hospital_code=row.hospital_code,
        hospital_name=row.hospital_name,
        registration_number=row.registration_number,
        hospital_status=row.hospital_status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        active_admin_count=active_admin_count,
        department_count=department_count,
        doctor_count=doctor_count,
        specialization_count=specialization_count,
    )


def _derive_invitation_record_status(
    invitation: HospitalAdminInvitation | None,
) -> InvitationRecordStatusValue | None:
    """Return the independent status of the latest invitation record (never AccountStatus)."""
    return derive_invitation_record_status(invitation)


def _derive_membership_status(
    user: UserAccount,
    membership: HospitalMembership,
    invitation: HospitalAdminInvitation | None = None,
) -> tuple[str, bool]:
    """Derive legacy summary status while keeping linked account/membership independent."""
    linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
    if linked and user.account_status != AccountStatus.PENDING.value:
        if user.account_status == AccountStatus.DEPROVISIONED.value:
            return "Deprovisioned", True
        if user.account_status in (AccountStatus.SUSPENDED.value, AccountStatus.DISABLED.value):
            return "Suspended", True
        if membership.is_active and user.account_status == AccountStatus.ACTIVE.value:
            return "Active", True
        return "Suspended", True

    # Unlinked / pending invitation lifecycle only
    inv_record_status = _derive_invitation_record_status(invitation)
    if inv_record_status == "Revoked":
        return "Revoked", linked
    if inv_record_status == "Failed":
        return "Failed", linked
    if inv_record_status == "Expired":
        return "Expired", linked
    return "PendingInvitation", linked


def _mask_entra_oid(oid: str | None) -> str | None:
    """Return a safely masked Entra guest Object ID for admin display (never placeholder IDs)."""
    if not oid:
        return None
    cleaned = oid.strip()
    if not cleaned or cleaned.startswith(PENDING_INVITE_PREFIX):
        return None
    if len(cleaned) <= 12:
        return cleaned
    return f"{cleaned[:8]}-****-****-{cleaned[-6:]}"


def _derive_lifecycle_stage(
    inv_status: str,
    delivery_status: str,
    linked: bool,
    is_active: bool,
    account_status: str = AccountStatus.ACTIVE.value,
) -> InvitationLifecycleStageValue:
    """Map independent account, membership, and invitation states without conflating them."""
    if linked:
        if account_status == AccountStatus.DEPROVISIONED.value:
            return "Deprovisioned"
        if account_status in (AccountStatus.SUSPENDED.value, AccountStatus.DISABLED.value):
            return "Suspended"
        if is_active and account_status == AccountStatus.ACTIVE.value:
            return "Membership Active"
        return "Identity Verified"

    if inv_status == "Revoked":
        return "Revoked"
    if inv_status == "Expired":
        return "Expired"
    if delivery_status == "delivery_failed" or inv_status == "Failed":
        return "Delivery Failed"
    if delivery_status == "invitation_redeemed":
        return "Invitation Redeemed"
    if delivery_status == "invitation_created":
        return "Invitation Sent"
    if delivery_status == "graph_request_accepted":
        return "Delivery Pending"
    return "Created"


def _derive_failure_guidance(delivery_status: str, detail: str | None) -> str | None:
    """Return safe, actionable recovery guidance when Microsoft Graph or email delivery failed."""
    lower = (detail or "").lower()
    if delivery_status == "not_configured":
        if "branded html" in lower or "acs_email_endpoint" in lower:
            return (
                "Branded HTML invitation delivery is enabled without a configured email provider. "
                "Configure SMTP (SMTP_HOST + EMAIL_FROM_ADDRESS) or an API provider "
                "(Resend, Brevo, or SendGrid via EMAIL_BRANDED_PROVIDER + EMAIL_API_KEY)."
            )
        return (
            "Microsoft Graph B2B delivery is not configured (EMAIL_PROVIDER=none). "
            "Configure EMAIL_PROVIDER=microsoft_graph with GRAPH_TENANT_ID, GRAPH_CLIENT_ID, "
            "User.Invite.All permission, and a valid https:// MEDICONNECT_INVITATION_REDIRECT_URL."
        )
    if delivery_status != "delivery_failed":
        return None
    if "suspicious" in lower or "blocked for this directory" in lower:
        return TENANT_INVITATIONS_BLOCKED_MESSAGE
    if (
        "exchange online" in lower
        or "mailbox" in lower
        or "applicationaccesspolicy" in lower
        or "application access polic" in lower
    ):
        return (
            "Microsoft Graph sendMail requires an active Exchange Online mailbox. "
            "Configure a provider-independent SMTP or transactional email API provider "
            "(Resend, Brevo, or SendGrid) and use Resend Branded Email."
        )
    if "mail.send" in lower or "missing_mail_send" in lower:
        return (
            "Microsoft Graph Mail.Send is unavailable (and requires an Exchange Online mailbox). "
            "Configure a provider-independent SMTP or transactional email API provider "
            "(Resend, Brevo, or SendGrid) for branded HTML invitations."
        )
    if (
        "redirect url" in lower
        or "inviteredirecturl" in lower
        or "localhost" in lower
        or "trycloudflare" in lower
    ):
        return (
            "Microsoft Graph B2B Invitations requires an https:// redirect URL with a fully "
            "qualified domain name (plain http:// and localhost are rejected). Update "
            "MEDICONNECT_INVITATION_REDIRECT_URL to an approved https:// URL, "
            "restart the backend, and click Resubmit to Entra."
        )
    if "blocked" in lower:
        return TENANT_INVITATIONS_BLOCKED_MESSAGE
    if (
        "user.invite.all" in lower
        or "permission" in lower
        or "authorization_requestdenied" in lower
    ):
        return (
            "Grant Microsoft Graph Application permission 'User.Invite.All' with admin consent "
            "to the configured Entra app registration, and confirm Entra External Collaboration "
            "settings permit guest invitations."
        )
    if "token" in lower or "secret" in lower or "auth" in lower:
        return (
            "Verify GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_AUTH_MODE, and the configured "
            "credential (Managed Identity, certificate, or client secret) in backend settings."
        )
    if "domain" in lower or "external" in lower or "guest" in lower:
        return (
            "Check Microsoft Entra External Collaboration settings to confirm external guest "
            "invitations and Email One-Time Passcode / Google federation are enabled for this "
            "recipient domain."
        )
    return (
        "Review Microsoft Graph configuration and Entra External Collaboration settings, "
        "then retry submission."
    )


def _derive_graph_redemption_status(
    inv_status: str,
    delivery_status: str,
    invitation: HospitalAdminInvitation | None,
    *,
    linked: bool = False,
) -> str | None:
    """Return Graph invitation redemption status only when Graph actually accepted the invite."""
    if invitation is None:
        return None
    if not invitation.graph_invitation_id and not invitation.invited_user_entra_oid:
        return None
    if invitation.redeemed_at is not None or linked:
        return "Completed"
    if inv_status == "Revoked" or invitation.invitation_status == "Revoked":
        return "Revoked"
    if inv_status == "Expired" or invitation.invitation_status == "Expired":
        return "Expired"
    if delivery_status in ("invitation_redeemed", "account_provisioned", "membership_active"):
        return "Completed"
    if delivery_status in ("invitation_created", "graph_request_accepted"):
        return "PendingAcceptance"
    return None


def _derive_separate_invitation_states(
    inv_status: str,
    delivery_status: str,
    invitation: HospitalAdminInvitation | None,
    *,
    linked: bool,
    account_status: str,
) -> tuple[
    EntraInvitationStateValue,
    EmailDeliveryStateValue,
    RedemptionStateValue,
    bool,
    bool,
    bool,
]:
    """Compute independent Entra, Email, Redemption states and safe action eligibility."""
    has_graph_invite = bool(invitation and invitation.graph_invitation_id)
    has_protected_url = bool(invitation and invitation.invite_redeem_url_protected)
    detail_lower = ((invitation.delivery_detail if invitation else None) or "").lower()
    err_code = (invitation.graph_error_code if invitation else None) or ""
    tenant_blocked = (
        err_code == "tenant_invitations_blocked"
        or "suspicious" in detail_lower
        or "blocked for this directory" in detail_lower
        or "temporarily blocked guest invitations" in detail_lower
    )

    if linked or (invitation and invitation.redeemed_at is not None):
        entra_state: EntraInvitationStateValue = "Redeemed"
        redemption_state: RedemptionStateValue = "Redeemed"
    elif inv_status == "Revoked" or (invitation and invitation.invitation_status == "Revoked"):
        entra_state = "Revoked"
        redemption_state = "Revoked" if has_graph_invite else "NotApplicable"
    elif inv_status == "Expired" or (invitation and invitation.invitation_status == "Expired"):
        entra_state = "Expired"
        redemption_state = "Expired" if has_graph_invite else "NotApplicable"
    elif has_graph_invite:
        entra_state = "Submitted"
        redemption_state = "Pending"
    elif delivery_status == "delivery_failed" or inv_status == "Failed":
        entra_state = "SubmissionFailed"
        redemption_state = "NotApplicable"
    else:
        entra_state = "NotSubmitted"
        redemption_state = "NotApplicable"

    stored_email_status = (invitation.email_delivery_status if invitation else None) or ""
    if stored_email_status in ("sent", "accepted", "delivered"):
        email_state: EmailDeliveryStateValue = "Sent"
    elif stored_email_status == "email_failed":
        email_state = "Failed"
    elif stored_email_status == "not_configured":
        email_state = "NotConfigured"
    elif stored_email_status == "delivery_pending":
        email_state = "Pending"
    elif stored_email_status == "graph_native" or (
        has_graph_invite and delivery_status == "invitation_created"
    ):
        email_state = "GraphNative"
    elif delivery_status == "not_configured":
        email_state = "NotConfigured"
    else:
        email_state = "NotSent"

    is_inactive_account = account_status in (
        AccountStatus.SUSPENDED.value,
        AccountStatus.DISABLED.value,
        AccountStatus.DEPROVISIONED.value,
    )
    can_resubmit_entra = (
        not linked
        and not is_inactive_account
        and entra_state in ("NotSubmitted", "SubmissionFailed")
    )
    can_resend_branded_email = (
        not linked
        and not is_inactive_account
        and has_graph_invite
        and has_protected_url
        and entra_state == "Submitted"
    )
    return (
        entra_state,
        email_state,
        redemption_state,
        tenant_blocked,
        can_resubmit_entra,
        can_resend_branded_email,
    )


def _build_admin_membership_item(
    membership: HospitalMembership,
    hospital: Hospital,
    user: UserAccount,
    invitation: HospitalAdminInvitation | None = None,
) -> PlatformHospitalAdminMembershipItem:
    inv_status, linked = _derive_membership_status(user, membership, invitation)
    inv_record_status = _derive_invitation_record_status(invitation)
    if invitation is not None:
        delivery_status = invitation.delivery_status
        if inv_status == "Active" and delivery_status in ("invitation_created", "not_configured"):
            delivery_status = "membership_active"
    else:
        delivery_status = "membership_active" if inv_status == "Active" else "not_configured"

    lifecycle_stage = _derive_lifecycle_stage(
        inv_status,
        delivery_status,
        linked,
        bool(membership.is_active),
        account_status=user.account_status,
    )
    fallback_oid = (
        None
        if user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
        else user.external_subject_id
    )
    raw_oid = (invitation.invited_user_entra_oid if invitation else None) or fallback_oid
    delivery_detail = format_public_delivery_detail(
        invitation.delivery_detail if invitation else None
    )
    (
        entra_inv_state,
        email_deliv_state,
        redemption_state,
        tenant_blocked,
        can_resubmit_entra,
        can_resend_branded_email,
    ) = _derive_separate_invitation_states(
        inv_status,
        delivery_status,
        invitation,
        linked=linked,
        account_status=user.account_status,
    )
    return PlatformHospitalAdminMembershipItem(
        membership_id=membership.membership_id,
        invitation_id=invitation.invitation_id if invitation else None,
        hospital_id=hospital.hospital_id,
        hospital_code=hospital.hospital_code,
        hospital_name=hospital.hospital_name,
        role_name=RoleName.HOSPITAL_ADMIN.value,
        user_id=user.user_id,
        email=user.email or "",
        display_name=user.display_name,
        account_status=user.account_status,
        invitation_status=inv_status,  # type: ignore[arg-type]
        invitation_record_status=inv_record_status,
        membership_status="Active" if membership.is_active else "Inactive",
        entra_identity_status="Verified" if linked else "PendingVerification",
        entra_invitation_status=entra_inv_state,
        email_delivery_state=email_deliv_state,
        redemption_status=redemption_state,
        lifecycle_stage=lifecycle_stage,
        delivery_status=delivery_status,  # type: ignore[arg-type]
        delivery_detail=delivery_detail,
        failure_guidance=_derive_failure_guidance(delivery_status, delivery_detail),
        graph_invitation_id=invitation.graph_invitation_id if invitation else None,
        graph_request_id=invitation.graph_request_id if invitation else None,
        graph_correlation_id=invitation.graph_correlation_id if invitation else None,
        graph_error_code=invitation.graph_error_code if invitation else None,
        tenant_invitations_blocked=tenant_blocked,
        email_provider=invitation.email_provider if invitation else None,
        email_provider_message_id=invitation.email_provider_message_id if invitation else None,
        email_delivery_detail=invitation.email_delivery_detail if invitation else None,
        can_resubmit_entra=can_resubmit_entra,
        can_resend_branded_email=can_resend_branded_email,
        invited_user_entra_oid_masked=_mask_entra_oid(raw_oid),
        graph_redemption_status=_derive_graph_redemption_status(
            inv_status, delivery_status, invitation, linked=linked
        ),
        redirect_url=invitation.redirect_url if invitation else None,
        expires_at=invitation.expires_at if invitation else None,
        send_count=invitation.send_count if invitation else 0,
        last_sent_at=invitation.last_sent_at if invitation else None,
        redeemed_at=invitation.redeemed_at if invitation else None,
        revoked_at=invitation.revoked_at if invitation else None,
        identity_linked=linked,
        is_active=bool(membership.is_active),
        created_at=membership.created_at,
    )


def _require_super_admin(principal: AuthenticatedPrincipal) -> AuthenticatedPrincipal:
    if not isinstance(principal, AuthenticatedPrincipal):
        raise AuthorizationError("Authenticated principal is required.")
    if RoleName.SUPER_ADMIN not in principal.roles:
        raise AuthorizationError("SuperAdmin role is required.")
    if not principal.mfa_verified:
        raise AuthorizationError("MFA verification is required for SuperAdmin operations.")
    return principal


def _correlation_uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


_logger = get_logger(__name__)


def _classify_integrity_error(exc: IntegrityError) -> MediConnectError:
    """Map SQL IntegrityError into an accurate ConflictError or 500 constraint error.

    Never converts CHECK/FK/NOT NULL violations (e.g. SQL Server 547/515) into a
    misleading HTTP 409 Conflict.
    """
    raw = str(getattr(exc, "orig", exc))
    lower = raw.lower()
    is_unique = (
        "2601" in raw
        or "2627" in raw
        or "unique constraint" in lower
        or "duplicate key" in lower
        or "unique index" in lower
    )
    if not is_unique:
        _logger.error(
            "platform_database_constraint_violation",
            exc_type=type(exc).__name__,
            is_check_or_fk=("547" in raw or "check constraint" in lower or "foreign key" in lower),
        )
        return MediConnectError(
            "Unable to save the record due to a database validation constraint.",
            error_code="database_constraint_error",
            status_code=500,
        )

    if "ux_hospitaladmininvitation_activepermembership" in lower:
        return ConflictError(
            "An active HospitalAdmin invitation already exists for this membership.",
            error_code="HOSPITAL_ADMIN_INVITATION_ALREADY_PENDING",
        )
    if "ux_useraccount_identityprovider_email" in lower:
        return ConflictError(
            "An account with this email address already exists for this identity provider.",
            error_code="HOSPITAL_ADMIN_EMAIL_ALREADY_REGISTERED",
        )
    if "uq_hospitalmembership_hospitalid_userid_roleid" in lower:
        return ConflictError(
            "A hospital membership already exists for this user and role.",
            error_code="HOSPITAL_ADMIN_MEMBERSHIP_ALREADY_EXISTS",
        )
    if "uq_authactiontoken_tokenhash" in lower:
        return ConflictError(
            "An activation token collision occurred. Please retry the request.",
            error_code="HOSPITAL_ADMIN_CONCURRENT_REQUEST",
        )
    return ConflictError(
        "A conflicting platform record already exists.",
        error_code="conflict",
    )


@dataclass(frozen=True, slots=True)
class PlatformRepository:
    """SQLAlchemy repository for SuperAdmin platform governance queries."""

    session: Session

    def _hospital_metrics_map(
        self, hospital_ids: list[int]
    ) -> dict[int, tuple[int, int, int, int]]:
        if not hospital_ids:
            return {}
        admin_rows = self.session.execute(
            select(HospitalMembership.hospital_id, func.count(HospitalMembership.membership_id))
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.hospital_id.in_(hospital_ids),
                HospitalMembership.is_active == True,  # noqa: E712
                Role.role_name == RoleName.HOSPITAL_ADMIN.value,
            )
            .group_by(HospitalMembership.hospital_id)
        ).all()
        dept_rows = self.session.execute(
            select(Department.hospital_id, func.count(Department.department_id))
            .where(Department.hospital_id.in_(hospital_ids))
            .group_by(Department.hospital_id)
        ).all()
        doc_rows = self.session.execute(
            select(HospitalDoctor.hospital_id, func.count(HospitalDoctor.hospital_doctor_id))
            .where(HospitalDoctor.hospital_id.in_(hospital_ids))
            .group_by(HospitalDoctor.hospital_id)
        ).all()
        spec_rows = self.session.execute(
            select(
                HospitalSpecialization.hospital_id,
                func.count(HospitalSpecialization.hospital_specialization_id),
            )
            .where(HospitalSpecialization.hospital_id.in_(hospital_ids))
            .group_by(HospitalSpecialization.hospital_id)
        ).all()

        admins = {int(h): int(c) for h, c in admin_rows}
        depts = {int(h): int(c) for h, c in dept_rows}
        docs = {int(h): int(c) for h, c in doc_rows}
        specs = {int(h): int(c) for h, c in spec_rows}
        return {
            hid: (
                admins.get(hid, 0),
                depts.get(hid, 0),
                docs.get(hid, 0),
                specs.get(hid, 0),
            )
            for hid in hospital_ids
        }

    def get_dashboard_counts(self, *, days: int = 30) -> PlatformDashboardResponse:
        h_row = self.session.execute(
            select(
                func.count(Hospital.hospital_id),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Active", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Pending", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Inactive", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Suspended", 1), else_=0)), 0
                ),
            )
        ).one()
        u_row = self.session.execute(
            select(
                func.count(UserAccount.user_id),
                func.coalesce(
                    func.sum(case((UserAccount.account_status == "Active", 1), else_=0)), 0
                ),
            )
        ).one()
        super_admin_count = int(
            self.session.execute(
                select(func.count(func.distinct(UserRole.user_id)))
                .join(Role, Role.role_id == UserRole.role_id)
                .join(UserAccount, UserAccount.user_id == UserRole.user_id)
                .where(
                    Role.role_name == RoleName.SUPER_ADMIN.value,
                    UserRole.is_active == True,  # noqa: E712
                    UserAccount.account_status == AccountStatus.ACTIVE.value,
                )
            ).scalar_one()
        )
        admin_count = int(
            self.session.execute(
                select(func.count(func.distinct(UserRole.user_id)))
                .join(Role, Role.role_id == UserRole.role_id)
                .where(
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                    UserRole.is_active == True,  # noqa: E712
                )
            ).scalar_one()
        )
        active_memberships_count = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .where(
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                    HospitalMembership.is_active == True,  # noqa: E712
                    UserAccount.account_status == AccountStatus.ACTIVE.value,
                )
            ).scalar_one()
        )
        pending_admin_invitations = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .where(
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                    UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX)
                    | (UserAccount.account_status == AccountStatus.PENDING.value),
                )
            ).scalar_one()
        )
        doc_row = self.session.execute(
            select(
                func.count(Doctor.doctor_id),
                func.coalesce(
                    func.sum(case((Doctor.doctor_status == "Active", 1), else_=0)), 0
                ),
            )
        ).one()
        dept_row = self.session.execute(
            select(
                func.count(Department.department_id),
                func.coalesce(
                    func.sum(case((Department.is_active == True, 1), else_=0)),  # noqa: E712
                    0,
                ),
            )
        ).one()
        patient_count = int(
            self.session.execute(select(func.count(Patient.patient_id))).scalar_one()
        )
        spec_count = int(
            self.session.execute(select(func.count(Specialization.specialization_id))).scalar_one()
        )
        audit_count = int(
            self.session.execute(select(func.count(AuditEvent.audit_event_id))).scalar_one()
        )

        cutoff = datetime.now(UTC) - timedelta(days=days)
        hospital_dates = list(
            self.session.execute(
                select(Hospital.created_at).where(Hospital.created_at >= cutoff)
            ).scalars()
        )
        user_dates = list(
            self.session.execute(
                select(UserAccount.created_at).where(UserAccount.created_at >= cutoff)
            ).scalars()
        )

        recent_hospitals = list(
            self.session.execute(
                select(Hospital)
                .order_by(Hospital.created_at.desc(), Hospital.hospital_id.desc())
                .limit(6)
            ).scalars()
        )
        metrics_map = self._hospital_metrics_map([h.hospital_id for h in recent_hospitals])

        recent_audits = list(
            self.session.execute(
                select(AuditEvent)
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(10)
            ).scalars()
        )
        security_events = [
            e
            for e in self.session.execute(
                select(AuditEvent)
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(50)
            ).scalars()
            if e.event_type.startswith(SECURITY_EVENT_PREFIXES)
        ][:6]

        # Lightweight live operational health snapshot
        settings = get_settings()
        db_latency_ms: float | None = None
        db_ok = True
        started = time.perf_counter()
        try:
            self.session.execute(text("SELECT 1"))
            db_latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        except Exception:
            db_ok = False
        email_configured = (
            settings.is_graph_invitation_configured
            or settings.is_branded_email_provider_configured
            or settings.is_acs_email_configured
        )
        health_snapshot = PlatformHealthSnapshot(
            overall_status="healthy" if db_ok else "unavailable",
            api_status="healthy" if db_ok else "degraded",
            database_status="healthy" if db_ok else "unavailable",
            database_latency_ms=db_latency_ms,
            auth_mode=settings.auth_mode,
            mfa_enforced=True,
            db_rls_enabled=settings.db_rls_enabled,
            email_delivery_status="configured" if email_configured else "not_configured",
            checked_at_utc=datetime.now(UTC),
        )

        total_h = int(h_row[0] or 0)
        active_h = int(h_row[1] or 0)
        pending_h = int(h_row[2] or 0)
        inactive_h = int(h_row[3] or 0)
        suspended_h = int(h_row[4] or 0)

        return PlatformDashboardResponse(
            total_hospitals=total_h,
            active_hospitals=active_h,
            pending_hospitals=pending_h,
            inactive_hospitals=inactive_h,
            suspended_hospitals=suspended_h,
            total_users=int(u_row[0] or 0),
            active_users=int(u_row[1] or 0),
            super_admin_count=super_admin_count,
            hospital_admin_count=admin_count,
            active_hospital_memberships=active_memberships_count,
            pending_admin_invitations=pending_admin_invitations,
            total_doctors=int(doc_row[0] or 0),
            active_doctors=int(doc_row[1] or 0),
            total_departments=int(dept_row[0] or 0),
            active_departments=int(dept_row[1] or 0),
            total_patients=patient_count,
            global_specializations_count=spec_count,
            recent_audit_events_count=audit_count,
            hospital_status_distribution=[
                StatusBreakdownItem(status="Active", count=active_h),
                StatusBreakdownItem(status="Pending", count=pending_h),
                StatusBreakdownItem(status="Suspended", count=suspended_h),
                StatusBreakdownItem(status="Inactive", count=inactive_h),
            ],
            hospital_growth=_build_daily_series(hospital_dates, days),
            user_registrations=_build_daily_series(user_dates, days),
            recent_hospitals=[
                _hospital_to_summary(
                    h,
                    active_admin_count=metrics_map.get(h.hospital_id, (0, 0, 0, 0))[0],
                    department_count=metrics_map.get(h.hospital_id, (0, 0, 0, 0))[1],
                    doctor_count=metrics_map.get(h.hospital_id, (0, 0, 0, 0))[2],
                    specialization_count=metrics_map.get(h.hospital_id, (0, 0, 0, 0))[3],
                )
                for h in recent_hospitals
            ],
            recent_audit_events=enrich_audit_events(self.session, recent_audits),
            recent_security_events=enrich_audit_events(self.session, security_events),
            operational_health=health_snapshot,
        )

    def list_hospitals(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[PlatformHospitalSummary], int]:
        filters: list[ColumnElement[bool]] = []
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_code).contains(term, autoescape=True)
                    | func.lower(Hospital.registration_number).contains(term, autoescape=True)
                )
        if status:
            filters.append(Hospital.hospital_status == status)
        if date_from is not None:
            filters.append(Hospital.created_at >= date_from)
        if date_to is not None:
            filters.append(Hospital.created_at <= date_to)

        sort_column_map: dict[str, Any] = {
            "hospital_name": Hospital.hospital_name,
            "hospital_code": Hospital.hospital_code,
            "hospital_status": Hospital.hospital_status,
            "created_at": Hospital.created_at,
            "updated_at": Hospital.updated_at,
        }
        sort_col = sort_column_map.get(sort_by, Hospital.hospital_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        total = int(
            self.session.execute(
                select(func.count(Hospital.hospital_id)).where(*filters)
            ).scalar_one()
        )
        order_clauses = [order_expr]
        if sort_col is not Hospital.hospital_id:
            order_clauses.append(Hospital.hospital_id.asc())
        rows = list(
            self.session.execute(
                select(Hospital)
                .where(*filters)
                .order_by(*order_clauses)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        metrics_map = self._hospital_metrics_map([r.hospital_id for r in rows])
        summaries = [
            _hospital_to_summary(
                r,
                active_admin_count=metrics_map.get(r.hospital_id, (0, 0, 0, 0))[0],
                department_count=metrics_map.get(r.hospital_id, (0, 0, 0, 0))[1],
                doctor_count=metrics_map.get(r.hospital_id, (0, 0, 0, 0))[2],
                specialization_count=metrics_map.get(r.hospital_id, (0, 0, 0, 0))[3],
            )
            for r in rows
        ]
        return summaries, total

    def get_hospital(self, hospital_id: int) -> Hospital:
        row = self.session.execute(
            select(Hospital).where(Hospital.hospital_id == hospital_id)
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(f"Hospital {hospital_id} was not found.")
        return row

    def get_hospital_counts(self, hospital_id: int) -> tuple[int, int, int, int]:
        metrics = self._hospital_metrics_map([hospital_id])
        return metrics.get(hospital_id, (0, 0, 0, 0))

    def get_hospital_configuration_items(
        self, hospital_id: int
    ) -> tuple[dict[str, str], list[PlatformHospitalConfigurationItem]]:
        rows = list(
            self.session.execute(
                select(HospitalConfiguration)
                .where(HospitalConfiguration.hospital_id == hospital_id)
                .order_by(HospitalConfiguration.config_key.asc())
            ).scalars()
        )
        summary = {str(r.config_key): str(r.config_value) for r in rows}
        items = [
            PlatformHospitalConfigurationItem(
                config_key=str(r.config_key),
                config_value=str(r.config_value),
                description=r.description,
                updated_at=r.updated_at,
            )
            for r in rows
        ]
        return summary, items

    def list_hospital_departments(self, hospital_id: int) -> list[PlatformHospitalDepartmentItem]:
        rows = list(
            self.session.execute(
                select(Department)
                .where(Department.hospital_id == hospital_id)
                .order_by(Department.department_name.asc())
            ).scalars()
        )
        if not rows:
            return []
        dept_ids = [d.department_id for d in rows]
        doc_counts: dict[int, int] = {}
        try:
            count_rows = self.session.execute(
                select(DoctorDepartment.department_id, func.count(DoctorDepartment.doctor_id))
                .where(
                    DoctorDepartment.hospital_id == hospital_id,
                    DoctorDepartment.department_id.in_(dept_ids),
                )
                .group_by(DoctorDepartment.department_id)
            ).all()
            doc_counts = {int(did): int(cnt) for did, cnt in count_rows}
        except SQLAlchemyError:
            doc_counts = {}
        return [
            PlatformHospitalDepartmentItem(
                department_id=d.department_id,
                department_name=d.department_name,
                description=d.description,
                is_active=bool(d.is_active),
                doctor_count=doc_counts.get(d.department_id, 0),
            )
            for d in rows
        ]

    def list_hospital_specializations(
        self, hospital_id: int
    ) -> list[PlatformHospitalSpecializationItem]:
        rows = self.session.execute(
            select(
                Specialization.specialization_id,
                Specialization.specialization_name,
                HospitalSpecialization.is_active,
                Specialization.is_active,
            )
            .join(
                HospitalSpecialization,
                HospitalSpecialization.specialization_id == Specialization.specialization_id,
            )
            .where(HospitalSpecialization.hospital_id == hospital_id)
            .order_by(Specialization.specialization_name.asc())
        ).all()
        return [
            PlatformHospitalSpecializationItem(
                specialization_id=int(spec_id),
                specialization_name=str(spec_name),
                is_active=bool(is_active),
                global_is_active=bool(global_active),
            )
            for spec_id, spec_name, is_active, global_active in rows
        ]

    def list_hospital_doctors(self, hospital_id: int) -> list[PlatformHospitalDoctorItem]:
        rows = self.session.execute(
            select(HospitalDoctor, Doctor, UserAccount)
            .join(Doctor, Doctor.doctor_id == HospitalDoctor.doctor_id)
            .join(UserAccount, UserAccount.user_id == Doctor.user_id)
            .where(HospitalDoctor.hospital_id == hospital_id)
            .order_by(Doctor.last_name.asc(), Doctor.first_name.asc())
        ).all()
        if not rows:
            return []

        doc_ids = [d.doctor_id for _hd, d, _u in rows]
        user_ids = [u.user_id for _hd, _d, u in rows]

        membership_rows = self.session.execute(
            select(HospitalMembership.user_id, HospitalMembership.is_active)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.hospital_id == hospital_id,
                HospitalMembership.user_id.in_(user_ids),
                Role.role_name == RoleName.DOCTOR.value,
            )
        ).all()
        membership_map = {int(uid): bool(active) for uid, active in membership_rows}

        dept_map: dict[int, list[str]] = {did: [] for did in doc_ids}
        try:
            for did, dname in self.session.execute(
                select(DoctorDepartment.doctor_id, Department.department_name)
                .join(Department, Department.department_id == DoctorDepartment.department_id)
                .where(
                    DoctorDepartment.hospital_id == hospital_id,
                    DoctorDepartment.doctor_id.in_(doc_ids),
                )
                .order_by(Department.department_name.asc())
            ).all():
                dept_map[int(did)].append(str(dname))
        except SQLAlchemyError:
            pass

        spec_map: dict[int, list[str]] = {did: [] for did in doc_ids}
        try:
            for did, sname in self.session.execute(
                select(DoctorSpecialization.doctor_id, Specialization.specialization_name)
                .join(
                    Specialization,
                    Specialization.specialization_id == DoctorSpecialization.specialization_id,
                )
                .where(DoctorSpecialization.doctor_id.in_(doc_ids))
                .order_by(Specialization.specialization_name.asc())
            ).all():
                spec_map[int(did)].append(str(sname))
        except SQLAlchemyError:
            pass

        return [
            PlatformHospitalDoctorItem(
                doctor_id=d.doctor_id,
                user_id=u.user_id,
                first_name=d.first_name,
                last_name=d.last_name,
                display_name=u.display_name,
                email=u.email or "",
                professional_registration_no=d.professional_registration_no,
                doctor_status=hd.doctor_status,
                global_doctor_status=d.doctor_status,
                account_status=u.account_status,
                is_online_enabled=bool(hd.is_online_enabled),
                membership_active=membership_map.get(u.user_id, False),
                joined_at=hd.joined_at,
                departments=dept_map.get(d.doctor_id, []),
                specializations=spec_map.get(d.doctor_id, []),
            )
            for hd, d, u in rows
        ]

    def get_hospital_operational_stats_and_dependencies(
        self,
        hospital_id: int,
        *,
        admins: list[PlatformHospitalAdminMembershipItem],
        departments: list[PlatformHospitalDepartmentItem],
        doctors: list[PlatformHospitalDoctorItem],
        specializations: list[PlatformHospitalSpecializationItem],
    ) -> tuple[PlatformHospitalOperationalStats, PlatformHospitalDependencySummary]:
        active_admins = sum(1 for a in admins if a.invitation_status == "Active")
        pending_admins = sum(1 for a in admins if a.invitation_status == "PendingInvitation")
        active_depts = sum(1 for d in departments if d.is_active)
        inactive_depts = len(departments) - active_depts
        active_docs = sum(1 for d in doctors if d.doctor_status == "Active")
        pending_docs = sum(1 for d in doctors if d.doctor_status == "Pending")
        inactive_docs = sum(1 for d in doctors if d.doctor_status == "Inactive")
        active_specs = sum(1 for s in specializations if s.is_active)

        enrolled_patients = 0
        total_appointments = 0
        upcoming_appointments = 0
        available_slots = 0
        reserved_slots = 0

        try:
            enrolled_patients = int(
                self.session.execute(
                    select(func.count(HospitalPatient.hospital_patient_id)).where(
                        HospitalPatient.hospital_id == hospital_id
                    )
                ).scalar_one()
            )
        except SQLAlchemyError:
            enrolled_patients = 0

        try:
            appt_row = self.session.execute(
                select(
                    func.count(Appointment.appointment_id),
                    func.coalesce(
                        func.sum(case((Appointment.appointment_status == "Booked", 1), else_=0)), 0
                    ),
                ).where(Appointment.hospital_id == hospital_id)
            ).one()
            total_appointments = int(appt_row[0] or 0)
            upcoming_appointments = int(appt_row[1] or 0)
        except SQLAlchemyError:
            total_appointments = 0
            upcoming_appointments = 0

        try:
            slot_row = self.session.execute(
                select(
                    func.coalesce(
                        func.sum(case((AppointmentSlot.slot_status == "Available", 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(case((AppointmentSlot.slot_status == "Reserved", 1), else_=0)), 0
                    ),
                ).where(AppointmentSlot.hospital_id == hospital_id)
            ).one()
            available_slots = int(slot_row[0] or 0)
            reserved_slots = int(slot_row[1] or 0)
        except SQLAlchemyError:
            available_slots = 0
            reserved_slots = 0

        total_memberships = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id)).where(
                    HospitalMembership.hospital_id == hospital_id
                )
            ).scalar_one()
        )
        audit_events_count = int(
            self.session.execute(
                select(func.count(AuditEvent.audit_event_id)).where(
                    AuditEvent.hospital_id == hospital_id
                )
            ).scalar_one()
        )
        pending_invitations_count = int(
            self.session.execute(
                select(func.count(HospitalAdminInvitation.invitation_id)).where(
                    HospitalAdminInvitation.hospital_id == hospital_id,
                    HospitalAdminInvitation.invitation_status.in_(("Pending", "Failed")),
                    HospitalAdminInvitation.redeemed_at.is_(None),
                )
            ).scalar_one()
        )

        blockers: list[str] = []
        if len(departments) > 0:
            blockers.append(f"{len(departments)} department(s)")
        if len(doctors) > 0:
            blockers.append(f"{len(doctors)} doctor affiliation(s)")
        if total_memberships > 0:
            blockers.append(f"{total_memberships} hospital membership(s)")
        if enrolled_patients > 0:
            blockers.append(f"{enrolled_patients} enrolled patient(s)")
        if total_appointments > 0:
            blockers.append(f"{total_appointments} appointment(s)")
        if pending_invitations_count > 0:
            blockers.append(f"{pending_invitations_count} pending invitation(s)")
        if audit_events_count > 0:
            blockers.append(f"{audit_events_count} immutable audit record(s)")

        can_delete = len(blockers) == 0
        reason = (
            None
            if can_delete
            else (
                "Hospital has dependent records ("
                + ", ".join(blockers)
                + "). Use Suspend or Deactivate lifecycle actions instead of deletion."
            )
        )

        stats = PlatformHospitalOperationalStats(
            active_admins=active_admins,
            pending_admins=pending_admins,
            active_departments=active_depts,
            inactive_departments=inactive_depts,
            active_doctors=active_docs,
            pending_doctors=pending_docs,
            inactive_doctors=inactive_docs,
            active_specializations=active_specs,
            enrolled_patients=enrolled_patients,
            total_appointments=total_appointments,
            upcoming_appointments=upcoming_appointments,
            available_slots=available_slots,
            reserved_slots=reserved_slots,
        )
        deps = PlatformHospitalDependencySummary(
            can_delete=can_delete,
            departments=len(departments),
            doctors=len(doctors),
            memberships=total_memberships,
            patients=enrolled_patients,
            appointments=total_appointments,
            pending_invitations=pending_invitations_count,
            audit_events=audit_events_count,
            reason=reason,
        )
        return stats, deps

    def list_users(
        self,
        *,
        search: str | None = None,
        role: str | None = None,
        account_status: str | None = None,
        identity_provider: str | None = None,
        hospital_id: int | None = None,
        identity_linked: bool | None = None,
        sort_by: str = "user_id",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[PlatformUserSummary], int]:
        filters: list[ColumnElement[bool]] = []
        if search:
            term = search.strip().lower()
            if term:
                role_match_subq = (
                    select(UserRole.user_id)
                    .join(Role, Role.role_id == UserRole.role_id)
                    .where(
                        UserRole.is_active == True,  # noqa: E712
                        func.lower(Role.role_name).contains(term, autoescape=True),
                    )
                )
                hosp_match_subq = (
                    select(HospitalMembership.user_id)
                    .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                    .where(
                        func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                        | func.lower(Hospital.hospital_code).contains(term, autoescape=True)
                    )
                )
                filters.append(
                    func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                    | func.lower(UserAccount.display_name).contains(term, autoescape=True)
                    | func.lower(UserAccount.external_subject_id).contains(term, autoescape=True)
                    | UserAccount.user_id.in_(role_match_subq)
                    | UserAccount.user_id.in_(hosp_match_subq)
                )
        if role:
            role_subq = (
                select(UserRole.user_id)
                .join(Role, Role.role_id == UserRole.role_id)
                .where(Role.role_name == role, UserRole.is_active == True)  # noqa: E712
            )
            filters.append(UserAccount.user_id.in_(role_subq))
        if account_status:
            filters.append(UserAccount.account_status == account_status)
        else:
            filters.append(UserAccount.account_status != AccountStatus.DEPROVISIONED.value)
        if identity_provider:
            filters.append(UserAccount.identity_provider == identity_provider)
        if hospital_id is not None:
            hosp_subq = select(HospitalMembership.user_id).where(
                HospitalMembership.hospital_id == hospital_id
            )
            filters.append(UserAccount.user_id.in_(hosp_subq))
        if identity_linked is True:
            filters.append(~UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX))
        elif identity_linked is False:
            filters.append(UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX))

        sort_column_map: dict[str, Any] = {
            "user_id": UserAccount.user_id,
            "display_name": UserAccount.display_name,
            "email": UserAccount.email,
            "account_status": UserAccount.account_status,
            "created_at": UserAccount.created_at,
        }
        sort_col = sort_column_map.get(sort_by, UserAccount.user_id)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        total = int(
            self.session.execute(
                select(func.count(UserAccount.user_id)).where(*filters)
            ).scalar_one()
        )
        order_clauses = [order_expr]
        if sort_col is not UserAccount.user_id:
            order_clauses.append(UserAccount.user_id.asc())
        users = list(
            self.session.execute(
                select(UserAccount)
                .where(*filters)
                .order_by(*order_clauses)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        if not users:
            return [], total

        user_ids = [u.user_id for u in users]
        role_rows = self.session.execute(
            select(UserRole.user_id, Role.role_name)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(UserRole.user_id.in_(user_ids), UserRole.is_active == True)  # noqa: E712
        ).all()
        role_map: dict[int, list[str]] = {uid: [] for uid in user_ids}
        for uid, role_name in role_rows:
            role_map[int(uid)].append(str(role_name))

        hosp_count_rows = self.session.execute(
            select(
                HospitalMembership.user_id,
                func.count(func.distinct(HospitalMembership.hospital_id)),
            )
            .where(HospitalMembership.user_id.in_(user_ids))
            .group_by(HospitalMembership.user_id)
        ).all()
        hosp_count_map = {int(uid): int(cnt) for uid, cnt in hosp_count_rows}

        primary_membership_rows = self.session.execute(
            select(
                HospitalMembership.user_id,
                HospitalMembership.membership_id,
                Role.role_name,
            )
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(HospitalMembership.user_id.in_(user_ids))
            .order_by(HospitalMembership.membership_id.asc())
        ).all()
        primary_membership_map: dict[int, tuple[int, str]] = {}
        for uid, mid, rname in primary_membership_rows:
            primary_membership_map.setdefault(int(uid), (int(mid), str(rname)))

        doc_user_ids = {
            int(uid)
            for uid in self.session.execute(
                select(Doctor.user_id).where(Doctor.user_id.in_(user_ids))
            ).scalars()
        }
        pat_user_ids = {
            int(uid)
            for uid in self.session.execute(
                select(Patient.user_id).where(Patient.user_id.in_(user_ids))
            ).scalars()
        }
        last_activity_rows = self.session.execute(
            select(AuditEvent.actor_user_id, func.max(AuditEvent.occurred_at))
            .where(AuditEvent.actor_user_id.in_(user_ids))
            .group_by(AuditEvent.actor_user_id)
        ).all()
        last_activity_map = {int(uid): ts for uid, ts in last_activity_rows if uid is not None}

        items = [
            PlatformUserSummary(
                user_id=u.user_id,
                email=u.email or "",
                display_name=u.display_name,
                identity_provider=u.identity_provider,
                external_subject_id=u.external_subject_id,
                account_status=u.account_status,
                identity_linked=not u.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                is_active=u.account_status == AccountStatus.ACTIVE.value,
                roles=sorted(
                    role_map.get(u.user_id, []), key=lambda r: ROLE_CANONICAL_ORDER.get(r, 99)
                ),
                hospital_count=hosp_count_map.get(u.user_id, 0),
                primary_membership_id=(
                    primary_membership_map[u.user_id][0]
                    if u.user_id in primary_membership_map
                    else None
                ),
                primary_membership_role=(
                    primary_membership_map[u.user_id][1]
                    if u.user_id in primary_membership_map
                    else None
                ),
                has_doctor_profile=u.user_id in doc_user_ids,
                has_patient_profile=u.user_id in pat_user_ids,
                last_activity_at=last_activity_map.get(u.user_id),
                created_at=u.created_at,
            )
            for u in users
        ]
        return items, total

    def get_user_with_roles(self, user_id: int) -> tuple[UserAccount, list[str]]:
        user = self.session.execute(
            select(UserAccount).where(UserAccount.user_id == user_id)
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError(f"User {user_id} was not found.")
        role_names = list(
            self.session.execute(
                select(Role.role_name)
                .join(UserRole, UserRole.role_id == Role.role_id)
                .where(UserRole.user_id == user_id, UserRole.is_active == True)  # noqa: E712
                .order_by(Role.role_name.asc())
            ).scalars()
        )
        return user, sorted(
            [str(r) for r in role_names], key=lambda r: ROLE_CANONICAL_ORDER.get(r, 99)
        )

    def list_all_user_memberships(self, user_id: int) -> list[PlatformUserHospitalMembershipItem]:
        rows = self.session.execute(
            select(HospitalMembership, Hospital, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(HospitalMembership.user_id == user_id)
            .order_by(Hospital.hospital_name.asc(), Role.role_name.asc())
        ).all()
        return [
            PlatformUserHospitalMembershipItem(
                membership_id=m.membership_id,
                hospital_id=h.hospital_id,
                hospital_code=h.hospital_code,
                hospital_name=h.hospital_name,
                hospital_status=h.hospital_status,
                role_name=r.role_name,
                is_active=bool(m.is_active),
                created_at=m.created_at,
            )
            for m, h, r in rows
        ]

    def count_other_active_super_admins(self, exclude_user_id: int) -> int:
        return int(
            self.session.execute(
                select(func.count(func.distinct(UserRole.user_id)))
                .join(Role, Role.role_id == UserRole.role_id)
                .join(UserAccount, UserAccount.user_id == UserRole.user_id)
                .where(
                    Role.role_name == RoleName.SUPER_ADMIN.value,
                    UserRole.is_active == True,  # noqa: E712
                    UserAccount.account_status == AccountStatus.ACTIVE.value,
                    UserAccount.user_id != exclude_user_id,
                )
            ).scalar_one()
        )

    def list_hospital_admin_memberships(
        self,
        *,
        hospital_id: int | None = None,
        user_id: int | None = None,
        search: str | None = None,
        account_status: str | None = None,
        invitation_status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[PlatformHospitalAdminMembershipItem], int]:
        filters: list[ColumnElement[bool]] = [Role.role_name == RoleName.HOSPITAL_ADMIN.value]
        if hospital_id is not None:
            filters.append(HospitalMembership.hospital_id == hospital_id)
        if user_id is not None:
            filters.append(HospitalMembership.user_id == user_id)
        if account_status:
            filters.append(UserAccount.account_status == account_status)
        elif user_id is None and invitation_status is None:
            filters.append(UserAccount.account_status != AccountStatus.DEPROVISIONED.value)
        if invitation_status == "PendingInvitation":
            filters.append(
                UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX)
                | (UserAccount.account_status == AccountStatus.PENDING.value)
            )
        elif invitation_status == "Active":
            filters.extend(
                [
                    ~UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                    UserAccount.account_status == AccountStatus.ACTIVE.value,
                    HospitalMembership.is_active == True,  # noqa: E712
                ]
            )
        elif invitation_status == "Suspended":
            filters.extend(
                [
                    ~UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                    UserAccount.account_status != AccountStatus.PENDING.value,
                    (HospitalMembership.is_active == False)  # noqa: E712
                    | (UserAccount.account_status != AccountStatus.ACTIVE.value),
                ]
            )
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                    | func.lower(UserAccount.display_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_code).contains(term, autoescape=True)
                )

        sort_column_map: dict[str, Any] = {
            "hospital_name": Hospital.hospital_name,
            "display_name": UserAccount.display_name,
            "created_at": HospitalMembership.created_at,
            "account_status": UserAccount.account_status,
        }
        sort_col = sort_column_map.get(sort_by, Hospital.hospital_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        base_stmt = (
            select(HospitalMembership, Hospital, UserAccount)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(*filters)
        )
        total = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(*filters)
            ).scalar_one()
        )
        order_clauses = [order_expr]
        if sort_col is not UserAccount.display_name:
            order_clauses.append(UserAccount.display_name.asc())
        rows = self.session.execute(
            base_stmt.order_by(*order_clauses).offset((page - 1) * page_size).limit(page_size)
        ).all()

        membership_ids = [m.membership_id for m, _h, _u in rows]
        inv_map: dict[int, HospitalAdminInvitation] = {}
        if membership_ids:
            inv_rows = list(
                self.session.execute(
                    select(HospitalAdminInvitation)
                    .where(HospitalAdminInvitation.membership_id.in_(membership_ids))
                    .order_by(HospitalAdminInvitation.invitation_id.desc())
                ).scalars()
            )
            for inv in inv_rows:
                inv_map.setdefault(inv.membership_id, inv)

        items: list[PlatformHospitalAdminMembershipItem] = [
            _build_admin_membership_item(m, h, u, inv_map.get(m.membership_id))
            for m, h, u in rows
        ]
        return items, total

    def list_global_specializations(
        self,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        source_type: str | None = "Global",
        sort_by: str = "specialization_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[PlatformSpecializationItem], int]:
        filters: list[ColumnElement[bool]] = []
        if source_type == "Global":
            filters.append(Specialization.source_type == "Global")
            filters.append(Specialization.hospital_id.is_(None))
        elif source_type == "HospitalLocal":
            filters.append(Specialization.source_type == "HospitalLocal")
            filters.append(Specialization.hospital_id.is_not(None))
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Specialization.specialization_name).contains(term, autoescape=True)
                )
        if is_active is not None:
            filters.append(Specialization.is_active == bool(is_active))

        sort_column_map: dict[str, Any] = {
            "specialization_name": Specialization.specialization_name,
            "is_active": Specialization.is_active,
            "specialization_id": Specialization.specialization_id,
        }
        sort_col = sort_column_map.get(sort_by, Specialization.specialization_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        total = int(
            self.session.execute(
                select(func.count(Specialization.specialization_id)).where(*filters)
            ).scalar_one()
        )
        order_clauses = [order_expr]
        if sort_col is not Specialization.specialization_id:
            order_clauses.append(Specialization.specialization_id.asc())
        rows = list(
            self.session.execute(
                select(Specialization)
                .where(*filters)
                .order_by(*order_clauses)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        if not rows:
            return [], total
        spec_ids = [s.specialization_id for s in rows]
        usage_rows = self.session.execute(
            select(
                HospitalSpecialization.specialization_id,
                Hospital.hospital_id,
                Hospital.hospital_code,
                Hospital.hospital_name,
                HospitalSpecialization.is_active,
            )
            .join(Hospital, Hospital.hospital_id == HospitalSpecialization.hospital_id)
            .where(HospitalSpecialization.specialization_id.in_(spec_ids))
            .order_by(Hospital.hospital_name.asc())
        ).all()
        usage_map: dict[int, list[PlatformSpecializationHospitalUsage]] = {
            sid: [] for sid in spec_ids
        }
        for sid, hid, hcode, hname, hactive in usage_rows:
            usage_map[int(sid)].append(
                PlatformSpecializationHospitalUsage(
                    hospital_id=int(hid),
                    hospital_code=str(hcode),
                    hospital_name=str(hname),
                    is_active=bool(hactive),
                )
            )

        doc_count_map: dict[int, int] = {}
        try:
            doc_rows = self.session.execute(
                select(
                    DoctorSpecialization.specialization_id,
                    func.count(func.distinct(DoctorSpecialization.doctor_id)),
                )
                .where(DoctorSpecialization.specialization_id.in_(spec_ids))
                .group_by(DoctorSpecialization.specialization_id)
            ).all()
            doc_count_map = {int(sid): int(cnt) for sid, cnt in doc_rows}
        except SQLAlchemyError:
            doc_count_map = {}

        owner_hospital_ids = sorted({int(s.hospital_id) for s in rows if s.hospital_id is not None})
        owner_hospital_map: dict[int, tuple[str, str]] = {}
        if owner_hospital_ids:
            for ohid, ohcode, ohname in self.session.execute(
                select(Hospital.hospital_id, Hospital.hospital_code, Hospital.hospital_name).where(
                    Hospital.hospital_id.in_(owner_hospital_ids)
                )
            ).all():
                owner_hospital_map[int(ohid)] = (str(ohcode), str(ohname))

        items: list[PlatformSpecializationItem] = []
        for s in rows:
            hospitals = usage_map.get(s.specialization_id, [])
            owner_info = (
                owner_hospital_map.get(int(s.hospital_id))
                if s.hospital_id is not None
                else None
            )
            items.append(
                PlatformSpecializationItem(
                    specialization_id=s.specialization_id,
                    specialization_name=s.specialization_name,
                    description=s.description,
                    source_type="HospitalLocal" if s.source_type == "HospitalLocal" else "Global",
                    hospital_id=s.hospital_id,
                    hospital_code=owner_info[0] if owner_info else None,
                    hospital_name=owner_info[1] if owner_info else None,
                    is_active=bool(s.is_active),
                    hospital_count=len(hospitals),
                    active_hospital_count=sum(1 for h in hospitals if h.is_active),
                    doctor_count=doc_count_map.get(s.specialization_id, 0),
                    hospitals=hospitals,
                )
            )
        return items, total

    def list_audit_logs(
        self,
        *,
        hospital_id: int | None = None,
        actor_user_id: int | None = None,
        event_type: str | None = None,
        entity_name: str | None = None,
        outcome: AuditOutcomeValue | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_dir: SortDirection = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEvent], int, list[str], list[str]]:
        filters: list[ColumnElement[bool]] = []
        if hospital_id is not None:
            filters.append(AuditEvent.hospital_id == hospital_id)
        if actor_user_id is not None:
            filters.append(AuditEvent.actor_user_id == actor_user_id)
        if event_type:
            filters.append(AuditEvent.event_type == event_type.strip())
        if entity_name:
            filters.append(AuditEvent.entity_name == entity_name.strip())
        if outcome == "Failure":
            filters.append(
                AuditEvent.event_type.contains("Failed", autoescape=True)
                | AuditEvent.event_type.contains("Error", autoescape=True)
            )
        elif outcome == "Denied":
            filters.append(
                AuditEvent.event_type.contains("Denied", autoescape=True)
                | AuditEvent.event_type.contains("MfaRequired", autoescape=True)
                | AuditEvent.event_type.contains("NoActiveRoles", autoescape=True)
                | AuditEvent.event_type.contains("AccountInactive", autoescape=True)
                | AuditEvent.event_type.contains("NotFound", autoescape=True)
            )
        elif outcome == "Success":
            filters.append(
                ~AuditEvent.event_type.contains("Failed", autoescape=True)
                & ~AuditEvent.event_type.contains("Error", autoescape=True)
                & ~AuditEvent.event_type.contains("Denied", autoescape=True)
                & ~AuditEvent.event_type.contains("MfaRequired", autoescape=True)
                & ~AuditEvent.event_type.contains("NoActiveRoles", autoescape=True)
                & ~AuditEvent.event_type.contains("AccountInactive", autoescape=True)
                & ~AuditEvent.event_type.contains("NotFound", autoescape=True)
            )
        if date_from is not None:
            filters.append(AuditEvent.occurred_at >= date_from)
        if date_to is not None:
            filters.append(AuditEvent.occurred_at <= date_to)
        if search:
            term = search.strip().lower()
            if term:
                actor_match_subq = select(UserAccount.user_id).where(
                    func.lower(UserAccount.display_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                )
                filters.append(
                    func.lower(AuditEvent.event_type).contains(term, autoescape=True)
                    | func.lower(AuditEvent.entity_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(AuditEvent.entity_id, "")).contains(
                        term, autoescape=True
                    )
                    | func.lower(AuditEvent.event_summary).contains(term, autoescape=True)
                    | AuditEvent.actor_user_id.in_(actor_match_subq)
                )

        total = int(
            self.session.execute(
                select(func.count(AuditEvent.audit_event_id)).where(*filters)
            ).scalar_one()
        )
        order_expr = (
            AuditEvent.occurred_at.asc() if sort_dir == "asc" else AuditEvent.occurred_at.desc()
        )
        tie_expr = (
            AuditEvent.audit_event_id.asc()
            if sort_dir == "asc"
            else AuditEvent.audit_event_id.desc()
        )
        rows = list(
            self.session.execute(
                select(AuditEvent)
                .where(*filters)
                .order_by(order_expr, tie_expr)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        distinct_event_types = sorted(
            {
                str(val)
                for val in self.session.execute(
                    select(AuditEvent.event_type).distinct()
                ).scalars()
                if val
            }
        )
        distinct_entities = sorted(
            {
                str(val)
                for val in self.session.execute(
                    select(AuditEvent.entity_name).distinct()
                ).scalars()
                if val
            }
        )
        return rows, total, distinct_event_types, distinct_entities

    def add_audit(
        self,
        *,
        actor_user_id: int,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        summary: str,
        correlation_id: str | None,
        hospital_id: int | None,
    ) -> None:
        if hospital_id is None and get_settings().db_rls_enabled:
            return
        self.session.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                event_type=event_type,
                entity_name=entity_name,
                entity_id=entity_id,
                event_summary=summary[:500],
                correlation_id=_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )

    def commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise _classify_integrity_error(exc) from exc
        except Exception:
            self.session.rollback()
            raise


class PlatformService:
    """Application service for SuperAdmin platform operations."""

    def __init__(
        self,
        repository: PlatformRepository,
        invitation_provider: EntraB2BInvitationProvider | None = None,
        directory_provider: EntraDirectoryUserProvider | None = None,
        email_service: MediConnectEmailService | None = None,
    ) -> None:
        self.repository = repository
        self._invitation_provider = invitation_provider
        self._directory_provider = directory_provider
        self._email_service = email_service

    @property
    def invitation_provider(self) -> EntraB2BInvitationProvider:
        if self._invitation_provider is None:
            settings = get_settings()
            self._invitation_provider = (
                MicrosoftGraphInvitationProvider(settings)
                if settings.is_graph_invitation_configured
                else DisabledEntraInvitationProvider()
            )
        return self._invitation_provider

    @property
    def directory_provider(self) -> EntraDirectoryUserProvider:
        if self._directory_provider is None:
            settings = get_settings()
            self._directory_provider = (
                MicrosoftGraphDirectoryProvider(settings)
                if settings.is_graph_invitation_configured
                else DisabledEntraDirectoryProvider()
            )
        return self._directory_provider

    @property
    def email_service(self) -> MediConnectEmailService:
        if self._email_service is None:
            self._email_service = MediConnectEmailService(get_settings())
        return self._email_service

    def get_dashboard(
        self, principal: AuthenticatedPrincipal, *, days: int = 30
    ) -> PlatformDashboardResponse:
        _require_super_admin(principal)
        return self.repository.get_dashboard_counts(days=days)

    def list_hospitals(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformHospitalListResponse:
        _require_super_admin(principal)
        items, total = self.repository.list_hospitals(
            search=search,
            status=status,
            sort_by=sort_by,
            sort_dir=sort_dir,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformHospitalListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_hospital_detail(
        self, principal: AuthenticatedPrincipal, hospital_id: int
    ) -> PlatformHospitalDetailResponse:
        _require_super_admin(principal)
        row = self.repository.get_hospital(hospital_id)
        admin_count, dept_count, doctor_count, spec_count = self.repository.get_hospital_counts(
            hospital_id
        )
        admins, _ = self.repository.list_hospital_admin_memberships(
            hospital_id=hospital_id, page=1, page_size=50
        )
        departments = self.repository.list_hospital_departments(hospital_id)
        doctors = self.repository.list_hospital_doctors(hospital_id)
        specializations = self.repository.list_hospital_specializations(hospital_id)
        config_summary, config_items = self.repository.get_hospital_configuration_items(
            hospital_id
        )
        audit_rows, _, _, _ = self.repository.list_audit_logs(
            hospital_id=hospital_id, page=1, page_size=25
        )
        stats, deps = self.repository.get_hospital_operational_stats_and_dependencies(
            hospital_id,
            admins=admins,
            departments=departments,
            doctors=doctors,
            specializations=specializations,
        )
        return PlatformHospitalDetailResponse(
            hospital_id=row.hospital_id,
            hospital_code=row.hospital_code,
            hospital_name=row.hospital_name,
            registration_number=row.registration_number,
            hospital_status=row.hospital_status,
            created_at=row.created_at,
            updated_at=row.updated_at,
            active_admin_count=admin_count,
            department_count=dept_count,
            specialization_count=spec_count,
            doctor_count=doctor_count,
            configuration_summary=config_summary,
            configuration_items=config_items,
            administrators=admins,
            departments=departments,
            doctors=doctors,
            specializations=specializations,
            operational_stats=stats,
            dependencies=deps,
            audit_history=enrich_audit_events(self.repository.session, audit_rows),
        )

    def create_hospital(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformHospitalCreateRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalSummary:
        _require_super_admin(principal)
        dup = self.repository.session.execute(
            select(Hospital).where(
                (func.lower(Hospital.hospital_code) == payload.hospital_code.lower())
                | (func.lower(Hospital.registration_number) == payload.registration_number.lower())
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError("A hospital with this code or registration number already exists.")
        row = Hospital(
            hospital_code=payload.hospital_code,
            hospital_name=payload.hospital_name,
            registration_number=payload.registration_number,
            hospital_status=payload.hospital_status,
        )
        self.repository.session.add(row)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformHospitalCreated",
            entity_name="Hospital",
            entity_id=str(row.hospital_id),
            summary=f"Created hospital '{row.hospital_name}' ({row.hospital_code}).",
            correlation_id=correlation_id,
            hospital_id=row.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return _hospital_to_summary(row)

    def update_hospital(
        self,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        payload: PlatformHospitalUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalSummary:
        _require_super_admin(principal)
        row = self.repository.get_hospital(hospital_id)
        changes = payload.model_dump(exclude_unset=True)
        if "registration_number" in changes and changes["registration_number"] is not None:
            dup = self.repository.session.execute(
                select(Hospital.hospital_id).where(
                    func.lower(Hospital.registration_number)
                    == str(changes["registration_number"]).lower(),
                    Hospital.hospital_id != hospital_id,
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ConflictError("Another hospital already uses this registration number.")
        for field, value in changes.items():
            setattr(row, field, value)
        row.updated_at = datetime.now(UTC)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformHospitalUpdated",
            entity_name="Hospital",
            entity_id=str(hospital_id),
            summary=f"Updated hospital fields: {', '.join(sorted(changes))}.",
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        a_cnt, d_cnt, doc_cnt, s_cnt = self.repository.get_hospital_counts(hospital_id)
        return _hospital_to_summary(
            row,
            active_admin_count=a_cnt,
            department_count=d_cnt,
            doctor_count=doc_cnt,
            specialization_count=s_cnt,
        )

    def set_hospital_status(
        self,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        status_value: str,
        correlation_id: str | None,
        *,
        is_reactivation: bool = False,
        reason: str | None = None,
    ) -> PlatformHospitalSummary:
        _require_super_admin(principal)
        row = self.repository.get_hospital(hospital_id)
        previous_status = row.hospital_status
        row.hospital_status = status_value
        row.updated_at = datetime.now(UTC)
        if status_value == "Active":
            event_type = (
                "PlatformHospitalReactivated"
                if (is_reactivation or previous_status in ("Suspended", "Inactive"))
                else "PlatformHospitalActivated"
            )
        elif status_value == "Suspended":
            event_type = "PlatformHospitalSuspended"
        else:
            event_type = "PlatformHospitalDeactivated"
        reason_suffix = f" Reason: {reason}." if reason else ""
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="Hospital",
            entity_id=str(hospital_id),
            summary=(
                f"Changed hospital '{row.hospital_name}' status from "
                f"{previous_status} to {status_value}.{reason_suffix}"
            ),
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        a_cnt, d_cnt, doc_cnt, s_cnt = self.repository.get_hospital_counts(hospital_id)
        return _hospital_to_summary(
            row,
            active_admin_count=a_cnt,
            department_count=d_cnt,
            doctor_count=doc_cnt,
            specialization_count=s_cnt,
        )

    def delete_hospital(
        self,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        correlation_id: str | None,
        *,
        reason: str | None = None,
    ) -> None:
        """Dependency-aware hospital deletion guard (prefers lifecycle changes over deletion)."""
        _require_super_admin(principal)
        detail = self.get_hospital_detail(principal, hospital_id)
        if not detail.dependencies.can_delete:
            rejection_reason = (
                detail.dependencies.reason
                or "Hospital has dependent clinical, operational, or audit records "
                "and cannot be deleted."
            )
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type="HospitalDeletionRejected",
                entity_name="Hospital",
                entity_id=str(hospital_id),
                summary=(
                    f"Rejected hard deletion of hospital '{detail.hospital_name}' "
                    f"({detail.hospital_code}): {rejection_reason}"
                ),
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            self.repository.commit()
            raise ConflictError(rejection_reason)
        row = self.repository.get_hospital(hospital_id)
        name = row.hospital_name
        code = row.hospital_code
        self.repository.session.delete(row)
        reason_suffix = f" Reason: {reason.strip()}." if reason and reason.strip() else ""
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformHospitalDeleted",
            entity_name="Hospital",
            entity_id=str(hospital_id),
            summary=(
                f"Deleted unused hospital '{name}' ({code}) with zero dependent records."
                f"{reason_suffix}"
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()

    def list_users(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        role: str | None = None,
        account_status: str | None = None,
        identity_provider: str | None = None,
        hospital_id: int | None = None,
        identity_linked: bool | None = None,
        sort_by: str = "user_id",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformUserListResponse:
        _require_super_admin(principal)
        items, total = self.repository.list_users(
            search=search,
            role=role,
            account_status=account_status,
            identity_provider=identity_provider,
            hospital_id=hospital_id,
            identity_linked=identity_linked,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformUserListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_user_detail(
        self, principal: AuthenticatedPrincipal, user_id: int
    ) -> PlatformUserDetailResponse:
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        memberships, _ = self.repository.list_hospital_admin_memberships(
            user_id=user_id, page=1, page_size=50
        )
        all_memberships = self.repository.list_all_user_memberships(user_id)
        audit_rows, _, _, _ = self.repository.list_audit_logs(
            actor_user_id=user_id, page=1, page_size=20
        )
        membership_id_strs = [str(m.membership_id) for m in all_memberships]
        invitation_id_strs = [
            str(m.invitation_id) for m in memberships if m.invitation_id is not None
        ]
        target_conditions: list[ColumnElement[bool]] = [
            (AuditEvent.entity_name.in_(["UserAccount", "UserRole"]))
            & (AuditEvent.entity_id == str(user_id))
        ]
        if membership_id_strs:
            target_conditions.append(
                (AuditEvent.entity_name == "HospitalMembership")
                & (AuditEvent.entity_id.in_(membership_id_strs))
            )
        if invitation_id_strs:
            target_conditions.append(
                (AuditEvent.entity_name == "HospitalAdminInvitation")
                & (AuditEvent.entity_id.in_(invitation_id_strs))
            )

        target_audit_rows: list[AuditEvent] = []
        for cond in target_conditions:
            target_audit_rows.extend(
                self.repository.session.execute(
                    select(AuditEvent)
                    .where(cond)
                    .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                    .limit(20)
                ).scalars()
            )
        merged_by_id = {ev.audit_event_id: ev for ev in [*audit_rows, *target_audit_rows]}
        merged_audits = sorted(
            merged_by_id.values(),
            key=lambda e: (e.occurred_at, e.audit_event_id),
            reverse=True,
        )[:25]

        doctor_id = self.repository.session.execute(
            select(Doctor.doctor_id).where(Doctor.user_id == user_id)
        ).scalar_one_or_none()
        patient_id = self.repository.session.execute(
            select(Patient.patient_id).where(Patient.user_id == user_id)
        ).scalar_one_or_none()
        last_activity_at = self.repository.session.execute(
            select(func.max(AuditEvent.occurred_at)).where(AuditEvent.actor_user_id == user_id)
        ).scalar_one_or_none()

        distinct_hosp_ids = {m.hospital_id for m in all_memberships}
        return PlatformUserDetailResponse(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=user.account_status == AccountStatus.ACTIVE.value,
            roles=roles,
            hospital_count=len(distinct_hosp_ids),
            has_doctor_profile=doctor_id is not None,
            has_patient_profile=patient_id is not None,
            doctor_id=int(doctor_id) if doctor_id is not None else None,
            patient_id=int(patient_id) if patient_id is not None else None,
            last_activity_at=last_activity_at,
            last_sign_in_supported=False,
            created_at=user.created_at,
            memberships=memberships,
            all_memberships=all_memberships,
            audit_history=enrich_audit_events(self.repository.session, merged_audits),
        )

    def _guard_user_disable_or_demote(
        self, principal: AuthenticatedPrincipal, user_id: int, roles: list[str], action_label: str
    ) -> None:
        if user_id == principal.user_id:
            raise DomainValidationError(
                f"You cannot {action_label} your own active SuperAdmin account."
            )
        if RoleName.SUPER_ADMIN.value in roles:
            remaining = self.repository.count_other_active_super_admins(user_id)
            if remaining < 1:
                raise DomainValidationError(
                    "Cannot disable or demote the last active SuperAdmin account without an "
                    "approved recovery administrator."
                )

    def set_user_account_status(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        target_status: str,
        correlation_id: str | None,
        *,
        event_override: str | None = None,
        deactivate_memberships: bool = False,
        reason: str | None = None,
    ) -> PlatformUserSummary:
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        if target_status != AccountStatus.ACTIVE.value:
            self._guard_user_disable_or_demote(
                principal, user_id, roles, "disable or suspend"
            )
        if target_status == AccountStatus.ACTIVE.value:
            if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
                raise DomainValidationError(
                    "Cannot activate account before a verified immutable Entra Object ID is linked."
                )
            if user.account_status == AccountStatus.DEPROVISIONED.value:
                raise DomainValidationError(
                    "Deprovisioned accounts cannot be reactivated directly. Use Restore Account "
                    "to revalidate identity and explicitly select eligible hospital memberships."
                )
        user.account_status = target_status
        deactivated_count = 0
        if deactivate_memberships:
            active_memberships = list(
                self.repository.session.execute(
                    select(HospitalMembership).where(
                        HospitalMembership.user_id == user_id,
                        HospitalMembership.is_active == True,  # noqa: E712
                    )
                ).scalars()
            )
            for m in active_memberships:
                m.is_active = False
                deactivated_count += 1

        if target_status != AccountStatus.ACTIVE.value:
            get_token_revocation_store().revoke_subject(user.external_subject_id)

        event_type = event_override or (
            "PlatformUserReactivated"
            if target_status == AccountStatus.ACTIVE.value
            else (
                "PlatformUserSuspended"
                if target_status == AccountStatus.SUSPENDED.value
                else "PlatformUserDeactivated"
            )
        )
        reason_suffix = f" Reason: {reason}." if reason else ""
        membership_suffix = (
            f" Deactivated {deactivated_count} active hospital membership(s)."
            if deactivated_count > 0
            else ""
        )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="UserAccount",
            entity_id=str(user_id),
            summary=(
                f"Set user '{user.email or user.display_name}' account status to {target_status}."
                f"{membership_suffix}{reason_suffix}"
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(user)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=user.account_status == AccountStatus.ACTIVE.value,
            roles=roles,
            created_at=user.created_at,
        )

    def deprovision_user(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        payload: PlatformUserDeprovisionRequest,
        correlation_id: str | None,
    ) -> PlatformUserSummary:
        """Controlled soft-deprovisioning: removes active access while preserving all history."""
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        self._guard_user_disable_or_demote(principal, user_id, roles, "deprovision")

        now = datetime.now(UTC)
        user.account_status = AccountStatus.DEPROVISIONED.value

        active_memberships = list(
            self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.user_id == user_id,
                    HospitalMembership.is_active == True,  # noqa: E712
                )
            ).scalars()
        )
        for membership in active_memberships:
            membership.is_active = False

        # Revoke only unredeemed pending/failed invitations; preserve accepted & historical rows
        unredeemed_invs = list(
            self.repository.session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.user_id == user_id,
                    HospitalAdminInvitation.redeemed_at.is_(None),
                    HospitalAdminInvitation.invitation_status.in_(("Pending", "Failed")),
                )
            ).scalars()
        )
        for inv in unredeemed_invs:
            inv.invitation_status = "Revoked"
            inv.revoked_at = now
            inv.updated_at = now

        get_token_revocation_store().revoke_subject(user.external_subject_id)

        entra_cleanup_status = (
            "not_linked"
            if user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
            else "pending_entra_cleanup"
        )
        entra_cleanup_detail: str | None = (
            "Microsoft Entra guest account was not deleted (retained in directory)."
            if entra_cleanup_status == "pending_entra_cleanup"
            else None
        )
        if (
            payload.delete_from_entra
            and not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
        ):
            del_res = self.directory_provider.delete_user(user.external_subject_id)
            if del_res.outcome in ("deleted_in_entra", "already_deleted"):
                entra_cleanup_status = del_res.outcome
                entra_cleanup_detail = (
                    "Microsoft Entra user moved to recoverable deleted-users state."
                )
                self.repository.add_audit(
                    actor_user_id=principal.user_id,
                    event_type="EntraGuestDeletionSucceeded",
                    entity_name="UserAccount",
                    entity_id=str(user_id),
                    summary=(
                        f"Moved Entra user '{_mask_entra_oid(user.external_subject_id)}' "
                        f"to recoverable deleted-users state (outcome={del_res.outcome})."
                    ),
                    correlation_id=correlation_id,
                    hospital_id=None,
                )
            elif del_res.outcome == "not_configured":
                entra_cleanup_status = "not_configured"
                entra_cleanup_detail = del_res.error_detail
            else:
                entra_cleanup_status = "failed"
                entra_cleanup_detail = del_res.error_detail or (
                    f"Microsoft Graph user deletion failed ({del_res.error_code})."
                )
                self.repository.add_audit(
                    actor_user_id=principal.user_id,
                    event_type="EntraGuestDeletionFailed",
                    entity_name="UserAccount",
                    entity_id=str(user_id),
                    summary=(
                        f"Entra user deletion failed for "
                        f"'{_mask_entra_oid(user.external_subject_id)}' "
                        f"(http={del_res.http_status}, code={del_res.error_code})."
                    ),
                    correlation_id=correlation_id,
                    hospital_id=None,
                )

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformUserDeprovisioned",
            entity_name="UserAccount",
            entity_id=str(user_id),
            summary=(
                f"Soft-deprovisioned user '{user.email or user.display_name}'. "
                f"Deactivated {len(active_memberships)} active hospital membership(s) and "
                f"revoked {len(unredeemed_invs)} unredeemed invitation(s); preserved identity, "
                f"clinical, invitation, and audit history. Entra={entra_cleanup_status}. "
                f"Reason: {payload.reason}."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(user)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=False,
            roles=roles,
            created_at=user.created_at,
            entra_cleanup_status=entra_cleanup_status,
            entra_cleanup_detail=entra_cleanup_detail,
        )

    def get_user_entra_status(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
    ) -> PlatformEntraUserStatusResponse:
        """Inspect live Microsoft Entra directory status using immutable Object ID only."""
        _require_super_admin(principal)
        user, _roles = self.repository.get_user_with_roles(user_id)
        oid: str | None = (
            user.external_subject_id
            if not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
            else None
        )
        if oid is None:
            latest_inv = self.repository.session.execute(
                select(HospitalAdminInvitation)
                .where(
                    HospitalAdminInvitation.user_id == user_id,
                    HospitalAdminInvitation.invited_user_entra_oid.is_not(None),
                )
                .order_by(HospitalAdminInvitation.invitation_id.desc())
                .limit(1)
            ).scalar_one_or_none()
            if latest_inv and latest_inv.invited_user_entra_oid:
                oid = latest_inv.invited_user_entra_oid

        if not oid:
            return PlatformEntraUserStatusResponse(
                user_id=user_id,
                entra_oid_masked=None,
                status="not_linked",
                detail="No immutable Microsoft Entra Object ID is linked to this user yet.",
            )

        res = self.directory_provider.get_user_status(oid)
        return PlatformEntraUserStatusResponse(
            user_id=user_id,
            entra_oid_masked=_mask_entra_oid(oid),
            status=res.status,
            account_enabled=res.account_enabled,
            http_status=res.http_status,
            required_permission=res.required_permission,
            detail=res.error_detail,
        )

    def delete_pending_hospital_admin_invitation(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        payload: PlatformPendingInvitationDeleteRequest,
        correlation_id: str | None,
    ) -> PlatformPendingInvitationDeleteResponse:
        """Permanently delete a never-redeemed pending invitation/membership & write tombstone."""
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(HospitalMembership.membership_id == membership_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Hospital membership {membership_id} was not found.")
        membership, hospital, user, role = row
        if role.role_name == RoleName.SUPER_ADMIN.value:
            raise AuthorizationError("SuperAdmin accounts cannot be deleted via People & Access.")

        if not user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise ConflictError(
                "This user already has a redeemed Microsoft Entra identity. "
                "Use Deprovision User instead of Delete Pending Invitation."
            )

        inv_rows = list(
            self.repository.session.execute(
                select(HospitalAdminInvitation)
                .where(HospitalAdminInvitation.membership_id == membership_id)
                .order_by(HospitalAdminInvitation.invitation_id.desc())
            )
            .scalars()
            .all()
        )
        if any(
            inv.invitation_status == "Accepted" or inv.redeemed_at is not None
            for inv in inv_rows
        ):
            raise ConflictError(
                "Cannot permanently delete an already-accepted invitation. "
                "Use Deprovision User instead."
            )

        guest_oid = next(
            (inv.invited_user_entra_oid for inv in inv_rows if inv.invited_user_entra_oid),
            None,
        )
        entra_cleanup_status = "not_linked" if not guest_oid else "not_requested"
        entra_cleanup_detail: str | None = None
        entra_http_status: int | None = None
        entra_audit_event: tuple[str, str] | None = None
        if payload.delete_from_entra and guest_oid:
            del_res = self.directory_provider.delete_user(guest_oid)
            entra_http_status = del_res.http_status
            if del_res.outcome in ("deleted_in_entra", "already_deleted"):
                entra_cleanup_status = del_res.outcome
                entra_cleanup_detail = (
                    "Microsoft Entra guest moved to recoverable deleted-users state."
                )
                entra_audit_event = (
                    "EntraGuestDeletionSucceeded",
                    (
                        f"Moved pending Entra guest '{_mask_entra_oid(guest_oid)}' "
                        f"to recoverable deleted-users state."
                    ),
                )
            elif del_res.outcome == "not_configured":
                entra_cleanup_status = "not_configured"
                entra_cleanup_detail = del_res.error_detail
            else:
                entra_cleanup_status = "failed"
                entra_cleanup_detail = del_res.error_detail or (
                    f"Microsoft Graph guest deletion failed ({del_res.error_code})."
                )
                entra_audit_event = (
                    "EntraGuestDeletionFailed",
                    (
                        f"Entra guest deletion failed for '{_mask_entra_oid(guest_oid)}' "
                        f"(http={del_res.http_status}, code={del_res.error_code})."
                    ),
                )

        target_user_id = user.user_id
        target_email = user.email or ""
        target_name = user.display_name
        hospital_id = hospital.hospital_id
        hospital_code = hospital.hospital_code
        invitations_deleted = len(inv_rows)
        insp = inspect(self.repository.session.connection())

        # If this pending membership is for a Doctor with zero clinical/scheduling records,
        # remove hospital-scoped doctor affiliations (and unlinked Doctor row if last hospital).
        if role.role_name == RoleName.DOCTOR.value:
            doc = self.repository.session.execute(
                select(Doctor).where(Doctor.user_id == target_user_id)
            ).scalar_one_or_none()
            if doc is not None:
                has_appts = (
                    insp.has_table("Appointment")
                    and self.repository.session.execute(
                        select(Appointment.appointment_id)
                        .where(
                            Appointment.doctor_id == doc.doctor_id,
                            Appointment.hospital_id == hospital_id,
                        )
                        .limit(1)
                    ).scalar_one_or_none()
                    is not None
                )
                has_slots = (
                    insp.has_table("AppointmentSlot")
                    and self.repository.session.execute(
                        select(AppointmentSlot.slot_id)
                        .where(
                            AppointmentSlot.doctor_id == doc.doctor_id,
                            AppointmentSlot.hospital_id == hospital_id,
                        )
                        .limit(1)
                    ).scalar_one_or_none()
                    is not None
                )
                has_leaves = (
                    insp.has_table("DoctorLeave")
                    and self.repository.session.execute(
                        select(DoctorLeave.leave_id)
                        .where(
                            DoctorLeave.doctor_id == doc.doctor_id,
                            DoctorLeave.hospital_id == hospital_id,
                        )
                        .limit(1)
                    ).scalar_one_or_none()
                    is not None
                )
                has_hours = (
                    insp.has_table("DoctorWorkingHour")
                    and self.repository.session.execute(
                        select(DoctorWorkingHour.working_hour_id)
                        .where(
                            DoctorWorkingHour.doctor_id == doc.doctor_id,
                            DoctorWorkingHour.hospital_id == hospital_id,
                        )
                        .limit(1)
                    ).scalar_one_or_none()
                    is not None
                )
                has_wl = (
                    insp.has_table("WaitingListEntry")
                    and self.repository.session.execute(
                        select(WaitingListEntry.waiting_list_id)
                        .where(
                            WaitingListEntry.doctor_id == doc.doctor_id,
                            WaitingListEntry.hospital_id == hospital_id,
                        )
                        .limit(1)
                    ).scalar_one_or_none()
                    is not None
                )
                if has_appts or has_slots or has_leaves or has_hours or has_wl:
                    raise ConflictError(
                        "Cannot permanently delete this doctor because clinical or scheduling "
                        "records exist. Use Deprovision User instead."
                    )

                dept_ids_in_hosp = list(
                    self.repository.session.execute(
                        select(Department.department_id).where(
                            Department.hospital_id == hospital_id
                        )
                    ).scalars()
                )
                if dept_ids_in_hosp:
                    for dd in self.repository.session.execute(
                        select(DoctorDepartment).where(
                            DoctorDepartment.doctor_id == doc.doctor_id,
                            DoctorDepartment.department_id.in_(dept_ids_in_hosp),
                        )
                    ).scalars():
                        self.repository.session.delete(dd)
                for hd in self.repository.session.execute(
                    select(HospitalDoctor).where(
                        HospitalDoctor.doctor_id == doc.doctor_id,
                        HospitalDoctor.hospital_id == hospital_id,
                    )
                ).scalars():
                    self.repository.session.delete(hd)
                self.repository.session.flush()

                remaining_hds = int(
                    self.repository.session.execute(
                        select(func.count(HospitalDoctor.hospital_doctor_id)).where(
                            HospitalDoctor.doctor_id == doc.doctor_id
                        )
                    ).scalar_one()
                )
                if remaining_hds == 0:
                    for ds in self.repository.session.execute(
                        select(DoctorSpecialization).where(
                            DoctorSpecialization.doctor_id == doc.doctor_id
                        )
                    ).scalars():
                        self.repository.session.delete(ds)
                    self.repository.session.delete(doc)

        for inv in inv_rows:
            self.repository.session.delete(inv)
        self.repository.session.delete(membership)
        self.repository.session.flush()

        # Delete UserAccount only if no other memberships or clinical/audit FK references exist
        remaining_memberships = int(
            self.repository.session.execute(
                select(func.count(HospitalMembership.membership_id)).where(
                    HospitalMembership.user_id == target_user_id
                )
            ).scalar_one()
        )
        remaining_invs = int(
            self.repository.session.execute(
                select(func.count(HospitalAdminInvitation.invitation_id)).where(
                    HospitalAdminInvitation.user_id == target_user_id
                )
            ).scalar_one()
        )
        has_doctor = (
            self.repository.session.execute(
                select(Doctor.doctor_id).where(Doctor.user_id == target_user_id).limit(1)
            ).scalar_one_or_none()
            is not None
        )
        has_patient = (
            self.repository.session.execute(
                select(Patient.patient_id).where(Patient.user_id == target_user_id).limit(1)
            ).scalar_one_or_none()
            is not None
        )
        has_audit_actor = (
            self.repository.session.execute(
                select(AuditEvent.audit_event_id)
                .where(AuditEvent.actor_user_id == target_user_id)
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        has_access_log = (
            insp.has_table("PatientRecordAccessLog")
            and self.repository.session.execute(
                select(PatientRecordAccessLog.access_log_id)
                .where(PatientRecordAccessLog.actor_user_id == target_user_id)
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )

        user_deleted = False
        if (
            remaining_memberships == 0
            and remaining_invs == 0
            and not has_doctor
            and not has_patient
            and not has_audit_actor
            and not has_access_log
        ):
            user_roles = list(
                self.repository.session.execute(
                    select(UserRole).where(UserRole.user_id == target_user_id)
                ).scalars()
            )
            for ur in user_roles:
                self.repository.session.delete(ur)
            self.repository.session.delete(user)
            user_deleted = True

        if entra_audit_event is not None:
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type=entra_audit_event[0],
                entity_name="HospitalMembership",
                entity_id=str(membership_id),
                summary=entra_audit_event[1],
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PendingInvitationDeleted",
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"Deleted pending never-redeemed invitation(s) ({invitations_deleted}) and "
                f"membership #{membership_id} for '{target_email or target_name}' at "
                f"'{hospital_code}'. user_deleted={user_deleted}, "
                f"entra={entra_cleanup_status}. Reason: {payload.reason}."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        return PlatformPendingInvitationDeleteResponse(
            deleted=True,
            membership_id=membership_id,
            hospital_id=hospital_id,
            user_id=target_user_id,
            user_deleted=user_deleted,
            invitations_deleted=invitations_deleted,
            entra_cleanup_status=entra_cleanup_status,
            entra_cleanup_detail=entra_cleanup_detail,
            entra_http_status=entra_http_status,
        )

    def delete_pending_user_account(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        payload: PlatformPendingInvitationDeleteRequest,
        correlation_id: str | None,
    ) -> PlatformPendingAccountDeleteResponse:
        """Delete an orphaned unlinked pending user account (zero/no active memberships)."""
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        if RoleName.SUPER_ADMIN.value in roles:
            raise AuthorizationError("SuperAdmin accounts cannot be deleted via People & Access.")

        if not user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise ConflictError(
                "This user already has a redeemed Microsoft Entra identity. "
                "Use Deprovision User instead of deleting the pending account."
            )

        memberships = list(
            self.repository.session.execute(
                select(HospitalMembership).where(HospitalMembership.user_id == user_id)
            ).scalars()
        )
        if any(m.is_active for m in memberships):
            raise ConflictError(
                "Cannot delete an account with active hospital memberships. "
                "Deactivate or deprovision the membership first."
            )

        inv_rows = list(
            self.repository.session.execute(
                select(HospitalAdminInvitation).where(HospitalAdminInvitation.user_id == user_id)
            ).scalars()
        )
        if any(
            inv.invitation_status == "Accepted" or inv.redeemed_at is not None
            for inv in inv_rows
        ):
            raise ConflictError(
                "Cannot permanently delete an account with an already-accepted invitation. "
                "Use Deprovision User instead."
            )

        insp = inspect(self.repository.session.connection())
        has_patient = (
            self.repository.session.execute(
                select(Patient.patient_id).where(Patient.user_id == user_id).limit(1)
            ).scalar_one_or_none()
            is not None
        )
        has_audit_actor = (
            self.repository.session.execute(
                select(AuditEvent.audit_event_id)
                .where(AuditEvent.actor_user_id == user_id)
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        has_access_log = (
            insp.has_table("PatientRecordAccessLog")
            and self.repository.session.execute(
                select(PatientRecordAccessLog.access_log_id)
                .where(PatientRecordAccessLog.actor_user_id == user_id)
                .limit(1)
            ).scalar_one_or_none()
            is not None
        )
        if has_patient or has_audit_actor or has_access_log:
            raise ConflictError(
                "Cannot permanently delete this pending account because protected clinical or "
                "audit references exist. Use Deprovision User instead."
            )

        doctor_deleted = False
        doc = self.repository.session.execute(
            select(Doctor).where(Doctor.user_id == user_id)
        ).scalar_one_or_none()
        if doc is not None:
            for tbl, col in (
                ("Appointment", Appointment.doctor_id),
                ("AppointmentSlot", AppointmentSlot.doctor_id),
                ("DoctorLeave", DoctorLeave.doctor_id),
                ("DoctorWorkingHour", DoctorWorkingHour.doctor_id),
                ("WaitingListEntry", WaitingListEntry.doctor_id),
            ):
                if insp.has_table(tbl):
                    exists = (
                        self.repository.session.execute(
                            select(col).where(col == doc.doctor_id).limit(1)
                        ).scalar_one_or_none()
                        is not None
                    )
                    if exists:
                        raise ConflictError(
                            "Cannot permanently delete this doctor because clinical or scheduling "
                            "records exist. Use Deprovision User instead."
                        )

            for dd in self.repository.session.execute(
                select(DoctorDepartment).where(DoctorDepartment.doctor_id == doc.doctor_id)
            ).scalars():
                self.repository.session.delete(dd)
            for ds in self.repository.session.execute(
                select(DoctorSpecialization).where(DoctorSpecialization.doctor_id == doc.doctor_id)
            ).scalars():
                self.repository.session.delete(ds)
            for hd in self.repository.session.execute(
                select(HospitalDoctor).where(HospitalDoctor.doctor_id == doc.doctor_id)
            ).scalars():
                self.repository.session.delete(hd)
            self.repository.session.flush()
            self.repository.session.delete(doc)
            doctor_deleted = True

        guest_oid = next(
            (inv.invited_user_entra_oid for inv in inv_rows if inv.invited_user_entra_oid),
            None,
        )
        entra_cleanup_status = "not_linked" if not guest_oid else "not_requested"
        entra_cleanup_detail: str | None = None
        entra_http_status: int | None = None
        if payload.delete_from_entra and guest_oid:
            del_res = self.directory_provider.delete_user(guest_oid)
            entra_http_status = del_res.http_status
            if del_res.outcome in ("deleted_in_entra", "already_deleted"):
                entra_cleanup_status = del_res.outcome
                entra_cleanup_detail = (
                    "Microsoft Entra guest moved to recoverable deleted-users state."
                )
            elif del_res.outcome == "not_configured":
                entra_cleanup_status = "not_configured"
                entra_cleanup_detail = del_res.error_detail
            else:
                entra_cleanup_status = "failed"
                entra_cleanup_detail = del_res.error_detail or (
                    f"Microsoft Graph guest deletion failed ({del_res.error_code})."
                )

        invitations_deleted = len(inv_rows)
        memberships_deleted = len(memberships)
        target_email = user.email or ""
        target_name = user.display_name
        previous_status = user.account_status

        for inv in inv_rows:
            self.repository.session.delete(inv)
        for m in memberships:
            self.repository.session.delete(m)
        for ur in self.repository.session.execute(
            select(UserRole).where(UserRole.user_id == user_id)
        ).scalars():
            self.repository.session.delete(ur)
        self.repository.session.flush()
        self.repository.session.delete(user)

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PendingAccountDeleted",
            entity_name="UserAccount",
            entity_id=str(user_id),
            summary=(
                f"Deleted orphaned pending user account '{target_email or target_name}' "
                f"(previous_status={previous_status}, doctor_deleted={doctor_deleted}, "
                f"memberships_deleted={memberships_deleted}, "
                f"invitations_deleted={invitations_deleted}, entra={entra_cleanup_status}). "
                f"Outcome: deleted. Reason: {payload.reason}."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        return PlatformPendingAccountDeleteResponse(
            deleted=True,
            user_id=user_id,
            user_deleted=True,
            doctor_deleted=doctor_deleted,
            invitations_deleted=invitations_deleted,
            memberships_deleted=memberships_deleted,
            entra_cleanup_status=entra_cleanup_status,
            entra_cleanup_detail=entra_cleanup_detail,
            entra_http_status=entra_http_status,
        )

    def restore_user(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        payload: PlatformUserRestoreRequest,
        correlation_id: str | None,
    ) -> PlatformUserSummary:
        """Restore a deprovisioned/suspended user reusing existing immutable Entra OID."""
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise DomainValidationError(
                "Cannot restore an unlinked pending user before Microsoft Entra OID verification."
            )
        if user.account_status not in (
            AccountStatus.DEPROVISIONED.value,
            AccountStatus.SUSPENDED.value,
            AccountStatus.DISABLED.value,
        ):
            raise DomainValidationError(
                f"User account is already '{user.account_status}' and does not require restoration."
            )

        active_role_ids = set(
            self.repository.session.execute(
                select(UserRole.role_id).where(
                    UserRole.user_id == user_id,
                    UserRole.is_active == True,  # noqa: E712
                )
            ).scalars()
        )
        restored_memberships: list[tuple[HospitalMembership, Hospital, Role]] = []
        for mid in payload.membership_ids:
            row = self.repository.session.execute(
                select(HospitalMembership, Hospital, Role)
                .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.membership_id == mid,
                    HospitalMembership.user_id == user_id,
                )
            ).one_or_none()
            if row is None:
                raise DomainValidationError(
                    f"HospitalMembership {mid} does not belong to user {user_id}."
                )
            membership, hospital, role = row
            if hospital.hospital_status != HospitalStatus.ACTIVE.value:
                raise DomainValidationError(
                    f"Cannot restore membership at hospital '{hospital.hospital_code}' because "
                    f"the hospital status is '{hospital.hospital_status}'."
                )
            if role.role_name == RoleName.SUPER_ADMIN.value:
                raise AuthorizationError(
                    "SuperAdmin privileges cannot be restored through hospital membership restore."
                )
            if role.role_id not in active_role_ids:
                raise DomainValidationError(
                    f"Cannot restore membership {mid} because role '{role.role_name}' has been "
                    "revoked for this user."
                )
            restored_memberships.append((membership, hospital, role))

        user.account_status = AccountStatus.ACTIVE.value
        restored_labels: list[str] = []
        for membership, hospital, role in restored_memberships:
            membership.is_active = True
            restored_labels.append(f"{hospital.hospital_code}:{role.role_name}")
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type="HospitalMembershipRestored",
                entity_name="HospitalMembership",
                entity_id=str(membership.membership_id),
                summary=(
                    f"Restored {role.role_name} membership #{membership.membership_id} for "
                    f"'{user.email or user.display_name}' at '{hospital.hospital_code}'. "
                    f"Reason: {payload.reason}."
                ),
                correlation_id=correlation_id,
                hospital_id=hospital.hospital_id,
            )

        restored_note = (
            f" Explicitly restored memberships: {', '.join(restored_labels)}."
            if restored_labels
            else " No hospital memberships were automatically restored."
        )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformUserRestored",
            entity_name="UserAccount",
            entity_id=str(user_id),
            summary=(
                f"Restored account '{user.email or user.display_name}' (reusing immutable Entra "
                f"OID).{restored_note} Reason: {payload.reason}."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(user)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=True,
            is_active=True,
            roles=roles,
            created_at=user.created_at,
        )

    def link_user_identity(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        payload: PlatformLinkAdminIdentityRequest,
        correlation_id: str | None,
    ) -> PlatformUserSummary:
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        pending_admin_inv = self.repository.session.execute(
            select(HospitalAdminInvitation.invitation_id)
            .where(
                HospitalAdminInvitation.user_id == user_id,
                HospitalAdminInvitation.invitation_status.in_(["Pending", "Failed", "Expired"]),
            )
            .order_by(HospitalAdminInvitation.invitation_id.desc())
            .limit(1)
        ).scalar_one_or_none()
        if pending_admin_inv is not None or (
            RoleName.HOSPITAL_ADMIN.value in roles
            and user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
        ):
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type="HospitalAdminManualLinkBlocked",
                entity_name="UserAccount",
                entity_id=str(user_id),
                summary=(
                    f"Blocked manual Entra OID linking for HospitalAdmin invitee '{user.email}'. "
                    "Verified Entra B2B redemption is required."
                ),
                correlation_id=correlation_id,
                hospital_id=None,
            )
            self.repository.commit()
            raise AuthorizationError(
                "Manual Entra Object ID linking is disabled for HospitalAdmin invitations. "
                "The invitee must redeem their Microsoft Entra B2B invitation and verify via "
                "Entra ID sign-in."
            )
        if user.email:
            email_val = user.email
            provider_val = user.identity_provider
            self.repository.session.rollback()
            acquire_identity_write_lock(
                self.repository.session,
                identity_provider=provider_val,
                email=email_val,
            )
            user, roles = self.repository.get_user_with_roles(user_id)
        dup = self.repository.session.execute(
            select(UserAccount.user_id).where(
                UserAccount.identity_provider == user.identity_provider,
                UserAccount.external_subject_id == payload.external_subject_id,
                UserAccount.user_id != user_id,
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError(
                "This external identity identifier is already linked to another user account."
            )
        user.external_subject_id = payload.external_subject_id
        if user.account_status == AccountStatus.PENDING.value:
            user.account_status = AccountStatus.ACTIVE.value
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformUserIdentityLinked",
            entity_name="UserAccount",
            entity_id=str(user_id),
            summary=(
                f"Linked immutable {user.identity_provider} subject ID "
                f"'{payload.external_subject_id}' to '{user.email or user.display_name}'."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(user)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=True,
            is_active=user.account_status == AccountStatus.ACTIVE.value,
            roles=roles,
            created_at=user.created_at,
        )

    def assign_user_role(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        role_name: str,
        correlation_id: str | None,
    ) -> PlatformUserSummary:
        _require_super_admin(principal)
        if user_id == principal.user_id:
            raise AuthorizationError("Administrators cannot modify or escalate their own roles.")
        user, existing_roles = self.repository.get_user_with_roles(user_id)

        if role_name == RoleName.SUPER_ADMIN.value:
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type="PlatformSuperAdminEscalationBlocked",
                entity_name="UserRole",
                entity_id=str(user_id),
                summary=(
                    f"Blocked attempt to assign SuperAdmin to '{user.email or user.display_name}' "
                    "through ordinary role management."
                ),
                correlation_id=correlation_id,
                hospital_id=None,
            )
            self.repository.commit()
            raise AuthorizationError(
                "SuperAdmin cannot be assigned through ordinary role management. "
                "SuperAdmin provisioning requires the dedicated privileged Entra OID bootstrap "
                "workflow."
            )

        if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise DomainValidationError(
                "Cannot assign roles before the user's Microsoft Entra identity is verified "
                "and linked."
            )

        if (
            role_name == RoleName.HOSPITAL_ADMIN.value
            and RoleName.SUPER_ADMIN.value in existing_roles
        ):
            raise DomainValidationError(
                "SuperAdmin accounts cannot be granted HospitalAdmin through ordinary role "
                "management."
            )

        if role_name == RoleName.PATIENT.value:
            if user.identity_provider != IdentityProvider.ENTRA_EXTERNAL_ID.value:
                raise DomainValidationError(
                    "Patient role requires an EntraExternalID (CIAM) account."
                )
        else:
            if user.identity_provider != IdentityProvider.ENTRA_ID.value:
                raise DomainValidationError(
                    f"{role_name} role requires a Microsoft EntraID workforce account."
                )

        role = self.repository.session.execute(
            select(Role).where(Role.role_name == role_name)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError(f"Canonical role '{role_name}' was not found.")

        existing_link = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if existing_link is None:
            self.repository.session.add(
                UserRole(user_id=user_id, role_id=role.role_id, is_active=True)
            )
        elif existing_link.is_active:
            raise ConflictError(f"User already holds the active '{role_name}' role.")
        else:
            existing_link.is_active = True

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformUserRoleAssigned",
            entity_name="UserRole",
            entity_id=str(user_id),
            summary=(
                f"Assigned role '{role_name}' to user '{user.email or user.display_name}' "
                f"(user_id={user_id})."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        user, updated_roles = self.repository.get_user_with_roles(user_id)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=user.account_status == AccountStatus.ACTIVE.value,
            roles=updated_roles,
            created_at=user.created_at,
        )

    def revoke_user_role(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        role_name: str,
        correlation_id: str | None,
    ) -> PlatformUserSummary:
        _require_super_admin(principal)
        if user_id == principal.user_id:
            raise AuthorizationError("Administrators cannot modify their own roles.")
        user, existing_roles = self.repository.get_user_with_roles(user_id)
        if role_name == RoleName.SUPER_ADMIN.value:
            remaining = self.repository.count_other_active_super_admins(user_id)
            if remaining < 1:
                raise DomainValidationError(
                    "Cannot revoke SuperAdmin from the last active platform administrator "
                    "without an approved recovery administrator."
                )

        role = self.repository.session.execute(
            select(Role).where(Role.role_name == role_name)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError(f"Canonical role '{role_name}' was not found.")

        link = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user_id,
                UserRole.role_id == role.role_id,
                UserRole.is_active == True,  # noqa: E712
            )
        ).scalar_one_or_none()
        if link is None or role_name not in existing_roles:
            raise NotFoundError(f"User does not hold an active '{role_name}' role.")
        link.is_active = False

        # Deactivate scoped memberships for the revoked hospital role so permissions stay consistent
        if role_name in (RoleName.HOSPITAL_ADMIN.value, RoleName.DOCTOR.value):
            scoped = list(
                self.repository.session.execute(
                    select(HospitalMembership).where(
                        HospitalMembership.user_id == user_id,
                        HospitalMembership.role_id == role.role_id,
                        HospitalMembership.is_active == True,  # noqa: E712
                    )
                ).scalars()
            )
            for membership in scoped:
                membership.is_active = False

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformUserRoleRevoked",
            entity_name="UserRole",
            entity_id=str(user_id),
            summary=(
                f"Revoked role '{role_name}' from user '{user.email or user.display_name}' "
                f"(user_id={user_id})."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        user, updated_roles = self.repository.get_user_with_roles(user_id)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            external_subject_id=user.external_subject_id,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=user.account_status == AccountStatus.ACTIVE.value,
            roles=updated_roles,
            created_at=user.created_at,
        )

    def list_hospital_admins(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        search: str | None = None,
        account_status: str | None = None,
        invitation_status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformHospitalAdminListResponse:
        _require_super_admin(principal)
        items, total = self.repository.list_hospital_admin_memberships(
            hospital_id=hospital_id,
            search=search,
            account_status=account_status,
            invitation_status=invitation_status,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformHospitalAdminListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def assign_hospital_admin(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformAssignHospitalAdminRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        hospital = self.repository.get_hospital(payload.hospital_id)
        user = self.repository.session.execute(
            select(UserAccount).where(UserAccount.user_id == payload.user_id)
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError(f"UserAccount {payload.user_id} was not found.")
        if user.identity_provider != IdentityProvider.ENTRA_ID.value:
            raise DomainValidationError(
                "HospitalAdmin memberships require an EntraID workforce account."
            )
        if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise DomainValidationError(
                "Cannot assign an active HospitalAdmin membership to an unverified identity."
            )
        _, existing_roles = self.repository.get_user_with_roles(user.user_id)
        if RoleName.SUPER_ADMIN.value in existing_roles:
            raise DomainValidationError(
                "SuperAdmin accounts cannot be granted HospitalAdmin memberships."
            )

        role = self.repository.session.execute(
            select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError("HospitalAdmin role record was not found.")

        existing_user_role = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if existing_user_role is None:
            self.repository.session.add(
                UserRole(
                    user_id=user.user_id,
                    role_id=role.role_id,
                    is_active=True,
                )
            )
        elif not existing_user_role.is_active:
            existing_user_role.is_active = True

        existing_membership = self.repository.session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hospital.hospital_id,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        if existing_membership is not None:
            raise ConflictError(
                "This user already has a HospitalAdmin membership for the hospital."
            )

        membership = HospitalMembership(
            hospital_id=hospital.hospital_id,
            user_id=user.user_id,
            role_id=role.role_id,
            is_active=True,
        )
        self.repository.session.add(membership)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminMembershipAssigned",
            entity_name="HospitalMembership",
            entity_id=str(membership.membership_id),
            summary=(
                f"Assigned HospitalAdmin '{user.email}' to hospital '{hospital.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        return _build_admin_membership_item(membership, hospital, user, None)

    def invite_hospital_admin(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformHospitalAdminInviteRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminInviteResponse:
        _require_super_admin(principal)
        with _get_invite_email_lock(payload.work_email):
            return self._invite_hospital_admin_locked(principal, payload, correlation_id)

    def _invite_hospital_admin_locked(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformHospitalAdminInviteRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminInviteResponse:
        # Release any prior read transaction and acquire a cross-worker DB lock before
        # reading/creating UserAccount, HospitalMembership, or HospitalAdminInvitation.
        self.repository.session.rollback()
        acquire_identity_write_lock(
            self.repository.session,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            email=payload.work_email,
        )

        hospital = self.repository.get_hospital(payload.hospital_id)
        if hospital.hospital_status != "Active":
            raise DomainValidationError(
                "Cannot invite a HospitalAdmin to an inactive hospital."
            )
        role = self.repository.session.execute(
            select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError("HospitalAdmin role record was not found.")

        existing_user = self.repository.session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.email) == payload.work_email,
            )
        ).scalar_one_or_none()

        if existing_user is None:
            user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=f"{PENDING_INVITE_PREFIX}{uuid.uuid4()}",
                email=payload.work_email,
                display_name=payload.full_name,
                account_status=AccountStatus.PENDING.value,
            )
            self.repository.session.add(user)
            self.repository.session.flush()
            linked = False
        else:
            user = existing_user
            _, existing_roles = self.repository.get_user_with_roles(user.user_id)
            if RoleName.SUPER_ADMIN.value in existing_roles:
                raise DomainValidationError(
                    "SuperAdmin accounts cannot be invited as HospitalAdmin. Keep platform "
                    "governance and hospital operations accounts separate."
                )
            if user.account_status == AccountStatus.DEPROVISIONED.value:
                raise DomainValidationError(
                    "This user account is deprovisioned. Use Restore Account to reactivate the "
                    "existing identity and explicitly select eligible hospital memberships.",
                    error_code="HOSPITAL_ADMIN_ACCOUNT_DEPROVISIONED",
                )
            if user.account_status in (
                AccountStatus.SUSPENDED.value,
                AccountStatus.DISABLED.value,
            ):
                raise DomainValidationError(
                    "This user account is suspended. Complete Reactivate Account before "
                    "granting or restoring hospital access.",
                    error_code="HOSPITAL_ADMIN_ACCOUNT_SUSPENDED",
                )
            linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)

        existing_user_role = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if existing_user_role is None:
            self.repository.session.add(
                UserRole(
                    user_id=user.user_id,
                    role_id=role.role_id,
                    is_active=True,
                )
            )
        elif not existing_user_role.is_active:
            existing_user_role.is_active = True

        existing_membership = self.repository.session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hospital.hospital_id,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        reusing_membership = False
        if existing_membership is not None:
            if linked:
                if existing_membership.is_active:
                    raise ConflictError(
                        "An active HospitalAdmin membership already exists for this user "
                        "and hospital.",
                        error_code="HOSPITAL_ADMIN_ALREADY_ACTIVE",
                    )
                raise ConflictError(
                    "An inactive HospitalAdmin membership already exists for this verified "
                    "Microsoft Entra identity at this hospital. Use Activate / Restore Membership "
                    "instead of creating a duplicate invitation.",
                    error_code="HOSPITAL_ADMIN_MEMBERSHIP_INACTIVE",
                )
            latest_existing_inv = select_current_hospital_admin_invitation(
                self.repository.session,
                membership_id=existing_membership.membership_id,
            )
            latest_rec_status = _derive_invitation_record_status(latest_existing_inv)
            if latest_rec_status in ("Revoked", "Expired"):
                # Case D2: Preserve revoked/expired invitation history & append a new invitation
                membership = existing_membership
                reusing_membership = True
            elif latest_rec_status == "Failed":
                raise ConflictError(
                    "A previous HospitalAdmin invitation for this user and hospital failed "
                    "delivery. Use Resend Invitation instead.",
                    error_code="HOSPITAL_ADMIN_INVITATION_DELIVERY_FAILED",
                )
            else:
                raise ConflictError(
                    "A HospitalAdmin membership or pending invitation already exists for this "
                    "user and hospital. Use Resend Invitation instead.",
                    error_code="HOSPITAL_ADMIN_INVITATION_ALREADY_PENDING",
                )

        membership_active = bool(linked and user.account_status == AccountStatus.ACTIVE.value)
        if not reusing_membership:
            membership = HospitalMembership(
                hospital_id=hospital.hospital_id,
                user_id=user.user_id,
                role_id=role.role_id,
                is_active=membership_active,
            )
            self.repository.session.add(membership)
            self.repository.session.flush()

        settings = get_settings()
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=settings.invitation_expiry_days)
        redirect_url = settings.mediconnect_invitation_redirect_url.strip()

        graph_http_status: int | None = None

        if membership_active:
            inv_record = HospitalAdminInvitation(
                hospital_id=hospital.hospital_id,
                membership_id=membership.membership_id,
                user_id=user.user_id,
                invited_email=payload.work_email,
                display_name=payload.full_name,
                invitation_status="Accepted",
                delivery_status="membership_active",
                delivery_detail="Existing verified Microsoft Entra identity activated.",
                invited_user_entra_oid=user.external_subject_id,
                redirect_url=redirect_url,
                send_count=0,
                expires_at=expires_at,
                redeemed_at=now,
                invited_by_user_id=principal.user_id,
            )
            delivery_note = (
                "Existing verified Microsoft Entra ID account linked and HospitalAdmin "
                "membership activated."
            )
            self.repository.session.add(inv_record)
            self.repository.session.flush()
        elif payload.auth_method == "local_password_google":
            activation_expires_at = now + timedelta(
                minutes=settings.doctor_activation_token_ttl_minutes
            )
            activation_base_url = f"{settings.resolved_admin_portal_base_url}/activate-admin"
            raw_token = generate_secure_token()
            token_hash = hash_action_token(raw_token)
            hospital_id = hospital.hospital_id
            hospital_name = hospital.hospital_name
            hospital_code = hospital.hospital_code
            membership_id = membership.membership_id

            inv_record = HospitalAdminInvitation(
                hospital_id=hospital_id,
                membership_id=membership_id,
                user_id=user.user_id,
                invited_email=payload.work_email,
                display_name=payload.full_name,
                invitation_status="Pending",
                delivery_status="local_activation_pending",
                delivery_detail="Preparing HospitalAdmin SMTP activation email.",
                redirect_url=activation_base_url,
                send_count=0,
                expires_at=activation_expires_at,
                invited_by_user_id=principal.user_id,
            )
            self.repository.session.add(inv_record)
            self.repository.session.flush()
            reserved_inv_id = inv_record.invitation_id

            self.repository.session.add(
                AuthActionToken(
                    user_id=user.user_id,
                    hospital_id=hospital_id,
                    membership_id=membership_id,
                    invitation_id=reserved_inv_id,
                    token_type="HospitalAdminActivation",  # noqa: S106
                    token_hash=token_hash,
                    target_email=payload.work_email,
                    status="Pending",
                    expires_at=activation_expires_at,
                    created_by_user_id=principal.user_id,
                )
            )
            self.repository.commit()

            activation_url = f"{activation_base_url}?token={raw_token}"
            _rendered, send_res = self.email_service.send_template_email(
                template_key="hospital_admin_local_activation",
                recipient_email=payload.work_email,
                recipient_name=payload.full_name,
                context={
                    "recipient_name": payload.full_name,
                    "recipient_email": payload.work_email,
                    "hospital_name": hospital_name,
                    "hospital_code": hospital_code,
                    "role_name": "HospitalAdmin",
                    "inviter_name": principal.display_name or settings.email_from_name,
                    "cta_url": activation_url,
                    "expires_at": activation_expires_at,
                    "portal_base_url": settings.resolved_admin_portal_base_url,
                },
                idempotency_key=f"ha-act-{reserved_inv_id}-{int(now.timestamp())}",
            )

            inv_record = self.repository.session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invitation_id == reserved_inv_id
                )
            ).scalar_one()
            membership = self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.membership_id == membership_id
                )
            ).scalar_one()
            hospital = self.repository.get_hospital(hospital_id)
            user = self.repository.session.execute(
                select(UserAccount).where(UserAccount.user_id == inv_record.user_id)
            ).scalar_one()

            if send_res.accepted:
                inv_record.invitation_status = "Pending"
                inv_record.delivery_status = "local_activation_sent"
                inv_record.email_delivery_status = "sent"
                inv_record.send_count = 1
                inv_record.last_sent_at = now
                delivery_note = (
                    f"Activation email sent via {send_res.provider} to {payload.work_email}. "
                    "Account will activate once the recipient sets their password."
                )
            elif send_res.status == "not_configured":
                inv_record.invitation_status = "Pending"
                inv_record.delivery_status = "not_configured"
                inv_record.email_delivery_status = "not_configured"
                delivery_note = (
                    "Invitation recorded locally only. SMTP email delivery is not configured "
                    "in this environment; no email was sent."
                )
            else:
                inv_record.invitation_status = "Failed"
                inv_record.delivery_status = "delivery_failed"
                inv_record.email_delivery_status = "email_failed"
                delivery_note = send_res.error_detail or "SMTP activation email delivery failed."

            inv_record.email_provider = send_res.provider
            inv_record.email_provider_message_id = send_res.message_id
            inv_record.email_delivery_detail = (send_res.error_detail or delivery_note)[:500]
            inv_record.delivery_detail = delivery_note[:500]
            inv_record.email_last_attempt_at = now
            inv_record.updated_at = now
            self.repository.session.flush()
        else:
            # Commit atomic DB reservation BEFORE calling Microsoft Graph so concurrent workers
            # see the pending membership/invitation and never issue duplicate Graph calls.
            lease_token = uuid.uuid4().hex
            hospital_id = hospital.hospital_id
            hospital_name = hospital.hospital_name
            hospital_code = hospital.hospital_code
            membership_id = membership.membership_id
            inv_record = HospitalAdminInvitation(
                hospital_id=hospital_id,
                membership_id=membership_id,
                user_id=user.user_id,
                invited_email=payload.work_email,
                display_name=payload.full_name,
                invitation_status="Pending",
                delivery_status="not_configured",
                delivery_detail=make_dispatch_lock_detail(lease_token),
                redirect_url=redirect_url,
                send_count=0,
                expires_at=expires_at,
                invited_by_user_id=principal.user_id,
            )
            self.repository.session.add(inv_record)
            self.repository.commit()
            reserved_inv_id = inv_record.invitation_id

            try:
                graph_res: GraphInvitationResult = dispatch_graph_invitation_with_circuit_breaker(
                    self.repository.session,
                    provider=self.invitation_provider,
                    request=GraphInvitationRequest(
                        invited_email=payload.work_email,
                        display_name=payload.full_name,
                        hospital_name=hospital_name,
                        hospital_code=hospital_code,
                        redirect_url=redirect_url,
                        from_name=settings.email_from_name,
                        expires_at=expires_at,
                    ),
                    settings=settings,
                )
            except Exception:
                release_invitation_dispatch_slot_if_unfinalized(
                    self.repository.session,
                    invitation_id=reserved_inv_id,
                    lease_token=lease_token,
                )
                raise

            graph_http_status = graph_res.http_status
            if graph_res.outcome == "already_redeemed":
                inv_db_status = "Pending"
                deliv_status = "invitation_redeemed"
                delivery_note = (
                    "Microsoft Entra guest invitation already redeemed. Waiting for the invitee "
                    "to sign in to MediConnect with MFA to verify their immutable Entra OID "
                    "and activate HospitalAdmin membership."
                )
            elif graph_res.outcome == "invitation_created":
                inv_db_status = "Pending"
                deliv_status = "invitation_created"
                if graph_res.delivery_mode == "branded_html_email":
                    delivery_note = (
                        "Branded HTML invitation email submitted alongside Microsoft Graph B2B "
                        "redemption link (provider acceptance does not guarantee recipient inbox "
                        "delivery). Membership will activate after the invitee redeems the "
                        "invitation and completes Entra MFA verification."
                    )
                else:
                    delivery_note = (
                        "Microsoft Graph B2B invitation submitted (native Microsoft invitation "
                        "email with MediConnect plain-text message; Graph acceptance does not "
                        "guarantee recipient inbox delivery). Membership will activate after the "
                        "invitee redeems the invitation and completes Entra MFA verification."
                    )
            elif graph_res.outcome == "email_delivery_failed":
                inv_db_status = "Pending"
                deliv_status = "delivery_failed"
                delivery_note = (
                    "Invitation created — email delivery failed. Microsoft Entra created the "
                    "B2B invitation, but the branded HTML email could not be sent. Use Resend "
                    "Branded Email after configuring your email provider (without creating a "
                    "duplicate Entra invitation)."
                )
            elif graph_res.outcome == "not_configured":
                inv_db_status = "Pending"
                deliv_status = "not_configured"
                delivery_note = (
                    "Invitation recorded locally only. Microsoft Graph email delivery is not "
                    "configured in this environment; no email was submitted."
                )
            else:
                inv_db_status = "Failed"
                deliv_status = "delivery_failed"
                delivery_note = graph_res.error_detail or (
                    "Microsoft Graph invitation submission failed."
                )

            sent_ok = deliv_status in ("invitation_created", "invitation_redeemed")
            inv_record = self.repository.session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invitation_id == reserved_inv_id
                )
            ).scalar_one()
            membership = self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.membership_id == membership_id
                )
            ).scalar_one()
            hospital = self.repository.get_hospital(hospital_id)
            user = self.repository.session.execute(
                select(UserAccount).where(UserAccount.user_id == inv_record.user_id)
            ).scalar_one()

            inv_record.invitation_status = inv_db_status
            inv_record.delivery_status = deliv_status
            inv_record.delivery_detail = (graph_res.error_detail or delivery_note)[:500]
            inv_record.graph_invitation_id = graph_res.graph_invitation_id
            inv_record.graph_request_id = graph_res.graph_request_id
            inv_record.graph_correlation_id = graph_res.graph_correlation_id
            inv_record.graph_error_code = graph_res.graph_error_code or graph_res.error_code
            inv_record.invite_redeem_url_protected = _protect_redeem_url(
                graph_res.invite_redeem_url
            )
            inv_record.email_delivery_status = graph_res.email_delivery_status or (
                "not_configured" if deliv_status == "not_configured" else "not_sent"
            )
            inv_record.email_provider = graph_res.email_provider
            inv_record.email_provider_message_id = graph_res.email_provider_message_id
            inv_record.email_delivery_detail = (
                graph_res.email_delivery_detail[:500]
                if graph_res.email_delivery_detail
                else None
            )
            inv_record.email_last_attempt_at = (
                now
                if graph_res.email_delivery_status in ("sent", "accepted", "email_failed")
                else None
            )
            inv_record.invited_user_entra_oid = graph_res.invited_user_oid
            inv_record.send_count = 1 if (sent_ok or bool(graph_res.graph_invitation_id)) else 0
            inv_record.last_sent_at = (
                now if (sent_ok or bool(graph_res.graph_invitation_id)) else None
            )
            inv_record.updated_at = now
            self.repository.session.flush()

        item = _build_admin_membership_item(membership, hospital, user, inv_record)
        http_suffix = f", graph_http={graph_http_status}" if graph_http_status is not None else ""
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=(
                "HospitalAdminMembershipAssigned"
                if membership_active
                else (
                    "HospitalAdminInvitationDeliveryFailed"
                    if inv_record.invitation_status == "Failed"
                    else "HospitalAdminInvitationCreated"
                )
            ),
            entity_name="HospitalMembership",
            entity_id=str(membership.membership_id),
            summary=(
                f"HospitalAdmin invitation for '{payload.work_email}' at "
                f"'{hospital.hospital_code}' (stage={item.lifecycle_stage}, "
                f"delivery={item.delivery_status}{http_suffix})."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        return PlatformHospitalAdminInviteResponse(
            membership=item,
            invitation_status=item.invitation_status,
            lifecycle_stage=item.lifecycle_stage,
            email_delivery_status=item.delivery_status,
            email_delivery_note=delivery_note,
            graph_http_status=graph_http_status,
        )

    def link_hospital_admin_identity(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        payload: PlatformLinkAdminIdentityRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name != RoleName.SUPER_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        _membership, hospital, user, _role = row
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminManualLinkBlocked",
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"Blocked manual Entra OID linking attempt for '{user.email}' at "
                f"'{hospital.hospital_code}'. Automatic Entra redemption verification is required."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        raise AuthorizationError(
            "Manual Entra Object ID linking is disabled for HospitalAdmin invitations. "
            "Identity linking occurs automatically after the invitee redeems the Microsoft Entra "
            "B2B invitation and authenticates with MFA."
        )

    def resend_hospital_admin_invitation(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminInviteResponse:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name != RoleName.SUPER_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, role = row
        latest_inv = select_current_hospital_admin_invitation(
            self.repository.session,
            membership_id=membership_id,
        )
        latest_status = _derive_invitation_record_status(latest_inv)
        if latest_status == "Accepted" or (
            latest_inv is not None and latest_inv.redeemed_at is not None
        ):
            raise ConflictError("This HospitalAdmin invitation has already been redeemed.")
        if latest_status == "Revoked":
            raise DomainValidationError(
                "Cannot resend a revoked invitation. Create a new invitation instead."
            )
        if latest_status == "Expired":
            raise DomainValidationError(
                "This invitation has expired. Use Create New Invitation to issue a fresh "
                "invitation while preserving history."
            )
        if not user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise ConflictError(
                "This user already has a verified Microsoft Entra identity. Use Activate / "
                "Restore Membership instead of resending an invitation."
            )
        if user.account_status in (
            AccountStatus.SUSPENDED.value,
            AccountStatus.DISABLED.value,
            AccountStatus.DEPROVISIONED.value,
        ):
            raise DomainValidationError(
                f"Cannot resend invitation while account status is '{user.account_status}'."
            )

        settings = get_settings()
        now = datetime.now(UTC)

        # Safe resend rate-limiting & max-send protection (immediate retry allowed after failure)
        if latest_inv is not None:
            if int(latest_inv.send_count or 0) >= settings.invitation_max_send_count:
                raise DomainValidationError(
                    f"Maximum invitation resend limit ({settings.invitation_max_send_count}) "
                    "reached for this invitation. Revoke and issue a fresh invitation if needed."
                )
            if (
                latest_inv.delivery_status
                in ("invitation_created", "invitation_redeemed", "local_activation_sent")
                and latest_inv.last_sent_at is not None
                and settings.invitation_resend_cooldown_seconds > 0
            ):
                last_sent = (
                    latest_inv.last_sent_at.replace(tzinfo=UTC)
                    if latest_inv.last_sent_at.tzinfo is None
                    else latest_inv.last_sent_at
                )
                elapsed = (now - last_sent).total_seconds()
                if elapsed < settings.invitation_resend_cooldown_seconds:
                    wait_sec = max(1, int(settings.invitation_resend_cooldown_seconds - elapsed))
                    raise DomainValidationError(
                        f"Please wait {wait_sec}s before resending this invitation to prevent "
                        "duplicate Microsoft Entra invitation emails."
                    )

        invited_email = user.email or ""
        display_name = user.display_name
        hospital_name = hospital.hospital_name
        hospital_code = hospital.hospital_code
        hospital_id = hospital.hospital_id
        user_id = user.user_id
        role_name = role.role_name
        expires_at = now + timedelta(days=settings.invitation_expiry_days)
        redirect_url = settings.mediconnect_invitation_redirect_url.strip()

        is_local_invite = latest_inv is not None and (
            latest_inv.delivery_status in ("local_activation_sent", "local_activation_pending")
            or (latest_inv.redirect_url or "").endswith("/activate-admin")
        )
        if is_local_invite and latest_inv is not None:
            with acquire_invitation_resend_slot(membership_id):
                activation_expires_at = now + timedelta(
                    minutes=settings.doctor_activation_token_ttl_minutes
                )
                activation_base_url = f"{settings.resolved_admin_portal_base_url}/activate-admin"
                prior_tokens = self.repository.session.execute(
                    select(AuthActionToken).where(
                        AuthActionToken.membership_id == membership_id,
                        AuthActionToken.token_type == "HospitalAdminActivation",  # noqa: S105
                        AuthActionToken.status == "Pending",
                    )
                ).scalars().all()
                for tok in prior_tokens:
                    tok.status = "Revoked"
                    tok.revoked_at = now

                raw_token = generate_secure_token()
                self.repository.session.add(
                    AuthActionToken(
                        user_id=user_id,
                        hospital_id=hospital_id,
                        membership_id=membership_id,
                        invitation_id=latest_inv.invitation_id,
                        token_type="HospitalAdminActivation",  # noqa: S106
                        token_hash=hash_action_token(raw_token),
                        target_email=invited_email,
                        status="Pending",
                        expires_at=activation_expires_at,
                        created_by_user_id=principal.user_id,
                    )
                )
                latest_inv.expires_at = activation_expires_at
                latest_inv.updated_at = now
                self.repository.commit()

                activation_url = f"{activation_base_url}?token={raw_token}"
                _rendered, send_res = self.email_service.send_template_email(
                    template_key="hospital_admin_local_activation",
                    recipient_email=invited_email,
                    recipient_name=display_name,
                    context={
                        "recipient_name": display_name,
                        "recipient_email": invited_email,
                        "hospital_name": hospital_name,
                        "hospital_code": hospital_code,
                        "role_name": role_name,
                        "inviter_name": principal.display_name or settings.email_from_name,
                        "cta_url": activation_url,
                        "expires_at": activation_expires_at,
                        "portal_base_url": settings.resolved_admin_portal_base_url,
                    },
                    idempotency_key=(
                        f"ha-resend-{latest_inv.invitation_id}-{int(now.timestamp())}"
                    ),
                )

                inv_record = self.repository.session.execute(
                    select(HospitalAdminInvitation).where(
                        HospitalAdminInvitation.invitation_id == latest_inv.invitation_id
                    )
                ).scalar_one()
                membership = self.repository.session.execute(
                    select(HospitalMembership).where(
                        HospitalMembership.membership_id == membership_id
                    )
                ).scalar_one()
                hospital = self.repository.get_hospital(hospital_id)
                user = self.repository.session.execute(
                    select(UserAccount).where(UserAccount.user_id == user_id)
                ).scalar_one()

                if send_res.accepted:
                    inv_record.invitation_status = "Pending"
                    inv_record.delivery_status = "local_activation_sent"
                    inv_record.email_delivery_status = "sent"
                    inv_record.send_count = int(inv_record.send_count or 0) + 1
                    inv_record.last_sent_at = now
                    delivery_note = (
                        f"Activation email resent via {send_res.provider} to {invited_email}."
                    )
                elif send_res.status == "not_configured":
                    inv_record.invitation_status = "Pending"
                    inv_record.delivery_status = "not_configured"
                    inv_record.email_delivery_status = "not_configured"
                    delivery_note = (
                        "SMTP email delivery is not configured; no activation email was sent."
                    )
                else:
                    inv_record.invitation_status = "Failed"
                    inv_record.delivery_status = "delivery_failed"
                    inv_record.email_delivery_status = "email_failed"
                    delivery_note = send_res.error_detail or "SMTP activation resend failed."

                inv_record.email_provider = send_res.provider
                inv_record.email_provider_message_id = send_res.message_id
                inv_record.email_delivery_detail = (send_res.error_detail or delivery_note)[:500]
                inv_record.delivery_detail = delivery_note[:500]
                inv_record.email_last_attempt_at = now
                inv_record.updated_at = now
                self.repository.session.flush()

                item = _build_admin_membership_item(membership, hospital, user, inv_record)
                self.repository.add_audit(
                    actor_user_id=principal.user_id,
                    event_type=(
                        "HospitalAdminInvitationResendFailed"
                        if inv_record.invitation_status == "Failed"
                        else "HospitalAdminInvitationResent"
                    ),
                    entity_name="HospitalMembership",
                    entity_id=str(membership.membership_id),
                    summary=(
                        f"Resent HospitalAdmin activation email for '{invited_email}' at "
                        f"'{hospital.hospital_code}' (delivery={item.delivery_status})."
                    ),
                    correlation_id=correlation_id,
                    hospital_id=hospital.hospital_id,
                )
                self.repository.commit()
                self.repository.session.refresh(membership)
                return PlatformHospitalAdminInviteResponse(
                    membership=item,
                    invitation_status=item.invitation_status,
                    lifecycle_stage=item.lifecycle_stage,
                    email_delivery_status=item.delivery_status,
                    email_delivery_note=delivery_note,
                    graph_http_status=None,
                )

        # Release any read transaction before claiming the DB-backed dispatch slot
        self.repository.session.rollback()

        with acquire_invitation_resend_slot(membership_id):
            reserved_inv_id: int | None = None
            lease_token: str | None = None
            if latest_inv is not None:
                reserved_inv_id = latest_inv.invitation_id
                lease_token = claim_invitation_dispatch_slot(
                    self.repository.session,
                    invitation_id=reserved_inv_id,
                )
            else:
                acquire_db_invitation_write_lock(
                    self.repository.session,
                    f"membership:{membership_id}",
                )
                recheck_inv = select_current_hospital_admin_invitation(
                    self.repository.session,
                    membership_id=membership_id,
                )
                if recheck_inv is not None:
                    reserved_inv_id = recheck_inv.invitation_id
                    lease_token = claim_invitation_dispatch_slot(
                        self.repository.session,
                        invitation_id=reserved_inv_id,
                    )
                else:
                    lease_token = uuid.uuid4().hex
                    placeholder = HospitalAdminInvitation(
                        hospital_id=hospital_id,
                        membership_id=membership_id,
                        user_id=user_id,
                        invited_email=invited_email,
                        display_name=display_name,
                        invitation_status="Pending",
                        delivery_status="not_configured",
                        delivery_detail=make_dispatch_lock_detail(lease_token),
                        redirect_url=redirect_url,
                        send_count=0,
                        expires_at=expires_at,
                        invited_by_user_id=principal.user_id,
                    )
                    self.repository.session.add(placeholder)
                    self.repository.commit()
                    reserved_inv_id = placeholder.invitation_id

            try:
                graph_res = dispatch_graph_invitation_with_circuit_breaker(
                    self.repository.session,
                    provider=self.invitation_provider,
                    request=GraphInvitationRequest(
                        invited_email=invited_email,
                        display_name=display_name,
                        hospital_name=hospital_name,
                        hospital_code=hospital_code,
                        redirect_url=redirect_url,
                        from_name=settings.email_from_name,
                        expires_at=expires_at,
                        role_label=role_name,
                    ),
                    settings=settings,
                )
            except Exception:
                if reserved_inv_id is not None and lease_token is not None:
                    release_invitation_dispatch_slot_if_unfinalized(
                        self.repository.session,
                        invitation_id=reserved_inv_id,
                        lease_token=lease_token,
                    )
                raise
            # Re-fetch locked state in a short write transaction
            row = self.repository.session.execute(
                select(HospitalMembership, Hospital, UserAccount, Role)
                .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.membership_id == membership_id,
                    Role.role_name != RoleName.SUPER_ADMIN.value,
                )
            ).one_or_none()
            if row is None:
                if reserved_inv_id is not None and lease_token is not None:
                    release_invitation_dispatch_slot_if_unfinalized(
                        self.repository.session,
                        invitation_id=reserved_inv_id,
                        lease_token=lease_token,
                    )
                raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
            membership, hospital, user, _role = row
            latest_inv = select_current_hospital_admin_invitation(
                self.repository.session,
                membership_id=membership_id,
                lock_for_update=True,
            )

            if graph_res.outcome == "already_redeemed":
                inv_db_status = "Pending"
                deliv_status = "invitation_redeemed"
                delivery_note = (
                    "Microsoft Entra guest invitation is already redeemed. Waiting for the "
                    "invitee to sign in to MediConnect with MFA to activate HospitalAdmin "
                    "membership."
                )
            elif graph_res.outcome == "invitation_created":
                inv_db_status = "Pending"
                deliv_status = "invitation_created"
                if graph_res.delivery_mode == "branded_html_email":
                    delivery_note = (
                        "Branded HTML invitation email resubmitted alongside Microsoft Graph B2B "
                        "redemption link (provider acceptance does not guarantee recipient inbox "
                        "delivery)."
                    )
                else:
                    delivery_note = (
                        "Microsoft Graph B2B invitation resubmitted (native Microsoft invitation "
                        "email with MediConnect plain-text message; Graph acceptance does not "
                        "guarantee recipient inbox delivery)."
                    )
            elif graph_res.outcome == "email_delivery_failed":
                inv_db_status = "Pending"
                deliv_status = "delivery_failed"
                delivery_note = (
                    "Invitation created — email delivery failed. Use Resend Branded Email "
                    "to retry sending the email without creating another Entra invitation."
                )
            elif graph_res.outcome == "not_configured":
                inv_db_status = "Pending"
                deliv_status = "not_configured"
                delivery_note = (
                    "Invitation resend audited locally only. Microsoft Graph email delivery is "
                    "not configured in this environment."
                )
            else:
                has_bound_graph_invite = bool(
                    (
                        latest_inv is not None
                        and latest_inv.invited_user_entra_oid
                        and latest_inv.graph_invitation_id
                    )
                    or (graph_res.invited_user_oid and graph_res.graph_invitation_id)
                )
                inv_db_status = "Pending" if has_bound_graph_invite else "Failed"
                deliv_status = "delivery_failed"
                delivery_note = graph_res.error_detail or "Microsoft Graph resend failed."

            sent_ok = deliv_status in ("invitation_created", "invitation_redeemed")
            if latest_inv is None:
                latest_inv = HospitalAdminInvitation(
                    hospital_id=hospital_id,
                    membership_id=membership.membership_id,
                    user_id=user_id,
                    invited_email=invited_email,
                    display_name=display_name,
                    invitation_status=inv_db_status,
                    delivery_status=deliv_status,
                    delivery_detail=(graph_res.error_detail or delivery_note)[:500],
                    graph_invitation_id=graph_res.graph_invitation_id,
                    graph_request_id=graph_res.graph_request_id,
                    graph_correlation_id=graph_res.graph_correlation_id,
                    graph_error_code=graph_res.graph_error_code or graph_res.error_code,
                    invite_redeem_url_protected=_protect_redeem_url(graph_res.invite_redeem_url),
                    email_delivery_status=graph_res.email_delivery_status,
                    email_provider=graph_res.email_provider,
                    email_provider_message_id=graph_res.email_provider_message_id,
                    email_delivery_detail=(
                        graph_res.email_delivery_detail[:500]
                        if graph_res.email_delivery_detail
                        else None
                    ),
                    email_last_attempt_at=(
                        now
                        if graph_res.email_delivery_status in ("sent", "accepted", "email_failed")
                        else None
                    ),
                    invited_user_entra_oid=graph_res.invited_user_oid,
                    redirect_url=redirect_url,
                    send_count=1 if (sent_ok or bool(graph_res.graph_invitation_id)) else 0,
                    last_sent_at=now if (sent_ok or bool(graph_res.graph_invitation_id)) else None,
                    expires_at=expires_at,
                    invited_by_user_id=principal.user_id,
                )
                self.repository.session.add(latest_inv)
            else:
                latest_inv.invitation_status = inv_db_status
                latest_inv.delivery_status = deliv_status
                latest_inv.delivery_detail = (graph_res.error_detail or delivery_note)[:500]
                latest_inv.redirect_url = redirect_url
                latest_inv.graph_request_id = graph_res.graph_request_id
                latest_inv.graph_correlation_id = graph_res.graph_correlation_id
                latest_inv.graph_error_code = graph_res.graph_error_code or graph_res.error_code
                if graph_res.graph_invitation_id:
                    latest_inv.graph_invitation_id = graph_res.graph_invitation_id
                if graph_res.invite_redeem_url:
                    latest_inv.invite_redeem_url_protected = _protect_redeem_url(
                        graph_res.invite_redeem_url
                    )
                if graph_res.email_delivery_status:
                    latest_inv.email_delivery_status = graph_res.email_delivery_status
                if graph_res.email_provider:
                    latest_inv.email_provider = graph_res.email_provider
                if graph_res.email_provider_message_id:
                    latest_inv.email_provider_message_id = graph_res.email_provider_message_id
                if graph_res.email_delivery_detail:
                    latest_inv.email_delivery_detail = graph_res.email_delivery_detail[:500]
                if graph_res.email_delivery_status in ("sent", "accepted", "email_failed"):
                    latest_inv.email_last_attempt_at = now
                if graph_res.invited_user_oid:
                    latest_inv.invited_user_entra_oid = graph_res.invited_user_oid
                if sent_ok or bool(graph_res.graph_invitation_id):
                    latest_inv.send_count = int(latest_inv.send_count or 0) + 1
                    latest_inv.last_sent_at = now
                latest_inv.expires_at = expires_at
                latest_inv.updated_at = now

            http_suffix = (
                f", graph_http={graph_res.http_status}"
                if graph_res.http_status is not None
                else ""
            )
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type=(
                    "HospitalAdminInvitationDeliveryFailed"
                    if deliv_status == "delivery_failed"
                    else "HospitalAdminInvitationResent"
                ),
                entity_name="HospitalMembership",
                entity_id=str(membership_id),
                summary=(
                    f"Resent invitation for '{invited_email}' at '{hospital_code}' "
                    f"(delivery={deliv_status}{http_suffix})."
                ),
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            self.repository.commit()
            if graph_res.outcome not in (
                "invitation_created",
                "already_redeemed",
                "not_configured",
            ):
                raise build_graph_gateway_error(
                    graph_res,
                    delivery_note=delivery_note,
                    invitation_id=latest_inv.invitation_id,
                    graph_invitation_id=latest_inv.graph_invitation_id,
                )
            item = _build_admin_membership_item(membership, hospital, user, latest_inv)
            return PlatformHospitalAdminInviteResponse(
                membership=item,
                invitation_status=item.invitation_status,
                lifecycle_stage=item.lifecycle_stage,
                email_delivery_status=item.delivery_status,
                email_delivery_note=delivery_note,
                graph_http_status=graph_res.http_status,
            )

    def resend_hospital_admin_branded_email(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformInvitationEmailResendResponse:
        """Retry branded HTML email delivery for an existing real Graph invitation ONLY.

        Never calls Microsoft Graph /invitations or creates duplicate Entra invitations.
        """
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name != RoleName.SUPER_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, _role = row
        latest_inv = select_current_hospital_admin_invitation(
            self.repository.session,
            membership_id=membership_id,
        )
        if latest_inv is None or not latest_inv.graph_invitation_id:
            raise DomainValidationError(
                "Cannot resend branded email because no Microsoft Entra invitation has been "
                "created yet. Use Resubmit to Entra first."
            )
        latest_status = _derive_invitation_record_status(latest_inv)
        if latest_status in ("Accepted", "Revoked", "Expired") or latest_inv.redeemed_at:
            raise DomainValidationError(
                f"Cannot resend branded email when invitation status is '{latest_status}'."
            )

        redeem_url = _unprotect_redeem_url(latest_inv.invite_redeem_url_protected)
        if not redeem_url:
            raise DomainValidationError(
                "No stored Microsoft Graph redemption URL is available for this invitation. "
                "Use Resubmit to Entra to obtain a fresh redemption link."
            )

        settings = get_settings()
        now = datetime.now(UTC)
        idempotency_key = f"mc-invite-email-{latest_inv.invitation_id}-{int(now.timestamp())}"
        _, send_res = self.email_service.send_template_email(
            template_key="hospital_admin_invitation",
            recipient_email=latest_inv.invited_email,
            recipient_name=latest_inv.display_name,
            context={
                "recipient_name": latest_inv.display_name,
                "recipient_email": latest_inv.invited_email,
                "hospital_name": hospital.hospital_name,
                "hospital_code": hospital.hospital_code,
                "role_name": RoleName.HOSPITAL_ADMIN.value,
                "inviter_name": principal.display_name or settings.email_from_name,
                "cta_url": redeem_url,
                "expires_at": latest_inv.expires_at,
                "brand_name": settings.email_from_name,
            },
            idempotency_key=idempotency_key,
        )

        latest_inv.email_provider = send_res.provider
        latest_inv.email_last_attempt_at = now
        if send_res.accepted:
            latest_inv.email_delivery_status = "sent"
            latest_inv.email_provider_message_id = send_res.message_id
            detail_msg = f"Branded HTML invitation email submitted via {send_res.provider}."
            latest_inv.email_delivery_detail = detail_msg
            if latest_inv.delivery_status == "delivery_failed":
                latest_inv.delivery_status = "invitation_created"
                latest_inv.delivery_detail = detail_msg
            audit_event_type = "HospitalAdminBrandedEmailSent"
        elif send_res.status == "not_configured":
            latest_inv.email_delivery_status = "not_configured"
            detail_msg = (
                send_res.error_detail or "Branded email provider is not configured."
            )[:500]
            latest_inv.email_delivery_detail = detail_msg
            audit_event_type = "HospitalAdminBrandedEmailFailed"
        else:
            latest_inv.email_delivery_status = "email_failed"
            detail_msg = (
                send_res.error_detail or "Branded HTML email delivery failed."
            )[:500]
            latest_inv.email_delivery_detail = detail_msg
            audit_event_type = "HospitalAdminBrandedEmailFailed"

        latest_inv.updated_at = now
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=audit_event_type,
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"Branded email retry for invitation #{latest_inv.invitation_id} "
                f"({latest_inv.invited_email}) at '{hospital.hospital_code}': "
                f"provider={send_res.provider}, status={send_res.status}."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        item = _build_admin_membership_item(membership, hospital, user, latest_inv)
        return PlatformInvitationEmailResendResponse(
            membership=item,
            email_sent=send_res.accepted,
            email_provider=send_res.provider,
            email_delivery_state=item.email_delivery_state,
            provider_message_id=send_res.message_id,
            detail=detail_msg,
        )

    def check_hospital_admin_redemption_status(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformInvitationRedemptionCheckResponse:
        """Inspect live Entra guest/redemption state without creating duplicate invitations."""
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name != RoleName.SUPER_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, _role = row
        latest_inv = select_current_hospital_admin_invitation(
            self.repository.session,
            membership_id=membership_id,
        )
        item = _build_admin_membership_item(membership, hospital, user, latest_inv)
        if latest_inv is None or (
            not latest_inv.graph_invitation_id and not latest_inv.invited_user_entra_oid
        ):
            return PlatformInvitationRedemptionCheckResponse(
                membership=item,
                directory_status="not_submitted",
                redemption_status=item.redemption_status,
                entra_oid_masked=item.invited_user_entra_oid_masked,
                detail="No Microsoft Entra invitation has been created for this membership yet.",
            )

        target_oid = latest_inv.invited_user_entra_oid or (
            None
            if user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
            else user.external_subject_id
        )
        if not target_oid:
            return PlatformInvitationRedemptionCheckResponse(
                membership=item,
                directory_status="not_linked",
                redemption_status=item.redemption_status,
                entra_oid_masked=None,
                detail="No Entra guest Object ID is recorded for this invitation.",
            )

        dir_res = self.directory_provider.get_user_status(target_oid)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminRedemptionChecked",
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"Checked Entra redemption/directory status for membership #{membership_id} "
                f"at '{hospital.hospital_code}': directory_status={dir_res.status}."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        return PlatformInvitationRedemptionCheckResponse(
            membership=item,
            directory_status=dir_res.status,
            redemption_status=item.redemption_status,
            entra_oid_masked=_mask_entra_oid(target_oid),
            detail=(
                dir_res.error_detail
                or (
                    f"Entra directory status: {dir_res.status}; "
                    f"redemption status: {item.redemption_status}."
                )
            ),
        )

    def get_invitation_circuit_breaker_status(
        self, principal: AuthenticatedPrincipal
    ) -> PlatformGraphCircuitBreakerStatusResponse:
        _require_super_admin(principal)
        settings = get_settings()
        snap = get_graph_circuit_breaker_status(
            self.repository.session,
            tenant_id=settings.resolved_graph_tenant_id,
            enabled=settings.graph_invitation_circuit_breaker_enabled,
        )
        return PlatformGraphCircuitBreakerStatusResponse(
            enabled=snap.enabled,
            state=snap.state,
            tenant_configured=snap.tenant_configured,
            opened_at=snap.opened_at,
            next_probe_at=snap.next_probe_at,
            last_failure_category=snap.last_failure_category,
            last_http_status=snap.last_http_status,
            last_graph_request_id=snap.last_graph_request_id,
            consecutive_failures=snap.consecutive_failures,
            probe_in_flight=snap.probe_in_flight,
            reset_at=snap.reset_at,
            updated_at=snap.updated_at,
            note=(
                "Circuit breaker is OPEN due to a Microsoft Entra tenant invitation block. "
                "Confirm Microsoft Support has lifted the hold before resetting."
                if snap.state == "OPEN"
                else None
            ),
        )

    def reset_invitation_circuit_breaker(
        self,
        principal: AuthenticatedPrincipal,
        correlation_id: str | None,
    ) -> PlatformGraphCircuitBreakerStatusResponse:
        _require_super_admin(principal)
        settings = get_settings()
        snap = reset_graph_circuit_breaker(
            self.repository.session,
            tenant_id=settings.resolved_graph_tenant_id,
            actor_user_id=principal.user_id,
        )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="GraphCircuitBreakerReset",
            entity_name="GraphCircuitBreakerState",
            entity_id=None,
            summary=(
                "SuperAdmin reset local Microsoft Graph invitation circuit breaker "
                "(does not confirm Microsoft unblock until the next real invitation succeeds)."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        return PlatformGraphCircuitBreakerStatusResponse(
            enabled=snap.enabled,
            state=snap.state,
            tenant_configured=snap.tenant_configured,
            opened_at=snap.opened_at,
            next_probe_at=snap.next_probe_at,
            last_failure_category=snap.last_failure_category,
            last_http_status=snap.last_http_status,
            last_graph_request_id=snap.last_graph_request_id,
            consecutive_failures=snap.consecutive_failures,
            probe_in_flight=snap.probe_in_flight,
            reset_at=snap.reset_at,
            updated_at=snap.updated_at,
            note=(
                "Local circuit breaker reset to CLOSED. Microsoft Entra unblock is NOT confirmed "
                "until the next authorized invitation succeeds."
            ),
        )

    def create_new_hospital_admin_invitation(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminInviteResponse:
        """Create a fresh invitation for a revoked/expired unredeemed membership (keeps history)."""
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name != RoleName.SUPER_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, _role = row
        if not user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise DomainValidationError(
                "This user already has a verified Microsoft Entra identity. Use Reactivate / "
                "Restore Account or Activate Membership instead of creating a new invitation."
            )
        if user.account_status in (
            AccountStatus.SUSPENDED.value,
            AccountStatus.DISABLED.value,
            AccountStatus.DEPROVISIONED.value,
        ):
            raise DomainValidationError(
                f"Cannot create a new invitation while account status is '{user.account_status}'."
            )
        latest_inv = select_current_hospital_admin_invitation(
            self.repository.session,
            membership_id=membership_id,
        )
        latest_status = _derive_invitation_record_status(latest_inv)
        if latest_status not in ("Revoked", "Expired"):
            raise DomainValidationError(
                "Create New Invitation is only permitted when the previous invitation is "
                "Revoked or Expired. Use Resend Invitation for active pending invitations."
            )

        hospital_id = hospital.hospital_id
        hospital_name = hospital.hospital_name
        hospital_code = hospital.hospital_code
        invited_email = user.email or ""
        display_name = user.display_name
        user_id = user.user_id

        settings = get_settings()
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=settings.invitation_expiry_days)
        redirect_url = settings.mediconnect_invitation_redirect_url.strip()


        # Release any read transaction and reserve a new invitation row in DB BEFORE Graph call
        self.repository.session.rollback()

        with acquire_invitation_resend_slot(membership_id):
            acquire_db_invitation_write_lock(
                self.repository.session,
                f"membership:{membership_id}",
            )
            recheck_inv = select_current_hospital_admin_invitation(
                self.repository.session,
                membership_id=membership_id,
            )
            if _derive_invitation_record_status(recheck_inv) not in ("Revoked", "Expired"):
                raise ConflictError(
                    "An active or pending invitation already exists for this membership. "
                    "Use Resend Invitation instead."
                )

            lease_token = uuid.uuid4().hex
            new_inv = HospitalAdminInvitation(
                hospital_id=hospital_id,
                membership_id=membership_id,
                user_id=user_id,
                invited_email=invited_email,
                display_name=display_name,
                invitation_status="Pending",
                delivery_status="not_configured",
                delivery_detail=make_dispatch_lock_detail(lease_token),
                redirect_url=redirect_url,
                send_count=0,
                expires_at=expires_at,
                invited_by_user_id=principal.user_id,
            )
            self.repository.session.add(new_inv)
            self.repository.commit()
            reserved_inv_id = new_inv.invitation_id

            try:
                graph_res = dispatch_graph_invitation_with_circuit_breaker(
                    self.repository.session,
                    provider=self.invitation_provider,
                    request=GraphInvitationRequest(
                        invited_email=invited_email,
                        display_name=display_name,
                        hospital_name=hospital_name,
                        hospital_code=hospital_code,
                        redirect_url=redirect_url,
                        from_name=settings.email_from_name,
                        expires_at=expires_at,
                    ),
                    settings=settings,
                )
            except Exception:
                release_invitation_dispatch_slot_if_unfinalized(
                    self.repository.session,
                    invitation_id=reserved_inv_id,
                    lease_token=lease_token,
                )
                raise

            row = self.repository.session.execute(
                select(HospitalMembership, Hospital, UserAccount, Role)
                .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.membership_id == membership_id,
                    Role.role_name != RoleName.SUPER_ADMIN.value,
                )
            ).one_or_none()
            if row is None:
                raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
            membership, hospital, user, _role = row
            new_inv = self.repository.session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invitation_id == reserved_inv_id
                )
            ).scalar_one()

            if graph_res.outcome == "already_redeemed":
                inv_db_status = "Pending"
                deliv_status = "invitation_redeemed"
                delivery_note = (
                    "Microsoft Entra guest invitation already redeemed. Waiting for the invitee to "
                    "sign in to MediConnect with MFA to verify their immutable Entra OID."
                )
            elif graph_res.outcome == "invitation_created":
                inv_db_status = "Pending"
                deliv_status = "invitation_created"
                delivery_note = (
                    "New Microsoft Graph B2B invitation submitted (previous invitation history "
                    "preserved; Graph acceptance does not guarantee recipient inbox delivery)."
                )
            elif graph_res.outcome == "email_delivery_failed":
                inv_db_status = "Pending"
                deliv_status = "delivery_failed"
                delivery_note = (
                    graph_res.error_detail
                    or "Invitation created — branded email delivery failed. "
                    "Use Resend Branded Email."
                )
            elif graph_res.outcome == "not_configured":
                inv_db_status = "Pending"
                deliv_status = "not_configured"
                delivery_note = (
                    "New invitation recorded locally only. "
                    "Microsoft Graph delivery is not configured."
                )
            else:
                inv_db_status = "Failed"
                deliv_status = "delivery_failed"
                delivery_note = (
                    graph_res.error_detail or "Microsoft Graph invitation submission failed."
                )

            sent_ok = deliv_status in ("invitation_created", "invitation_redeemed")
            new_inv.invitation_status = inv_db_status
            new_inv.delivery_status = deliv_status
            new_inv.delivery_detail = (graph_res.error_detail or delivery_note)[:500]
            new_inv.graph_invitation_id = graph_res.graph_invitation_id
            new_inv.graph_request_id = graph_res.graph_request_id
            new_inv.graph_correlation_id = graph_res.graph_correlation_id
            new_inv.graph_error_code = graph_res.graph_error_code or graph_res.error_code
            new_inv.invite_redeem_url_protected = _protect_redeem_url(
                graph_res.invite_redeem_url
            )
            new_inv.email_delivery_status = graph_res.email_delivery_status or (
                "not_configured" if deliv_status == "not_configured" else "not_sent"
            )
            new_inv.email_provider = graph_res.email_provider
            new_inv.email_provider_message_id = graph_res.email_provider_message_id
            new_inv.email_delivery_detail = (
                graph_res.email_delivery_detail[:500]
                if graph_res.email_delivery_detail
                else None
            )
            new_inv.email_last_attempt_at = (
                now
                if graph_res.email_delivery_status in ("sent", "accepted", "email_failed")
                else None
            )
            new_inv.invited_user_entra_oid = graph_res.invited_user_oid
            new_inv.send_count = 1 if (sent_ok or bool(graph_res.graph_invitation_id)) else 0
            new_inv.last_sent_at = (
                now if (sent_ok or bool(graph_res.graph_invitation_id)) else None
            )
            new_inv.updated_at = now
            self.repository.session.flush()
            self.repository.add_audit(
                actor_user_id=principal.user_id,
                event_type="HospitalAdminInvitationRecreated",
                entity_name="HospitalMembership",
                entity_id=str(membership_id),
                summary=(
                    f"Created new invitation #{new_inv.invitation_id} for '{invited_email}' at "
                    f"'{hospital_code}' (previous invitation preserved; "
                    f"delivery={deliv_status})."
                ),
                correlation_id=correlation_id,
                hospital_id=hospital_id,
            )
            self.repository.commit()
            item = _build_admin_membership_item(membership, hospital, user, new_inv)
            return PlatformHospitalAdminInviteResponse(
                membership=item,
                invitation_status=item.invitation_status,
                lifecycle_stage=item.lifecycle_stage,
                email_delivery_status=item.delivery_status,
                email_delivery_note=delivery_note,
                graph_http_status=graph_res.http_status,
            )

    def set_hospital_admin_membership_active(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        is_active: bool,
        correlation_id: str | None,
        *,
        reason: str | None = None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name != RoleName.SUPER_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, role = row
        if is_active:
            if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
                raise DomainValidationError(
                    "Cannot activate membership before a verified Entra Object ID is linked."
                )
            if user.account_status != AccountStatus.ACTIVE.value:
                raise DomainValidationError(
                    f"Cannot activate hospital membership while user account is "
                    f"'{user.account_status}'. Reactivate or restore the account first."
                )
            if hospital.hospital_status != HospitalStatus.ACTIVE.value:
                raise DomainValidationError(
                    f"Cannot activate membership while hospital '{hospital.hospital_code}' "
                    f"is '{hospital.hospital_status}'."
                )
            active_role = self.repository.session.execute(
                select(UserRole.user_role_id).where(
                    UserRole.user_id == user.user_id,
                    UserRole.role_id == role.role_id,
                    UserRole.is_active == True,  # noqa: E712
                )
            ).scalar_one_or_none()
            if active_role is None:
                raise DomainValidationError(
                    "Cannot activate membership because the user's HospitalAdmin role is revoked."
                )
        membership.is_active = is_active
        reason_suffix = f" Reason: {reason}." if reason else ""
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=(
                "HospitalAdminMembershipActivated"
                if is_active
                else "HospitalAdminMembershipDeactivated"
            ),
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"{'Activated' if is_active else 'Deactivated'} HospitalAdmin membership "
                f"for '{user.email}' at '{hospital.hospital_code}'.{reason_suffix}"
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        latest_inv = select_current_hospital_admin_invitation(
            self.repository.session,
            membership_id=membership_id,
        )
        return _build_admin_membership_item(membership, hospital, user, latest_inv)

    def revoke_hospital_admin_membership(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        """Revoke an unredeemed invitation (never revokes an already redeemed invitation)."""
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .where(HospitalMembership.membership_id == membership_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user = row
        now = datetime.now(UTC)
        latest_inv = select_current_hospital_admin_invitation(
            self.repository.session,
            membership_id=membership_id,
        )

        if latest_inv is not None:
            if latest_inv.invitation_status == "Accepted" or latest_inv.redeemed_at is not None:
                raise DomainValidationError(
                    "Cannot revoke an invitation that has already been redeemed. Use Remove "
                    "Hospital Access (deactivate membership), Suspend Account, or Deprovision "
                    "User instead."
                )
            if latest_inv.invitation_status != "Revoked":
                latest_inv.invitation_status = "Revoked"
                latest_inv.revoked_at = now
                latest_inv.updated_at = now
            # Only deactivate unredeemed membership; never alter an already-active user account
            if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
                membership.is_active = False
            event_type = "HospitalAdminInvitationRevoked"
            summary = (
                f"Revoked unredeemed HospitalAdmin invitation #{latest_inv.invitation_id} "
                f"for '{user.email}' at '{hospital.hospital_code}'."
            )
        else:
            # Direct membership without invitation row: deactivate membership only
            membership.is_active = False
            event_type = "HospitalAdminMembershipDeactivated"
            summary = (
                f"Removed HospitalAdmin membership #{membership_id} for '{user.email}' "
                f"at '{hospital.hospital_code}'."
            )

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=summary,
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        return _build_admin_membership_item(membership, hospital, user, latest_inv)

    def list_global_specializations(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        source_type: str | None = "Global",
        sort_by: str = "specialization_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformSpecializationListResponse:
        _require_super_admin(principal)
        items, total = self.repository.list_global_specializations(
            search=search,
            is_active=is_active,
            source_type=source_type,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformSpecializationListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def create_global_specialization(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformSpecializationCreateRequest,
        correlation_id: str | None,
    ) -> PlatformSpecializationItem:
        _require_super_admin(principal)
        existing = self.repository.session.execute(
            select(Specialization).where(
                Specialization.hospital_id.is_(None),
                Specialization.normalized_name == payload.specialization_name.strip().lower(),
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("This specialization already exists in the global catalog.")
        row = Specialization(
            specialization_name=payload.specialization_name,
            normalized_name=payload.specialization_name.strip().lower(),
            source_type="Global",
            hospital_id=None,
            is_active=True,
            created_by_user_id=principal.user_id,
        )
        self.repository.session.add(row)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformSpecializationCreated",
            entity_name="Specialization",
            entity_id=str(row.specialization_id),
            summary=f"Created global specialization '{row.specialization_name}'.",
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return PlatformSpecializationItem(
            specialization_id=row.specialization_id,
            specialization_name=row.specialization_name,
            is_active=bool(row.is_active),
        )

    def update_global_specialization(
        self,
        principal: AuthenticatedPrincipal,
        specialization_id: int,
        payload: PlatformSpecializationUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformSpecializationItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(Specialization).where(Specialization.specialization_id == specialization_id)
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(f"Specialization {specialization_id} was not found.")
        if row.source_type != "Global" or row.hospital_id is not None:
            raise DomainValidationError(
                "Hospital-specific specializations cannot be modified or promoted "
                "via the global catalog.",
                error_code="hospital_local_specialization_immutable",
            )
        changes = payload.model_dump(exclude_unset=True)
        if (
            "specialization_name" in changes
            and changes["specialization_name"] is not None
            and self.repository.session.execute(
                select(Specialization.specialization_id).where(
                    Specialization.hospital_id.is_(None),
                    Specialization.normalized_name
                    == str(changes["specialization_name"]).strip().lower(),
                    Specialization.specialization_id != specialization_id,
                )
            ).scalar_one_or_none()
            is not None
        ):
            raise ConflictError("This specialization already exists in the global catalog.")
        for field, value in changes.items():
            setattr(row, field, value)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformSpecializationUpdated",
            entity_name="Specialization",
            entity_id=str(specialization_id),
            summary=f"Updated global specialization '{row.specialization_name}'.",
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return PlatformSpecializationItem(
            specialization_id=row.specialization_id,
            specialization_name=row.specialization_name,
            is_active=bool(row.is_active),
        )

    def list_audit_logs(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        actor_user_id: int | None = None,
        event_type: str | None = None,
        entity_name: str | None = None,
        outcome: AuditOutcomeValue | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_dir: SortDirection = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> AuditLogListResponse:
        _require_super_admin(principal)
        rows, total, event_types, entity_names = self.repository.list_audit_logs(
            hospital_id=hospital_id,
            actor_user_id=actor_user_id,
            event_type=event_type,
            entity_name=entity_name,
            outcome=outcome,
            search=search,
            date_from=date_from,
            date_to=date_to,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return AuditLogListResponse(
            items=enrich_audit_events(self.repository.session, rows),
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            available_event_types=event_types,
            available_entity_names=entity_names,
        )

    def get_roles_catalog(self, principal: AuthenticatedPrincipal) -> PlatformRolesResponse:
        _require_super_admin(principal)
        role_rows = sorted(
            self.repository.session.execute(select(Role).order_by(Role.role_id.asc())).scalars(),
            key=lambda r: (ROLE_CANONICAL_ORDER.get(r.role_name, 99), r.role_id),
        )
        count_rows = self.repository.session.execute(
            select(UserRole.role_id, func.count(func.distinct(UserRole.user_id)))
            .join(UserAccount, UserAccount.user_id == UserRole.user_id)
            .where(
                UserRole.is_active == True,  # noqa: E712
                UserAccount.account_status == AccountStatus.ACTIVE.value,
            )
            .group_by(UserRole.role_id)
        ).all()
        counts = {int(rid): int(cnt) for rid, cnt in count_rows}

        catalog: list[RoleCatalogItem] = []
        for r in role_rows:
            desc, perms = ROLE_CATALOG_METADATA.get(
                r.role_name,
                ("Platform RBAC role.", []),
            )
            policy = ROLE_POLICY_DETAILS.get(r.role_name, {})
            catalog.append(
                RoleCatalogItem(
                    role_id=r.role_id,
                    role_name=r.role_name,
                    description=desc,
                    user_count=counts.get(r.role_id, 0),
                    permissions=perms,
                    scope=policy.get("scope", "Hospital"),
                    identity_provider=policy.get(
                        "identity_provider", "Microsoft Entra ID (Workforce)"
                    ),
                    mfa_required=bool(policy.get("mfa_required", True)),
                    portal=policy.get("portal", "Admin Portal"),
                    restrictions=str(policy.get("restrictions", "")),
                )
            )

        # Build user-to-role assignments overview (up to 100 recent/active users)
        users = list(
            self.repository.session.execute(
                select(UserAccount).order_by(UserAccount.user_id.asc()).limit(100)
            ).scalars()
        )
        user_ids = [u.user_id for u in users]
        user_role_map: dict[int, list[str]] = {uid: [] for uid in user_ids}
        user_scope_map: dict[int, list[str]] = {uid: [] for uid in user_ids}
        if user_ids:
            for uid, rname in self.repository.session.execute(
                select(UserRole.user_id, Role.role_name)
                .join(Role, Role.role_id == UserRole.role_id)
                .where(UserRole.user_id.in_(user_ids), UserRole.is_active == True)  # noqa: E712
            ).all():
                user_role_map[int(uid)].append(str(rname))

            for uid, hname, hcode, rname in self.repository.session.execute(
                select(
                    HospitalMembership.user_id,
                    Hospital.hospital_name,
                    Hospital.hospital_code,
                    Role.role_name,
                )
                .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.user_id.in_(user_ids),
                    HospitalMembership.is_active == True,  # noqa: E712
                )
            ).all():
                user_scope_map[int(uid)].append(f"{hname} ({hcode}) · {rname}")

        role_assignments = [
            PlatformRoleAssignmentItem(
                user_id=u.user_id,
                display_name=u.display_name,
                email=u.email or "",
                identity_provider=u.identity_provider,
                account_status=u.account_status,
                roles=sorted(
                    user_role_map.get(u.user_id, []),
                    key=lambda rn: ROLE_CANONICAL_ORDER.get(rn, 99),
                ),
                hospital_scopes=sorted(set(user_scope_map.get(u.user_id, []))),
                is_current_user=u.user_id == principal.user_id,
            )
            for u in users
        ]

        raw_role_events = list(
            self.repository.session.execute(
                select(AuditEvent)
                .where(
                    AuditEvent.entity_name.in_(["HospitalMembership", "UserAccount", "UserRole"])
                )
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(20)
            ).scalars()
        )
        return PlatformRolesResponse(
            roles=catalog,
            role_assignments=role_assignments,
            recent_role_events=enrich_audit_events(self.repository.session, raw_role_events),
        )

    def get_reports(
        self, principal: AuthenticatedPrincipal, *, days: int = 30
    ) -> PlatformReportsResponse:
        _require_super_admin(principal)
        dashboard = self.repository.get_dashboard_counts(days=days)
        roles = self.get_roles_catalog(principal)
        memberships, _ = self.repository.list_hospital_admin_memberships(page=1, page_size=200)
        funnel_counts = Counter(m.invitation_status for m in memberships)
        return PlatformReportsResponse(
            generated_at_utc=datetime.now(UTC),
            hospital_status_breakdown=dashboard.hospital_status_distribution,
            role_distribution=[
                StatusBreakdownItem(status=r.role_name, count=r.user_count) for r in roles.roles
            ],
            onboarding_funnel=[
                StatusBreakdownItem(
                    status="PendingInvitation",
                    count=funnel_counts.get("PendingInvitation", 0),
                ),
                StatusBreakdownItem(status="Active", count=funnel_counts.get("Active", 0)),
                StatusBreakdownItem(status="Suspended", count=funnel_counts.get("Suspended", 0)),
            ],
            hospital_registrations=dashboard.hospital_growth,
            user_registrations=dashboard.user_registrations,
            recent_hospitals=dashboard.recent_hospitals,
            recent_memberships=memberships[:10],
        )

    def get_settings(self, principal: AuthenticatedPrincipal) -> PlatformSettingsResponse:
        _require_super_admin(principal)
        settings = get_settings()
        return PlatformSettingsResponse(
            app_name=settings.app_name,
            app_version=settings.app_version,
            environment=settings.environment,
            auth_mode=settings.auth_mode,
            db_auth_mode=settings.db_auth_mode,
            db_rls_enabled=settings.db_rls_enabled,
            mfa_required_for_admin_and_doctor=True,
            email_delivery_configured=bool(settings.azure_communication_endpoint.strip()),
            self_assign_superadmin_allowed=False,
        )

    def get_notifications(self, principal: AuthenticatedPrincipal) -> PlatformNotificationsResponse:
        _require_super_admin(principal)
        items: list[PlatformNotificationItem] = []
        pending_hospitals = list(
            self.repository.session.execute(
                select(Hospital)
                .where(Hospital.hospital_status == "Pending")
                .order_by(Hospital.created_at.desc())
                .limit(10)
            ).scalars()
        )
        for h in pending_hospitals:
            items.append(
                PlatformNotificationItem(
                    notification_id=f"hospital-pending-{h.hospital_id}",
                    category="hospital",
                    severity="warning",
                    title=f"Hospital pending activation: {h.hospital_name}",
                    description=f"Code {h.hospital_code} is awaiting SuperAdmin activation.",
                    occurred_at=h.created_at,
                    target_path=f"/platform/hospitals/{h.hospital_id}",
                )
            )
        pending_admins, _ = self.repository.list_hospital_admin_memberships(
            invitation_status="PendingInvitation", page=1, page_size=10
        )
        for m in pending_admins:
            items.append(
                PlatformNotificationItem(
                    notification_id=f"admin-invite-{m.membership_id}",
                    category="onboarding",
                    severity="info",
                    title=f"Pending admin identity link: {m.display_name}",
                    description=(
                        f"{m.email} for {m.hospital_name} has not linked an Entra Object ID yet."
                    ),
                    occurred_at=m.created_at,
                    target_path="/platform/people?tab=admins",
                )
            )
        recent_events, _, _, _ = self.repository.list_audit_logs(page=1, page_size=15)
        for ev in recent_events:
            if not ev.event_type.startswith(SECURITY_EVENT_PREFIXES):
                continue
            severity = (
                "critical"
                if any(
                    tok in ev.event_type
                    for tok in ("Denied", "Revoked", "Blocked", "Suspended")
                )
                else "info"
            )
            items.append(
                PlatformNotificationItem(
                    notification_id=f"audit-{ev.audit_event_id}",
                    category="security" if "Auth" in ev.event_type else "audit",
                    severity=severity,  # type: ignore[arg-type]
                    title=ev.event_type,
                    description=ev.event_summary,
                    occurred_at=ev.occurred_at,
                    target_path="/platform/audit-logs",
                )
            )
        items.sort(key=lambda item: item.occurred_at, reverse=True)
        return PlatformNotificationsResponse(items=items[:25], total=len(items[:25]))

    def get_system_health(self, principal: AuthenticatedPrincipal) -> PlatformSystemHealthResponse:
        _require_super_admin(principal)
        settings = get_settings()
        bind = self.repository.session.get_bind()
        dialect_name = bind.dialect.name if bind is not None else "unknown"

        db_status: str = "connected"
        latency_ms: float | None = None
        started = time.perf_counter()
        try:
            self.repository.session.execute(text("SELECT 1"))
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        except Exception:
            db_status = "unavailable"

        alembic_head: str | None = None
        try:
            alembic_head = get_alembic_head_revision()
        except DatabaseInitializationError:
            alembic_head = None

        alembic_revision: str | None = None
        schemas_verified = False
        tables_verified = False
        procedures_verified = False
        roles_verified = False
        schema_detail: str | None = None

        if db_status == "connected":
            if dialect_name == "mssql":
                try:
                    rev = self.repository.session.execute(
                        text("SELECT version_num FROM dbo.alembic_version")
                    ).scalar()
                    alembic_revision = str(rev) if rev is not None else None
                except SQLAlchemyError:
                    alembic_revision = None

                try:
                    existing_schemas = {
                        str(r[0])
                        for r in self.repository.session.execute(
                            text("SELECT name FROM sys.schemas WHERE name IN ('dbo', 'sec')")
                        ).fetchall()
                    }
                    schemas_verified = all(s in existing_schemas for s in REQUIRED_SCHEMAS)

                    existing_tables = {
                        str(r[0])
                        for r in self.repository.session.execute(
                            text("SELECT name FROM sys.tables WHERE is_ms_shipped = 0")
                        ).fetchall()
                    }
                    tables_verified = all(t in existing_tables for t in REQUIRED_TABLES)

                    procedures_verified = all(
                        self.repository.session.execute(
                            text("SELECT OBJECT_ID(:obj, N'P')"), {"obj": f"{sch}.{proc}"}
                        ).scalar()
                        is not None
                        for sch, proc in REQUIRED_PROCEDURES
                    )

                    existing_roles = {
                        str(r[0])
                        for r in self.repository.session.execute(
                            text("SELECT RoleName FROM dbo.Role")
                        ).fetchall()
                    }
                    roles_verified = all(r in existing_roles for r in CANONICAL_ROLES)
                except SQLAlchemyError as exc:
                    schema_detail = f"Schema inspection error ({type(exc).__name__})."
            else:
                # Non-MSSQL dialect (e.g. SQLite disposable test database)
                try:
                    existing_tables = {
                        str(r[0])
                        for r in self.repository.session.execute(
                            text("SELECT name FROM sqlite_master WHERE type='table'")
                        ).fetchall()
                    }
                    tables_verified = all(t in existing_tables for t in REQUIRED_TABLES)
                    schemas_verified = True
                    procedures_verified = False
                    if "alembic_version" in existing_tables:
                        rev = self.repository.session.execute(
                            text("SELECT version_num FROM alembic_version")
                        ).scalar()
                        alembic_revision = str(rev) if rev is not None else None
                    existing_roles = {
                        str(r[0])
                        for r in self.repository.session.execute(
                            text("SELECT RoleName FROM Role")
                        ).fetchall()
                    }
                    roles_verified = all(r in existing_roles for r in CANONICAL_ROLES)
                    schema_detail = f"Verified against {dialect_name} test engine."
                except SQLAlchemyError as exc:
                    schema_detail = f"Schema inspection error ({type(exc).__name__})."

        migration_status: HealthStateValue
        if db_status != "connected":
            migration_status = "unavailable"
        elif alembic_revision is None:
            migration_status = "not_configured" if dialect_name != "mssql" else "degraded"
        elif alembic_head is not None and alembic_revision == alembic_head:
            migration_status = "healthy"
        else:
            migration_status = "degraded"

        schema_status: HealthStateValue
        if db_status != "connected":
            schema_status = "unavailable"
            schema_detail = "Database is unavailable."
        elif dialect_name == "mssql":
            all_schema_ok = (
                schemas_verified and tables_verified and procedures_verified and roles_verified
            )
            schema_status = "healthy" if all_schema_ok else "degraded"
            if not all_schema_ok and not schema_detail:
                missing: list[str] = []
                if not schemas_verified:
                    missing.append("schemas")
                if not tables_verified:
                    missing.append("tables")
                if not procedures_verified:
                    missing.append("stored procedures")
                if not roles_verified:
                    missing.append("canonical roles")
                schema_detail = f"Missing required database objects: {', '.join(missing)}."
            elif all_schema_ok:
                schema_detail = (
                    "All required schemas, tables, stored procedures, "
                    "and canonical roles verified."
                )
        else:
            schema_status = "healthy" if tables_verified and roles_verified else "degraded"

        staff_entra_configured = bool(
            settings.resolved_staff_issuer and settings.entra_staff_audience
        )
        patient_entra_configured = bool(
            settings.resolved_patient_issuer and settings.entra_patient_audience
        )
        if settings.auth_mode == "entra":
            auth_status: HealthStateValue = (
                "healthy" if staff_entra_configured else "degraded"
            )
            auth_detail = (
                "Microsoft Entra ID workforce issuer configured with mandatory MFA verification."
                if staff_entra_configured
                else (
                    "AUTH_MODE=entra is active, but staff issuer/tenant configuration "
                    "is incomplete."
                )
            )
        else:
            auth_status = "degraded"
            auth_detail = (
                "Development mock auth mode is active (local/development only; "
                "prohibited in staging/production)."
            )

        email_configured = (
            settings.is_graph_invitation_configured
            or settings.is_branded_email_provider_configured
            or settings.is_acs_email_configured
        )
        blob_configured = bool(settings.azure_storage_account_url.strip())
        queue_configured = bool(settings.azure_queue_account_url.strip())
        kv_configured = bool(settings.azure_key_vault_url.strip())
        telemetry_configured = bool(settings.applicationinsights_connection_string.strip())

        services: list[ServiceHealthItem] = [
            ServiceHealthItem(
                name="FastAPI Application Runtime",
                category="core",
                status="healthy" if db_status == "connected" else "degraded",
                detail=(
                    f"Serving {len(REGISTERED_MODULES)} modular monolith domains "
                    f"(v{settings.app_version})."
                ),
            ),
            ServiceHealthItem(
                name="Microsoft SQL Server",
                category="core",
                status="healthy" if db_status == "connected" else "unavailable",
                detail=(
                    f"Connected via {settings.db_auth_mode} ({latency_ms} ms SELECT 1)."
                    if db_status == "connected"
                    else "Database connectivity check failed."
                ),
            ),
            ServiceHealthItem(
                name="Email & SMS Delivery (Azure Communication Services)",
                category="messaging",
                status="healthy" if email_configured else "not_configured",
                detail=(
                    "Azure Communication Services endpoint configured."
                    if email_configured
                    else (
                        "No Azure Communication Services endpoint configured; "
                        "invitations are recorded in SQL only."
                    )
                ),
            ),
            ServiceHealthItem(
                name="Document Storage (Azure Blob Storage)",
                category="integration",
                status="healthy" if blob_configured else "not_configured",
                detail=(
                    "Private hospital-prefixed blob storage endpoint configured."
                    if blob_configured
                    else "Azure Blob Storage account URL is not configured in this environment."
                ),
            ),
            ServiceHealthItem(
                name="Background Workers (Azure Queue / Functions)",
                category="background",
                status="healthy" if queue_configured else "not_configured",
                detail=(
                    "Azure Queue Storage endpoint configured for asynchronous dispatch."
                    if queue_configured
                    else (
                        "Queue dispatch endpoint is not configured; "
                        "asynchronous worker pipelines are inactive."
                    )
                ),
            ),
            ServiceHealthItem(
                name="Key Management (Azure Key Vault)",
                category="integration",
                status="healthy" if kv_configured else "not_configured",
                detail=(
                    "Azure Key Vault integration configured."
                    if kv_configured
                    else "Key Vault URL is not configured in this environment."
                ),
            ),
            ServiceHealthItem(
                name="Observability (Application Insights)",
                category="integration",
                status="healthy" if telemetry_configured else "not_configured",
                detail=(
                    "Application Insights telemetry export configured."
                    if telemetry_configured
                    else (
                        "Application Insights telemetry is not configured; "
                        "structured local logging is active."
                    )
                ),
            ),
        ]

        if db_status != "connected":
            overall_status: str = "unavailable"
        elif (
            schema_status == "degraded"
            or migration_status == "degraded"
            or auth_status == "degraded"
        ):
            overall_status = "degraded"
        else:
            overall_status = "healthy"

        return PlatformSystemHealthResponse(
            overall_status=overall_status,  # type: ignore[arg-type]
            api_status="ok" if db_status == "connected" else "degraded",
            database_status=db_status,  # type: ignore[arg-type]
            database_latency_ms=latency_ms,
            alembic_revision=alembic_revision,
            alembic_head=alembic_head,
            migration_status=migration_status,
            schema_verification=SchemaVerificationStatus(
                status=schema_status,
                schemas_verified=schemas_verified,
                tables_verified=tables_verified,
                procedures_verified=procedures_verified,
                roles_verified=roles_verified,
                detail=schema_detail,
            ),
            auth_provider=AuthProviderHealth(
                status=auth_status,
                auth_mode=settings.auth_mode,
                staff_entra_configured=staff_entra_configured,
                patient_entra_configured=patient_entra_configured,
                mfa_required_for_workforce=True,
                self_assign_superadmin_allowed=False,
                detail=auth_detail,
            ),
            email_delivery_status="configured" if email_configured else "not_configured",
            services=services,
            safe_environment=SafeEnvironmentInfo(
                app_name=settings.app_name,
                app_version=settings.app_version,
                environment=settings.environment,
                db_auth_mode=settings.db_auth_mode,
                db_rls_enabled=settings.db_rls_enabled,
                default_hospital_timezone=settings.default_hospital_timezone,
                registered_modules_count=len(REGISTERED_MODULES),
                registered_modules=[mod.MODULE_NAME for mod in REGISTERED_MODULES],
            ),
            app_version=settings.app_version,
            environment=settings.environment,
            auth_mode=settings.auth_mode,
            db_rls_enabled=settings.db_rls_enabled,
            checked_at_utc=datetime.now(UTC),
        )

    # ------------------------------------------------------------------
    # Hospital Name Change Request Governance (SuperAdmin)
    # ------------------------------------------------------------------

    def _to_platform_name_change_item(
        self,
        req: HospitalNameChangeRequest,
        hosp: Hospital,
        requester: UserAccount,
        reviewer: UserAccount | None,
    ) -> PlatformNameChangeRequestItem:
        return PlatformNameChangeRequestItem(
            request_id=req.request_id,
            hospital_id=req.hospital_id,
            hospital_code=hosp.hospital_code,
            requested_by_user_id=req.requested_by_user_id,
            requested_by_name=requester.display_name,
            requested_by_email=requester.email or "",
            current_hospital_name=req.current_hospital_name,
            proposed_hospital_name=req.proposed_hospital_name,
            reason=req.reason,
            supporting_document_ref=req.supporting_document_ref,
            request_status=req.request_status,
            reviewed_by_user_id=req.reviewed_by_user_id,
            reviewed_by_name=reviewer.display_name if reviewer else None,
            decision_reason=req.decision_reason,
            reviewed_at=req.reviewed_at,
            created_at=req.created_at,
            updated_at=req.updated_at,
        )

    def list_name_change_requests(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request_status: str | None = None,
        hospital_id: int | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformNameChangeRequestListResponse:
        _require_super_admin(principal)
        session = self.repository.session
        filters = []
        if request_status:
            filters.append(HospitalNameChangeRequest.request_status == request_status)
        if hospital_id is not None:
            filters.append(HospitalNameChangeRequest.hospital_id == hospital_id)
        if search and search.strip():
            term = search.strip().lower()
            filters.append(
                func.lower(HospitalNameChangeRequest.current_hospital_name).contains(
                    term, autoescape=True
                )
                | func.lower(HospitalNameChangeRequest.proposed_hospital_name).contains(
                    term, autoescape=True
                )
                | func.lower(Hospital.hospital_code).contains(term, autoescape=True)
            )

        total = int(
            session.execute(
                select(func.count(HospitalNameChangeRequest.request_id))
                .join(Hospital, Hospital.hospital_id == HospitalNameChangeRequest.hospital_id)
                .where(*filters)
            ).scalar_one()
        )
        rows = session.execute(
            select(HospitalNameChangeRequest, Hospital)
            .join(Hospital, Hospital.hospital_id == HospitalNameChangeRequest.hospital_id)
            .where(*filters)
            .order_by(HospitalNameChangeRequest.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        user_ids = {
            uid
            for req, _h in rows
            for uid in (req.requested_by_user_id, req.reviewed_by_user_id)
            if uid is not None
        }
        users_by_id: dict[int, UserAccount] = {}
        if user_ids:
            for u in (
                session.execute(select(UserAccount).where(UserAccount.user_id.in_(user_ids)))
                .scalars()
                .all()
            ):
                users_by_id[u.user_id] = u

        items = [
            self._to_platform_name_change_item(
                req,
                hosp,
                users_by_id[req.requested_by_user_id],
                users_by_id.get(req.reviewed_by_user_id) if req.reviewed_by_user_id else None,
            )
            for req, hosp in rows
            if req.requested_by_user_id in users_by_id
        ]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformNameChangeRequestListResponse(
            items=items, total=total, page=page, page_size=page_size, total_pages=total_pages
        )

    def mark_name_change_under_review(
        self,
        principal: AuthenticatedPrincipal,
        request_id: int,
        *,
        correlation_id: str | None = None,
    ) -> PlatformNameChangeRequestItem:
        _require_super_admin(principal)
        session = self.repository.session
        row = session.execute(
            select(HospitalNameChangeRequest, Hospital)
            .join(Hospital, Hospital.hospital_id == HospitalNameChangeRequest.hospital_id)
            .where(HospitalNameChangeRequest.request_id == request_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Name change request {request_id} was not found.")
        req, hosp = row
        if req.request_status != "Pending":
            raise DomainValidationError(
                f"Only Pending requests can move to UnderReview (current: '{req.request_status}')."
            )
        req.request_status = "UnderReview"
        req.updated_at = datetime.now(UTC).replace(tzinfo=None)
        session.add(
            AuditEvent(
                actor_user_id=principal.user_id,
                event_type="HospitalNameChangeUnderReview",
                entity_name="HospitalNameChangeRequest",
                entity_id=str(req.request_id),
                event_summary=(
                    f"SuperAdmin marked name change request #{req.request_id} UnderReview."
                ),
                correlation_id=_correlation_uuid(correlation_id),
                hospital_id=req.hospital_id,
            )
        )
        session.commit()
        requester = session.execute(
            select(UserAccount).where(UserAccount.user_id == req.requested_by_user_id)
        ).scalar_one()
        return self._to_platform_name_change_item(req, hosp, requester, None)

    def approve_name_change_request(
        self,
        principal: AuthenticatedPrincipal,
        request_id: int,
        decision_reason: str,
        *,
        correlation_id: str | None = None,
    ) -> PlatformNameChangeRequestItem:
        _require_super_admin(principal)
        session = self.repository.session
        row = session.execute(
            select(HospitalNameChangeRequest, Hospital)
            .join(Hospital, Hospital.hospital_id == HospitalNameChangeRequest.hospital_id)
            .where(HospitalNameChangeRequest.request_id == request_id)
            .with_for_update()
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Name change request {request_id} was not found.")
        req, hosp = row
        if req.request_status not in ("Pending", "UnderReview"):
            raise DomainValidationError(
                f"Cannot approve a request in '{req.request_status}' status."
            )

        now = datetime.now(UTC).replace(tzinfo=None)
        old_name = hosp.hospital_name
        new_name = req.proposed_hospital_name
        hosp.hospital_name = new_name
        hosp.updated_at = now

        cfg_name_row = session.execute(
            select(HospitalConfiguration).where(
                HospitalConfiguration.hospital_id == hosp.hospital_id,
                HospitalConfiguration.config_key == "hospital.profile.name",
            )
        ).scalar_one_or_none()
        if cfg_name_row is not None:
            cfg_name_row.config_value = new_name
            cfg_name_row.updated_at = now

        req.request_status = "Approved"
        req.reviewed_by_user_id = principal.user_id
        req.decision_reason = decision_reason
        req.reviewed_at = now
        req.updated_at = now

        session.add(
            AuditEvent(
                actor_user_id=principal.user_id,
                event_type="HospitalNameChangeApproved",
                entity_name="Hospital",
                entity_id=str(hosp.hospital_id),
                event_summary=(
                    f"Approved hospital name change #{req.request_id} for {hosp.hospital_code}: "
                    f"'{old_name}' -> '{new_name}'. Reason: {decision_reason}"
                ),
                correlation_id=_correlation_uuid(correlation_id),
                hospital_id=hosp.hospital_id,
            )
        )
        session.commit()
        requester = session.execute(
            select(UserAccount).where(UserAccount.user_id == req.requested_by_user_id)
        ).scalar_one()
        reviewer = session.execute(
            select(UserAccount).where(UserAccount.user_id == principal.user_id)
        ).scalar_one_or_none()
        return self._to_platform_name_change_item(req, hosp, requester, reviewer)

    def reject_name_change_request(
        self,
        principal: AuthenticatedPrincipal,
        request_id: int,
        decision_reason: str,
        *,
        correlation_id: str | None = None,
    ) -> PlatformNameChangeRequestItem:
        _require_super_admin(principal)
        session = self.repository.session
        row = session.execute(
            select(HospitalNameChangeRequest, Hospital)
            .join(Hospital, Hospital.hospital_id == HospitalNameChangeRequest.hospital_id)
            .where(HospitalNameChangeRequest.request_id == request_id)
            .with_for_update()
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Name change request {request_id} was not found.")
        req, hosp = row
        if req.request_status not in ("Pending", "UnderReview"):
            raise DomainValidationError(
                f"Cannot reject a request in '{req.request_status}' status."
            )

        now = datetime.now(UTC).replace(tzinfo=None)
        req.request_status = "Rejected"
        req.reviewed_by_user_id = principal.user_id
        req.decision_reason = decision_reason
        req.reviewed_at = now
        req.updated_at = now

        session.add(
            AuditEvent(
                actor_user_id=principal.user_id,
                event_type="HospitalNameChangeRejected",
                entity_name="HospitalNameChangeRequest",
                entity_id=str(req.request_id),
                event_summary=(
                    f"Rejected hospital name change #{req.request_id} for {hosp.hospital_code} "
                    f"(kept '{hosp.hospital_name}'). Reason: {decision_reason}"
                ),
                correlation_id=_correlation_uuid(correlation_id),
                hospital_id=hosp.hospital_id,
            )
        )
        session.commit()
        requester = session.execute(
            select(UserAccount).where(UserAccount.user_id == req.requested_by_user_id)
        ).scalar_one()
        reviewer = session.execute(
            select(UserAccount).where(UserAccount.user_id == principal.user_id)
        ).scalar_one_or_none()
        return self._to_platform_name_change_item(req, hosp, requester, reviewer)
