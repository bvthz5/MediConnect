"""Doctor Portal local-password authentication, activation, reset, and identity linking service."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    RateLimitExceededError,
)
from app.core.local_jwt import issue_doctor_local_access_token
from app.core.logging import get_logger
from app.core.password_hashing import (
    PasswordHashingService,
    generate_secure_token,
    hash_action_token,
)
from app.core.telemetry import SecurityEventName, emit_security_event
from app.core.token_revocation import get_token_revocation_store
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import (
    Hospital,
    HospitalAdminInvitation,
    HospitalDoctor,
    HospitalMembership,
)
from app.modules.identity.doctor_auth_schemas import (
    DoctorActivateAccountRequest,
    DoctorActivateAccountResponse,
    DoctorActivationStatusResponse,
    DoctorChangePasswordRequest,
    DoctorChangePasswordResponse,
    DoctorForgotPasswordRequest,
    DoctorGenericMessageResponse,
    DoctorLinkLocalPasswordRequest,
    DoctorLinkLocalPasswordResponse,
    DoctorPasswordLoginRequest,
    DoctorPasswordLoginResponse,
    DoctorResetPasswordRequest,
)
from app.modules.identity.models import (
    AuthActionToken,
    Role,
    UserAccount,
    UserLocalCredential,
    UserRole,
)
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notifications.email_service import MediConnectEmailService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, DoctorStatus, HospitalStatus

logger = get_logger(__name__)

# Precomputed Argon2id dummy hash used to equalize timing when email does not exist.
_DUMMY_ARGON2_HASH: str | None = None
_DUMMY_LOCK = threading.Lock()

# In-memory sliding-window rate limiter for auth endpoints (per IP / email key).
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS: dict[str, list[float]] = {}


def clear_doctor_auth_rate_limits() -> None:
    """Reset in-memory auth rate limit buckets (for automated tests)."""
    with _RATE_LIMIT_LOCK:
        _RATE_LIMIT_BUCKETS.clear()


def _check_auth_rate_limit(key: str, *, max_requests: int, window_seconds: int = 60) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _RATE_LIMIT_LOCK:
        bucket = [ts for ts in _RATE_LIMIT_BUCKETS.get(key, []) if ts > cutoff]
        if len(bucket) >= max_requests:
            _RATE_LIMIT_BUCKETS[key] = bucket
            raise RateLimitExceededError(
                "Too many authentication requests. Please wait a moment and try again."
            )
        bucket.append(now)
        _RATE_LIMIT_BUCKETS[key] = bucket


def _get_dummy_hash(hasher: PasswordHashingService) -> str:
    global _DUMMY_ARGON2_HASH
    with _DUMMY_LOCK:
        if _DUMMY_ARGON2_HASH is None:
            _DUMMY_ARGON2_HASH = hasher.hash_password("MediConnect#DummyTimingGuard!2026")
        return _DUMMY_ARGON2_HASH


def _utc_aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    masked_local = local[0] + "***" if len(local) <= 2 else local[:2] + "***"
    return f"{masked_local}@{domain}"


def _build_doctor_portal_link(settings: Settings, path: str, token: str) -> str:
    base = settings.doctor_portal_base_url.strip().rstrip("/")
    if not base:
        base = "https://doctor.mediconnect.example"
    return f"{base}{path}?token={token}"


class DoctorAuthService:
    """Handles Doctor local-password login, activation, password change/reset, and linking."""

    def __init__(
        self,
        session: Session,
        *,
        settings: Settings | None = None,
        email_service: MediConnectEmailService | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._hasher = PasswordHashingService(self._settings)
        self._email_service = email_service or MediConnectEmailService(self._settings)

    def _audit(
        self,
        *,
        actor_user_id: int | None,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        summary: str,
        correlation_id: str | None = None,
        hospital_id: int | None = None,
    ) -> None:
        try:
            import uuid

            parsed_cid = None
            if correlation_id:
                try:
                    parsed_cid = uuid.UUID(correlation_id)
                except ValueError:
                    parsed_cid = None
            self._session.add(
                AuditEvent(
                    actor_user_id=actor_user_id,
                    hospital_id=hospital_id,
                    event_type=event_type,
                    entity_name=entity_name,
                    entity_id=entity_id,
                    event_summary=summary,
                    correlation_id=parsed_cid,
                )
            )
        except Exception as exc:
            logger.error(
                "doctor_auth_audit_failed",
                event_type=event_type,
                exc_type=type(exc).__name__,
            )

    def login_with_password(
        self,
        payload: DoctorPasswordLoginRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> DoctorPasswordLoginResponse:
        """Authenticate a Doctor using normalized email and Argon2id-verified password."""
        if not self._settings.local_password_auth_enabled:
            raise AuthorizationError("MediConnect email/password sign-in is disabled.")

        email = payload.email.strip().lower()
        _check_auth_rate_limit(
            f"login:ip:{client_ip}",
            max_requests=max(self._settings.auth_login_max_attempts * 4, 20),
        )
        _check_auth_rate_limit(
            f"login:email:{email}",
            max_requests=max(self._settings.auth_login_max_attempts * 2, 10),
        )

        user = self._session.execute(
            select(UserAccount).where(func.lower(UserAccount.email) == email)
        ).scalar_one_or_none()
        cred = (
            self._session.execute(
                select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
            ).scalar_one_or_none()
            if user is not None
            else None
        )

        if user is None or cred is None or not cred.is_enabled:
            # Equalize timing to prevent account enumeration
            self._hasher.verify_password(_get_dummy_hash(self._hasher), payload.password)
            self._audit(
                actor_user_id=user.user_id if user is not None else None,
                event_type="DoctorLoginFailed",
                entity_name="UserAccount",
                entity_id=str(user.user_id) if user is not None else None,
                summary="Rejected doctor email/password sign-in (invalid credentials).",
                correlation_id=correlation_id,
            )
            self._session.commit()
            raise AuthenticationError("Invalid email or password.")

        now = datetime.now(UTC)
        if cred.locked_until is not None and _utc_aware(cred.locked_until) > now:
            self._audit(
                actor_user_id=user.user_id,
                event_type="DoctorLoginLocked",
                entity_name="UserLocalCredential",
                entity_id=str(user.user_id),
                summary="Blocked doctor login attempt while account is temporarily locked.",
                correlation_id=correlation_id,
            )
            self._session.commit()
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="ACCOUNT_LOCKED",
                actor_user_id=user.user_id,
                correlation_id=correlation_id,
            )
            raise AuthenticationError(
                "Account temporarily locked due to repeated failed sign-in attempts. "
                "Please try again later or reset your password."
            )

        if not self._hasher.verify_password(cred.password_hash, payload.password):
            cred.failed_login_attempts += 1
            cred.last_failed_login_at = now
            cred.updated_at = now
            if cred.failed_login_attempts >= self._settings.auth_login_max_attempts:
                cred.locked_until = now + timedelta(
                    minutes=self._settings.auth_login_lockout_minutes
                )
            self._audit(
                actor_user_id=user.user_id,
                event_type="DoctorLoginFailed",
                entity_name="UserLocalCredential",
                entity_id=str(user.user_id),
                summary=(
                    "Failed doctor password verification "
                    f"(attempt {cred.failed_login_attempts})."
                ),
                correlation_id=correlation_id,
            )
            self._session.commit()
            raise AuthenticationError("Invalid email or password.")

        # Password verified — now enforce account, doctor, role, and hospital membership status
        if user.account_status != AccountStatus.ACTIVE.value:
            self._audit(
                actor_user_id=user.user_id,
                event_type="DoctorLoginLifecycleDenied",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                summary=f"Blocked login for {user.account_status} doctor account.",
                correlation_id=correlation_id,
            )
            self._session.commit()
            if user.account_status == AccountStatus.PENDING.value:
                raise AuthorizationError(
                    "Your doctor account is pending activation. "
                    "Please use your invitation link to activate your account.",
                    error_code="ACCOUNT_PENDING_ACTIVATION",
                )
            if user.account_status == AccountStatus.SUSPENDED.value:
                raise AuthorizationError(
                    "Your doctor account is currently suspended. "
                    "Contact your Hospital Administrator for assistance.",
                    error_code="ACCOUNT_SUSPENDED",
                )
            raise AuthorizationError(
                "Your doctor account is disabled or inactive.",
                error_code="ACCOUNT_INACTIVE",
            )

        doctor_role = self._session.execute(
            select(UserRole)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(
                UserRole.user_id == user.user_id,
                UserRole.is_active == True,  # noqa: E712
                Role.role_name == RoleName.DOCTOR.value,
            )
        ).scalar_one_or_none()
        if doctor_role is None:
            raise AuthorizationError("Doctor role is not active for this account.")

        doctor = self._session.execute(
            select(Doctor).where(Doctor.user_id == user.user_id)
        ).scalar_one_or_none()
        if doctor is None or doctor.doctor_status != DoctorStatus.ACTIVE.value:
            self._audit(
                actor_user_id=user.user_id,
                event_type="DoctorLoginLifecycleDenied",
                entity_name="Doctor",
                entity_id=str(doctor.doctor_id) if doctor is not None else None,
                summary="Blocked login because Doctor profile is not Active.",
                correlation_id=correlation_id,
            )
            self._session.commit()
            raise AuthorizationError(
                "Your Doctor profile is not active. Contact your Hospital Administrator.",
                error_code="DOCTOR_INACTIVE",
            )

        active_membership = self._session.execute(
            select(HospitalMembership.membership_id)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .join(
                HospitalDoctor,
                (HospitalDoctor.hospital_id == HospitalMembership.hospital_id)
                & (HospitalDoctor.doctor_id == doctor.doctor_id),
            )
            .where(
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.is_active == True,  # noqa: E712
                Role.role_name == RoleName.DOCTOR.value,
                Hospital.hospital_status == HospitalStatus.ACTIVE.value,
                HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
            )
        ).first()
        if active_membership is None:
            self._audit(
                actor_user_id=user.user_id,
                event_type="DoctorLoginMembershipDenied",
                entity_name="HospitalMembership",
                entity_id=str(user.user_id),
                summary="Blocked login: doctor has no active hospital membership.",
                correlation_id=correlation_id,
            )
            self._session.commit()
            raise AuthorizationError(
                "No active hospital membership was found for your doctor account.",
                error_code="NO_ACTIVE_MEMBERSHIP",
            )

        # Reset brute-force counters & rehash if parameters upgraded
        cred.failed_login_attempts = 0
        cred.locked_until = None
        cred.last_login_at = now
        cred.updated_at = now
        if self._hasher.needs_rehash(cred.password_hash):
            cred.password_hash = self._hasher.hash_password(payload.password)

        access_token, expires_in = issue_doctor_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or email,
            display_name=user.display_name,
            must_change_password=bool(cred.must_change_password),
        )
        self._audit(
            actor_user_id=user.user_id,
            event_type="DoctorLoginSucceeded",
            entity_name="UserAccount",
            entity_id=str(user.user_id),
            summary="Doctor authenticated via MediConnect email/password.",
            correlation_id=correlation_id,
        )
        self._session.commit()

        return DoctorPasswordLoginResponse(
            access_token=access_token,
            expires_in=expires_in,
            must_change_password=bool(cred.must_change_password),
            user_id=user.user_id,
            email=user.email or email,
            display_name=user.display_name,
        )

    def get_activation_status(self, raw_token: str) -> DoctorActivationStatusResponse:
        """Inspect activation token state without consuming it."""
        if not raw_token or len(raw_token.strip()) < 16:
            return DoctorActivationStatusResponse(
                status="invalid",
                detail="This activation link is invalid.",
            )
        token_hash = hash_action_token(raw_token)
        tok = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "DoctorActivation",  # noqa: S105
            )
        ).scalar_one_or_none()
        if tok is None:
            return DoctorActivationStatusResponse(
                status="invalid",
                detail="This activation link is invalid or no longer exists.",
            )

        now = datetime.now(UTC)
        exp = _utc_aware(tok.expires_at)
        hospital = (
            self._session.execute(
                select(Hospital).where(Hospital.hospital_id == tok.hospital_id)
            ).scalar_one_or_none()
            if tok.hospital_id is not None
            else None
        )
        user = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == tok.user_id)
        ).scalar_one_or_none()

        if tok.status == "Revoked" or tok.revoked_at is not None:
            return DoctorActivationStatusResponse(
                status="revoked",
                hospital_name=hospital.hospital_name if hospital else None,
                detail="This doctor invitation has been revoked by the hospital administrator.",
            )
        if tok.status == "Consumed" or tok.consumed_at is not None:
            return DoctorActivationStatusResponse(
                status="consumed",
                hospital_name=hospital.hospital_name if hospital else None,
                detail="This activation link has already been used. Please sign in.",
            )
        if tok.status == "Expired" or exp <= now:
            return DoctorActivationStatusResponse(
                status="expired",
                hospital_name=hospital.hospital_name if hospital else None,
                expires_at=exp,
                detail=(
                    "This activation link has expired. "
                    "Request a new invitation from your hospital."
                ),
            )

        return DoctorActivationStatusResponse(
            status="valid",
            email_masked=_mask_email(tok.target_email),
            hospital_name=hospital.hospital_name if hospital else None,
            doctor_name=user.display_name if user else None,
            expires_at=exp,
            detail="Invitation is valid. Set your password to activate your Doctor Portal account.",
        )

    def activate_doctor_account(
        self,
        payload: DoctorActivateAccountRequest,
        *,
        correlation_id: str | None = None,
    ) -> DoctorActivateAccountResponse:
        """Consume a single-use activation token, set Argon2id password, and activate membership."""
        if payload.password != payload.confirm_password:
            raise DomainValidationError("Password and confirmation password do not match.")

        token_hash = hash_action_token(payload.token)
        tok = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "DoctorActivation",  # noqa: S105
            )
        ).scalar_one_or_none()
        if tok is None:
            raise DomainValidationError("Invalid or unknown activation token.")

        now = datetime.now(UTC)
        if tok.status == "Revoked" or tok.revoked_at is not None:
            raise AuthorizationError(
                "This invitation has been revoked.",
                error_code="INVITATION_REVOKED",
            )
        if tok.status == "Consumed" or tok.consumed_at is not None:
            raise AuthorizationError(
                "This activation link has already been used.",
                error_code="TOKEN_ALREADY_CONSUMED",
            )
        if tok.status == "Expired" or _utc_aware(tok.expires_at) <= now:
            tok.status = "Expired"
            self._session.commit()
            raise DomainValidationError(
                "This activation link has expired. Please request a new invitation."
            )

        if tok.invitation_id is not None:
            inv = self._session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invitation_id == tok.invitation_id
                )
            ).scalar_one_or_none()
            if inv is not None and inv.invitation_status == "Revoked":
                tok.status = "Revoked"
                tok.revoked_at = now
                self._session.commit()
                raise AuthorizationError(
                    "This invitation has been revoked.",
                    error_code="INVITATION_REVOKED",
                )
        else:
            inv = None

        user = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == tok.user_id)
        ).scalar_one_or_none()
        if user is None:
            raise DomainValidationError("Associated user account was not found.")
        if user.account_status in (
            AccountStatus.DISABLED.value,
            AccountStatus.SUSPENDED.value,
            AccountStatus.DEPROVISIONED.value,
        ):
            raise AuthorizationError(
                "This account is suspended or disabled and cannot be activated."
            )

        self._hasher.ensure_valid_password(
            payload.password, email=user.email or tok.target_email
        )

        # Atomically claim the single-use token before creating credentials
        claim_res = self._session.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.token_id == tok.token_id,
                AuthActionToken.status == "Pending",
                AuthActionToken.consumed_at.is_(None),
                AuthActionToken.revoked_at.is_(None),
            )
            .values(status="Consumed", consumed_at=now)
        )
        if getattr(claim_res, "rowcount", 0) == 0:
            self._session.rollback()
            raise AuthorizationError(
                "This activation link has already been used.",
                error_code="TOKEN_ALREADY_CONSUMED",
            )

        password_hash = self._hasher.hash_password(payload.password)

        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None:
            cred = UserLocalCredential(
                user_id=user.user_id,
                password_hash=password_hash,
                hash_algorithm=self._hasher.algorithm,
                is_enabled=True,
                must_change_password=False,
                email_verified_at=now,
                password_updated_at=now,
                failed_login_attempts=0,
            )
            self._session.add(cred)
        else:
            cred.password_hash = password_hash
            cred.hash_algorithm = self._hasher.algorithm
            cred.is_enabled = True
            cred.must_change_password = False
            cred.email_verified_at = now
            cred.password_updated_at = now
            cred.failed_login_attempts = 0
            cred.locked_until = None
            cred.updated_at = now

        # Token already atomically marked Consumed above; activate account & membership

        # Activate account, doctor profile, membership, and invitation
        user.account_status = AccountStatus.ACTIVE.value
        doctor = self._session.execute(
            select(Doctor).where(Doctor.user_id == user.user_id)
        ).scalar_one_or_none()
        if doctor is not None:
            doctor.doctor_status = DoctorStatus.ACTIVE.value
            if doctor.activated_at is None:
                doctor.activated_at = now
            if tok.hospital_id is not None:
                hd = self._session.execute(
                    select(HospitalDoctor).where(
                        HospitalDoctor.hospital_id == tok.hospital_id,
                        HospitalDoctor.doctor_id == doctor.doctor_id,
                    )
                ).scalar_one_or_none()
                if hd is not None:
                    hd.doctor_status = DoctorStatus.ACTIVE.value

        if tok.membership_id is not None:
            hm = self._session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.membership_id == tok.membership_id
                )
            ).scalar_one_or_none()
            if hm is not None:
                hm.is_active = True

        if inv is not None:
            inv.invitation_status = "Accepted"
            inv.redeemed_at = now
            inv.delivery_status = "membership_active"
            inv.delivery_detail = "Doctor completed MediConnect account activation."
            inv.updated_at = now

        hospital = (
            self._session.execute(
                select(Hospital).where(Hospital.hospital_id == tok.hospital_id)
            ).scalar_one_or_none()
            if tok.hospital_id is not None
            else None
        )

        self._audit(
            actor_user_id=user.user_id,
            event_type="DoctorAccountActivated",
            entity_name="UserAccount",
            entity_id=str(user.user_id),
            summary="Doctor completed account activation and set MediConnect password.",
            correlation_id=correlation_id,
            hospital_id=tok.hospital_id,
        )
        self._session.commit()

        return DoctorActivateAccountResponse(
            email=user.email or tok.target_email,
            hospital_name=hospital.hospital_name if hospital else None,
            message=(
                "Your Doctor Portal account is now active. "
                "You may sign in with your email and password."
            ),
        )

    def change_password(
        self,
        principal: AuthenticatedPrincipal,
        payload: DoctorChangePasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> DoctorChangePasswordResponse:
        """Complete mandatory first-login or voluntary password change."""
        if payload.new_password != payload.confirm_password:
            raise DomainValidationError("New password and confirmation password do not match.")

        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == principal.user_id)
        ).scalar_one_or_none()
        if cred is None or not cred.is_enabled:
            raise AuthorizationError(
                "Local password authentication is not enabled for this account."
            )

        if not self._hasher.verify_password(cred.password_hash, payload.current_password):
            raise AuthenticationError("Current password is incorrect.")

        if payload.current_password == payload.new_password:
            raise DomainValidationError(
                "New password must be different from your current password."
            )

        self._hasher.ensure_valid_password(payload.new_password, email=principal.email)

        now = datetime.now(UTC)
        cred.password_hash = self._hasher.hash_password(payload.new_password)
        cred.must_change_password = False
        cred.password_updated_at = now
        cred.failed_login_attempts = 0
        cred.locked_until = None
        cred.updated_at = now

        # Revoke prior local sessions before issuing a clean token
        revoke_ts = time.time()
        get_token_revocation_store().revoke_subject(
            f"local-user:{principal.user_id}",
            ttl_seconds=float(self._settings.local_jwt_access_ttl_minutes * 60),
        )
        access_token, expires_in = issue_doctor_local_access_token(
            self._settings,
            user_id=principal.user_id,
            email=principal.email or "",
            display_name=principal.display_name,
            must_change_password=False,
            min_iat=revoke_ts + 0.05,
        )
        self._audit(
            actor_user_id=principal.user_id,
            event_type="DoctorPasswordChanged",
            entity_name="UserLocalCredential",
            entity_id=str(principal.user_id),
            summary="Doctor updated MediConnect password and cleared must_change_password.",
            correlation_id=correlation_id,
        )
        self._session.commit()

        if principal.email:
            self._send_password_changed_email_best_effort(
                email=principal.email,
                display_name=principal.display_name,
            )

        return DoctorChangePasswordResponse(
            access_token=access_token,
            expires_in=expires_in,
            must_change_password=False,
            message="Password updated successfully.",
        )

    def request_password_reset(
        self,
        payload: DoctorForgotPasswordRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> DoctorGenericMessageResponse:
        """Issue a single-use password reset token with generic anti-enumeration response."""
        email = payload.email.strip().lower()
        _check_auth_rate_limit(f"reset:ip:{client_ip}", max_requests=10)
        _check_auth_rate_limit(f"reset:email:{email}", max_requests=5)

        generic = DoctorGenericMessageResponse(
            status="accepted",
            message=(
                "If an active Doctor Portal account exists for this email address, "
                "a password reset link has been sent."
            ),
        )
        if not self._settings.local_password_auth_enabled:
            return generic

        user = self._session.execute(
            select(UserAccount).where(func.lower(UserAccount.email) == email)
        ).scalar_one_or_none()
        if user is None or user.account_status != AccountStatus.ACTIVE.value:
            return generic

        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None or not cred.is_enabled:
            return generic

        now = datetime.now(UTC)
        # Revoke any previously pending password reset tokens for this user
        pending_tokens = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.user_id == user.user_id,
                AuthActionToken.token_type == "PasswordReset",  # noqa: S105
                AuthActionToken.status == "Pending",
            )
        ).scalars().all()
        for old_tok in pending_tokens:
            old_tok.status = "Revoked"
            old_tok.revoked_at = now

        raw_token = generate_secure_token(32)
        expires_at = now + timedelta(minutes=self._settings.password_reset_token_ttl_minutes)
        self._session.add(
            AuthActionToken(
                user_id=user.user_id,
                token_type="PasswordReset",  # noqa: S106
                token_hash=hash_action_token(raw_token),
                target_email=email,
                status="Pending",
                expires_at=expires_at,
            )
        )
        self._audit(
            actor_user_id=user.user_id,
            event_type="DoctorPasswordResetRequested",
            entity_name="AuthActionToken",
            entity_id=str(user.user_id),
            summary="Issued single-use doctor password reset token.",
            correlation_id=correlation_id,
        )
        self._session.commit()

        reset_url = _build_doctor_portal_link(self._settings, "/auth/reset-password", raw_token)
        try:
            self._email_service.send_template_email(
                template_key="password_reset",
                recipient_email=email,
                recipient_name=user.display_name,
                context={
                    "recipient_name": user.display_name,
                    "recipient_email": email,
                    "cta_url": reset_url,
                    "expires_at": expires_at,
                },
            )
        except Exception as exc:
            logger.warning(
                "doctor_password_reset_email_failed",
                user_id=user.user_id,
                exc_type=type(exc).__name__,
            )

        return generic

    def reset_password(
        self,
        payload: DoctorResetPasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> DoctorGenericMessageResponse:
        """Consume a single-use password reset token and set a new Argon2id password."""
        if payload.new_password != payload.confirm_password:
            raise DomainValidationError("Password and confirmation password do not match.")

        token_hash = hash_action_token(payload.token)
        tok = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "PasswordReset",  # noqa: S105
            )
        ).scalar_one_or_none()
        if tok is None:
            raise DomainValidationError("Invalid or expired password reset link.")

        now = datetime.now(UTC)
        if tok.status != "Pending" or tok.consumed_at is not None or tok.revoked_at is not None:
            raise DomainValidationError(
                "This password reset link has already been used or revoked."
            )
        if _utc_aware(tok.expires_at) <= now:
            tok.status = "Expired"
            self._session.commit()
            raise DomainValidationError("This password reset link has expired.")

        user = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == tok.user_id)
        ).scalar_one_or_none()
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == tok.user_id)
        ).scalar_one_or_none()
        if user is None or cred is None or not cred.is_enabled:
            raise AuthorizationError(
                "Local password authentication is not enabled for this account."
            )
        if user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("This account is not active.")

        self._hasher.ensure_valid_password(
            payload.new_password, email=user.email or tok.target_email
        )

        cred.password_hash = self._hasher.hash_password(payload.new_password)
        cred.must_change_password = False
        cred.password_updated_at = now
        cred.failed_login_attempts = 0
        cred.locked_until = None
        cred.updated_at = now

        tok.status = "Consumed"
        tok.consumed_at = now

        get_token_revocation_store().revoke_subject(
            f"local-user:{user.user_id}",
            ttl_seconds=float(self._settings.local_jwt_access_ttl_minutes * 60),
        )
        self._audit(
            actor_user_id=user.user_id,
            event_type="DoctorPasswordResetCompleted",
            entity_name="UserLocalCredential",
            entity_id=str(user.user_id),
            summary="Doctor completed password reset and invalidated prior sessions.",
            correlation_id=correlation_id,
        )
        self._session.commit()

        if user.email:
            self._send_password_changed_email_best_effort(
                email=user.email,
                display_name=user.display_name,
            )

        return DoctorGenericMessageResponse(
            status="password_reset",
            message="Your password has been reset. You may now sign in with your new password.",
        )

    def link_local_password_for_entra_doctor(
        self,
        principal: AuthenticatedPrincipal,
        payload: DoctorLinkLocalPasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> DoctorLinkLocalPasswordResponse:
        """Explicitly enroll local password auth for an MFA-verified Entra ID Doctor.

        Never links by email alone; preserves immutable Entra OID, tenant ID, and memberships.
        """
        if principal.auth_method != "entra" or not principal.mfa_verified:
            raise AuthorizationError(
                "Linking a MediConnect password requires an MFA-verified Microsoft Entra ID "
                "session."
            )
        if not principal.has_role(RoleName.DOCTOR):
            raise AuthorizationError(
                "Only Doctor accounts can enroll Doctor Portal local credentials."
            )
        if payload.new_password != payload.confirm_password:
            raise DomainValidationError("Password and confirmation password do not match.")

        user = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == principal.user_id)
        ).scalar_one_or_none()
        if user is None or user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("Doctor account is not active.")
        if not user.email:
            raise DomainValidationError("Doctor account must have a verified email address.")

        existing = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if existing is not None and existing.is_enabled:
            raise ConflictError(
                "Local password authentication is already enabled for this account."
            )

        self._hasher.ensure_valid_password(payload.new_password, email=user.email)
        now = datetime.now(UTC)
        password_hash = self._hasher.hash_password(payload.new_password)
        if existing is None:
            self._session.add(
                UserLocalCredential(
                    user_id=user.user_id,
                    password_hash=password_hash,
                    hash_algorithm=self._hasher.algorithm,
                    is_enabled=True,
                    must_change_password=False,
                    email_verified_at=now,
                    password_updated_at=now,
                )
            )
        else:
            existing.password_hash = password_hash
            existing.is_enabled = True
            existing.must_change_password = False
            existing.email_verified_at = now
            existing.password_updated_at = now
            existing.failed_login_attempts = 0
            existing.locked_until = None
            existing.updated_at = now

        self._audit(
            actor_user_id=user.user_id,
            event_type="DoctorLocalPasswordLinked",
            entity_name="UserLocalCredential",
            entity_id=str(user.user_id),
            summary="MFA-verified Entra Doctor explicitly enrolled MediConnect local password.",
            correlation_id=correlation_id,
        )
        self._session.commit()

        return DoctorLinkLocalPasswordResponse(
            email=user.email,
            entra_oid_preserved=True,
            message=(
                "MediConnect email/password sign-in is now enabled alongside Microsoft Entra ID."
            ),
        )

    def create_doctor_activation_token_and_send_email(
        self,
        *,
        user: UserAccount,
        hospital: Hospital,
        membership: HospitalMembership,
        invitation: HospitalAdminInvitation | None,
        inviter_name: str,
        invited_by_user_id: int | None,
        correlation_id: str | None = None,
    ) -> tuple[str, datetime]:
        """Issue a single-use DoctorActivation token (stored hashed) and send branded email."""
        if not self._settings.doctor_invitation_enabled:
            raise AuthorizationError("Doctor invitations are currently disabled.")
        if not user.email:
            raise DomainValidationError("Doctor email address is required for activation.")

        now = datetime.now(UTC)
        # Revoke any prior pending activation tokens for this membership
        prior_tokens = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.membership_id == membership.membership_id,
                AuthActionToken.token_type == "DoctorActivation",  # noqa: S105
                AuthActionToken.status == "Pending",
            )
        ).scalars().all()
        for old_tok in prior_tokens:
            old_tok.status = "Revoked"
            old_tok.revoked_at = now

        raw_token = generate_secure_token(32)
        expires_at = now + timedelta(minutes=self._settings.doctor_activation_token_ttl_minutes)
        self._session.add(
            AuthActionToken(
                user_id=user.user_id,
                hospital_id=hospital.hospital_id,
                membership_id=membership.membership_id,
                invitation_id=invitation.invitation_id if invitation else None,
                token_type="DoctorActivation",  # noqa: S106
                token_hash=hash_action_token(raw_token),
                target_email=user.email.strip().lower(),
                status="Pending",
                expires_at=expires_at,
                created_by_user_id=invited_by_user_id,
            )
        )
        self._session.flush()
        self._audit(
            actor_user_id=invited_by_user_id,
            event_type="DoctorActivationTokenIssued",
            entity_name="AuthActionToken",
            entity_id=str(membership.membership_id),
            summary=f"Issued single-use Doctor activation token for {hospital.hospital_code}.",
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )

        activation_url = _build_doctor_portal_link(self._settings, "/auth/activate", raw_token)
        try:
            _, send_res = self._email_service.send_template_email(
                template_key="doctor_local_activation",
                recipient_email=user.email,
                recipient_name=user.display_name,
                context={
                    "recipient_name": user.display_name,
                    "recipient_email": user.email,
                    "hospital_name": hospital.hospital_name,
                    "hospital_code": hospital.hospital_code,
                    "role_name": RoleName.DOCTOR.value,
                    "inviter_name": inviter_name,
                    "cta_url": activation_url,
                    "expires_at": expires_at,
                },
            )
            if invitation is not None:
                invitation.email_delivery_status = send_res.status
                invitation.email_provider = send_res.provider
                invitation.email_provider_message_id = send_res.message_id
                invitation.email_delivery_detail = send_res.error_detail
                invitation.email_last_attempt_at = now
                if send_res.accepted:
                    invitation.send_count = int(invitation.send_count or 0) + 1
                    invitation.last_sent_at = now
                invitation.delivery_status = (
                    "local_activation_sent" if send_res.accepted else "local_activation_pending"
                )
                invitation.delivery_detail = (
                    "MediConnect Doctor activation email queued."
                    if send_res.accepted
                    else (send_res.error_detail or "Email provider not configured; token issued.")
                )
                invitation.updated_at = now
        except Exception as exc:
            logger.warning(
                "doctor_activation_email_send_failed",
                user_id=user.user_id,
                hospital_id=hospital.hospital_id,
                exc_type=type(exc).__name__,
            )
            if invitation is not None:
                invitation.email_delivery_status = "email_failed"
                invitation.email_provider = self._email_service.provider_name
                invitation.email_delivery_detail = (
                    f"Email dispatch failed ({type(exc).__name__})."
                )
                invitation.email_last_attempt_at = now
                invitation.delivery_status = "local_activation_pending"
                invitation.delivery_detail = (
                    "Activation token issued, but email dispatch failed."
                )
                invitation.updated_at = now

        return raw_token, expires_at

    def _send_password_changed_email_best_effort(self, *, email: str, display_name: str) -> None:
        try:
            self._email_service.send_template_email(
                template_key="password_changed",
                recipient_email=email,
                recipient_name=display_name,
                context={
                    "recipient_name": display_name,
                    "recipient_email": email,
                },
            )
        except Exception as exc:
            logger.warning(
                "doctor_password_changed_email_failed",
                exc_type=type(exc).__name__,
            )
