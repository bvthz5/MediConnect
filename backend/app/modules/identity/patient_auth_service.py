"""Patient Portal local password registration, email verification, reset, and Google OAuth."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from urllib.parse import urlencode

import httpx
import jwt
from jwt import InvalidTokenError, PyJWKClient
from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email_validation import normalize_email_address
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DomainValidationError,
)
from app.core.local_jwt import (
    get_local_jwt_signing_key,
    issue_patient_local_access_token,
)
from app.core.logging import get_logger
from app.core.password_hashing import (
    PasswordHashingService,
    generate_secure_token,
    hash_action_token,
)
from app.core.token_revocation import get_token_revocation_store
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import (
    AuthActionToken,
    Role,
    UserAccount,
    UserLocalCredential,
    UserOAuthIdentity,
    UserRole,
)
from app.modules.identity.patient_auth_schemas import (
    PatientChangePasswordRequest,
    PatientChangePasswordResponse,
    PatientForgotPasswordRequest,
    PatientGenericMessageResponse,
    PatientGoogleOAuthAuthorizeResponse,
    PatientGoogleOAuthCallbackRequest,
    PatientGoogleOAuthConfigResponse,
    PatientLoginResponse,
    PatientPasswordLoginRequest,
    PatientRegisterRequest,
    PatientRegisterResponse,
    PatientResendVerificationRequest,
    PatientResetPasswordRequest,
    PatientVerifyEmailRequest,
    PatientVerifyEmailResponse,
)
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notifications.email_service import MediConnectEmailService
from app.modules.patient.models import Patient, PatientConsent
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, ConsentType, IdentityProvider

logger = get_logger(__name__)

_RATE_LOCK = threading.Lock()
_GOOGLE_STATE_LOCK = threading.Lock()
_IP_ATTEMPTS: dict[str, list[float]] = {}
_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
_GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
_GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
_GOOGLE_STATE_ISSUER = "mediconnect-patient-google-oauth-state"
_GOOGLE_STATE_TTL_SECONDS = 600

_google_jwks_client: PyJWKClient | None = None


def _get_google_jwks_client() -> PyJWKClient:
    global _google_jwks_client
    if _google_jwks_client is None:
        _google_jwks_client = PyJWKClient(_GOOGLE_JWKS_URL, cache_keys=True, lifespan=3600)
    return _google_jwks_client


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _split_full_name(full_name: str) -> tuple[str, str]:
    parts = [p for p in full_name.strip().split() if p]
    if not parts:
        return "Patient", "User"
    if len(parts) == 1:
        return parts[0][:100], "-"
    return parts[0][:100], " ".join(parts[1:])[:100]


def _check_ip_rate_limit(bucket: str, *, max_attempts: int = 20, window_seconds: int = 300) -> None:
    now = time.monotonic()
    with _RATE_LOCK:
        hits = [ts for ts in _IP_ATTEMPTS.get(bucket, []) if (now - ts) < window_seconds]
        if len(hits) >= max_attempts:
            _IP_ATTEMPTS[bucket] = hits
            raise AuthenticationError(
                "Too many authentication attempts from this network. Please wait and try again."
            )
        hits.append(now)
        _IP_ATTEMPTS[bucket] = hits


def _parse_correlation_uuid(correlation_id: str | None) -> uuid.UUID | None:
    if not correlation_id:
        return None
    try:
        return uuid.UUID(correlation_id)
    except ValueError:
        return None


class PatientAuthService:
    """Handles Patient self-registration, email verification, local login, reset, and Google."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        *,
        email_service: MediConnectEmailService | None = None,
        http_client: httpx.Client | None = None,
        jwks_client: PyJWKClient | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._hasher = PasswordHashingService(settings)
        self._email_service = email_service or MediConnectEmailService(settings)
        self._http_client = http_client
        self._jwks_client = jwks_client

    def _ensure_local_auth_enabled(self) -> None:
        if not self._settings.local_password_auth_enabled:
            raise AuthorizationError("Local password authentication is disabled.")

    def _ensure_registration_enabled(self) -> None:
        self._ensure_local_auth_enabled()
        if not self._settings.patient_registration_enabled:
            raise AuthorizationError("Self-service patient registration is currently disabled.")

    def _get_or_create_patient_role(self) -> Role:
        role = self._session.execute(
            select(Role).where(Role.role_name == RoleName.PATIENT.value)
        ).scalar_one_or_none()
        if role is None:
            role = Role(
                role_name=RoleName.PATIENT.value,
                description="MediConnect Patient",
            )
            self._session.add(role)
            self._session.flush()
        return role

    def _get_active_roles(self, user_id: int) -> set[str]:
        rows = self._session.execute(
            select(Role.role_name)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(UserRole.user_id == user_id, UserRole.is_active == True)  # noqa: E712
        ).scalars()
        return set(rows)

    def _is_onboarding_completed(self, patient: Patient | None) -> bool:
        if patient is None:
            return False
        if not self._settings.patient_onboarding_required:
            return True
        return patient.onboarding_completed_at is not None

    def _send_verification_email(
        self,
        *,
        user: UserAccount,
        raw_token: str,
        expires_at: datetime,
    ) -> None:
        if not user.email:
            return
        base_url = self._settings.patient_portal_base_url.strip().rstrip("/")
        verify_url = f"{base_url}/verify-email?token={raw_token}"
        try:
            self._email_service.send_template_email(
                template_key="patient_email_verification",
                recipient_email=user.email,
                recipient_name=user.display_name,
                context={
                    "recipient_name": user.display_name,
                    "cta_url": verify_url,
                    "expires_at": expires_at,
                },
            )
        except Exception as exc:
            logger.warning(
                "patient_verification_email_delivery_failed",
                user_id=user.user_id,
                error_type=type(exc).__name__,
            )

    def _issue_verification_token(
        self,
        *,
        user: UserAccount,
        now: datetime,
    ) -> tuple[str, datetime]:
        self._session.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.user_id == user.user_id,
                AuthActionToken.token_type == "PatientEmailVerification",  # noqa: S105
                AuthActionToken.status == "Pending",
            )
            .values(status="Revoked", revoked_at=now)
        )
        raw_token = generate_secure_token()
        expires_at = now + timedelta(
            minutes=self._settings.patient_email_verification_token_ttl_minutes
        )
        tok = AuthActionToken(
            user_id=user.user_id,
            token_type="PatientEmailVerification",  # noqa: S106
            token_hash=hash_action_token(raw_token),
            target_email=user.email or "",
            status="Pending",
            expires_at=expires_at,
            created_at=now,
        )
        self._session.add(tok)
        return raw_token, expires_at

    def register(
        self,
        payload: PatientRegisterRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientRegisterResponse:
        """Create a pending Patient account, consent record, and send verification email."""
        self._ensure_registration_enabled()
        _check_ip_rate_limit(f"patient_register:{client_ip}", max_attempts=15, window_seconds=300)

        normalized_email = normalize_email_address(payload.email)
        self._hasher.ensure_valid_password(payload.password, email=normalized_email)

        existing = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()

        require_verification = self._settings.patient_email_verification_required
        safe_message = (
            "If registration is accepted, please check your email for verification instructions."
            if require_verification
            else "Registration complete. You may now sign in."
        )
        next_step: str = "email_verification" if require_verification else "login"

        if existing is not None:
            # Never reveal existing account status publicly; silently return safe response.
            logger.info("patient_registration_duplicate_email", user_id=existing.user_id)
            return PatientRegisterResponse(
                message=safe_message,
                next_step=next_step,  # type: ignore[arg-type]
            )

        now = datetime.now(UTC)
        first_name, last_name = _split_full_name(payload.full_name)
        password_hash = self._hasher.hash_password(payload.password)

        user = UserAccount(
            identity_provider=IdentityProvider.ENTRA_EXTERNAL_ID.value,
            external_subject_id=f"local-patient:{uuid.uuid4()}",
            email=normalized_email,
            display_name=payload.full_name,
            account_status=(
                AccountStatus.PENDING.value if require_verification else AccountStatus.ACTIVE.value
            ),
            created_at=now,
        )
        self._session.add(user)
        try:
            self._session.flush()
        except IntegrityError:
            self._session.rollback()
            return PatientRegisterResponse(
                message=safe_message,
                next_step=next_step,  # type: ignore[arg-type]
            )

        patient_role = self._get_or_create_patient_role()
        self._session.add(
            UserRole(
                user_id=user.user_id,
                role_id=patient_role.role_id,
                assigned_at=now,
                is_active=True,
            )
        )
        self._session.add(
            UserLocalCredential(
                user_id=user.user_id,
                password_hash=password_hash,
                hash_algorithm="argon2id",
                is_enabled=True,
                must_change_password=False,
                email_verified_at=None if require_verification else now,
                password_updated_at=now,
                failed_login_attempts=0,
                created_at=now,
                updated_at=now,
            )
        )
        patient = Patient(
            user_id=user.user_id,
            first_name=first_name,
            last_name=last_name,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self._session.add(patient)
        self._session.flush()

        self._session.add(
            PatientConsent(
                patient_id=patient.patient_id,
                consent_type=ConsentType.PRIVACY_NOTICE.value,
                policy_version="1.0",
                is_granted=True,
                recorded_at=now,
            )
        )

        raw_token: str | None = None
        expires_at: datetime | None = None
        if require_verification:
            raw_token, expires_at = self._issue_verification_token(user=user, now=now)

        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientRegistered",
                entity_name="Patient",
                entity_id=str(patient.patient_id),
                event_summary="Self-service patient account registered.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()

        if require_verification and raw_token is not None and expires_at is not None:
            self._send_verification_email(user=user, raw_token=raw_token, expires_at=expires_at)

        logger.info("patient_registered", user_id=user.user_id, patient_id=patient.patient_id)
        return PatientRegisterResponse(
            message=safe_message,
            next_step=next_step,  # type: ignore[arg-type]
        )

    def verify_email(
        self,
        payload: PatientVerifyEmailRequest,
        *,
        correlation_id: str | None = None,
    ) -> PatientVerifyEmailResponse:
        """Consume a single-use email verification token and activate the Patient account."""
        self._ensure_local_auth_enabled()
        token_hash = hash_action_token(payload.token.strip())
        tok = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "PatientEmailVerification",  # noqa: S105
            )
        ).scalar_one_or_none()
        if tok is None:
            raise AuthenticationError("Invalid or expired email verification link.")

        now = datetime.now(UTC)
        user = self._session.get(UserAccount, tok.user_id)
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == tok.user_id)
        ).scalar_one_or_none()
        if user is None or cred is None:
            raise AuthenticationError("Invalid or expired email verification link.")

        if tok.status == "Consumed" and cred.email_verified_at is not None:
            return PatientVerifyEmailResponse(
                status="already_verified",
                message="Your email address is already verified. You can sign in now.",
            )
        if tok.status != "Pending":
            raise AuthenticationError("This verification link is no longer valid.")
        if _as_utc(tok.expires_at) <= now:
            tok.status = "Expired"
            self._session.commit()
            raise AuthenticationError(
                "This verification link has expired. Please request a new verification email."
            )

        updated = cast(
            CursorResult[Any],
            self._session.execute(
                update(AuthActionToken)
                .where(
                    AuthActionToken.token_id == tok.token_id,
                    AuthActionToken.status == "Pending",
                    AuthActionToken.consumed_at.is_(None),
                )
                .values(status="Consumed", consumed_at=now)
            ),
        )
        if updated.rowcount != 1:
            raise AuthenticationError("This verification link has already been used.")

        user.account_status = AccountStatus.ACTIVE.value
        cred.email_verified_at = now
        cred.updated_at = now

        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientEmailVerified",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient verified email address.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()
        logger.info("patient_email_verified", user_id=user.user_id)
        return PatientVerifyEmailResponse(
            status="verified",
            message="Email verified successfully! You can now sign in to MediConnect.",
        )

    def resend_verification(
        self,
        payload: PatientResendVerificationRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientGenericMessageResponse:
        """Resend email verification link with cooldown and rate limiting."""
        self._ensure_local_auth_enabled()
        _check_ip_rate_limit(f"patient_resend:{client_ip}", max_attempts=10, window_seconds=300)

        normalized_email = normalize_email_address(payload.email)
        generic_msg = (
            "If an unverified patient account exists for this email, a new verification link "
            "has been sent."
        )
        user = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()
        if user is None:
            return PatientGenericMessageResponse(status="sent", message=generic_msg)

        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None or cred.email_verified_at is not None:
            return PatientGenericMessageResponse(status="sent", message=generic_msg)

        now = datetime.now(UTC)
        latest_tok = self._session.execute(
            select(AuthActionToken)
            .where(
                AuthActionToken.user_id == user.user_id,
                AuthActionToken.token_type == "PatientEmailVerification",  # noqa: S105
                AuthActionToken.status == "Pending",
            )
            .order_by(AuthActionToken.created_at.desc())
        ).scalar_one_or_none()

        cooldown = self._settings.patient_email_resend_cooldown_seconds
        if latest_tok is not None and cooldown > 0:
            elapsed = (now - _as_utc(latest_tok.created_at)).total_seconds()
            if elapsed < cooldown:
                wait_seconds = int(cooldown - elapsed) + 1
                raise DomainValidationError(
                    f"Please wait {wait_seconds} seconds before requesting another email.",
                    error_code="VERIFICATION_RESEND_COOLDOWN",
                )

        raw_token, expires_at = self._issue_verification_token(user=user, now=now)
        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientVerificationResent",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient verification email resent.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()
        self._send_verification_email(user=user, raw_token=raw_token, expires_at=expires_at)
        return PatientGenericMessageResponse(status="sent", message=generic_msg)

    def login_with_password(
        self,
        payload: PatientPasswordLoginRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientLoginResponse:
        """Authenticate a Patient using email and password."""
        self._ensure_local_auth_enabled()
        _check_ip_rate_limit(f"patient_login:{client_ip}", max_attempts=20, window_seconds=300)

        normalized_email = normalize_email_address(payload.email)
        user = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()

        if user is None:
            raise AuthenticationError("Invalid email or password.")

        roles = self._get_active_roles(user.user_id)
        if RoleName.PATIENT.value not in roles:
            raise AuthenticationError("Invalid email or password.")

        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None or not cred.is_enabled:
            raise AuthenticationError("Invalid email or password.")

        now = datetime.now(UTC)
        if cred.locked_until is not None and _as_utc(cred.locked_until) > now:
            raise AuthenticationError(
                "Account temporarily locked due to too many failed attempts. Try again later."
            )

        if not self._hasher.verify_password(cred.password_hash, payload.password):
            cred.failed_login_attempts += 1
            cred.last_failed_login_at = now
            if cred.failed_login_attempts >= self._settings.auth_login_max_attempts:
                cred.locked_until = now + timedelta(
                    minutes=self._settings.auth_login_lockout_minutes
                )
            cred.updated_at = now
            self._session.commit()
            raise AuthenticationError("Invalid email or password.")

        if (
            self._settings.patient_email_verification_required
            and cred.email_verified_at is None
        ):
            raise AuthenticationError(
                "Please verify your email address before signing in.",
                error_code="EMAIL_NOT_VERIFIED",
            )

        if user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("This patient account is not active.")

        patient = self._session.execute(
            select(Patient).where(Patient.user_id == user.user_id)
        ).scalar_one_or_none()
        if patient is None or not patient.is_active:
            raise AuthorizationError("Patient profile is not active.")

        cred.failed_login_attempts = 0
        cred.locked_until = None
        cred.last_login_at = now
        cred.updated_at = now

        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientLoginSucceeded",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient signed in with email and password.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()

        token, expires_in = issue_patient_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="local_password",
        )
        return PatientLoginResponse(
            access_token=token,
            expires_in=expires_in,
            user_id=user.user_id,
            patient_id=patient.patient_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="local_password",
            onboarding_completed=self._is_onboarding_completed(patient),
        )

    def request_password_reset(
        self,
        payload: PatientForgotPasswordRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientGenericMessageResponse:
        """Issue a single-use password reset token and email it if a local Patient exists."""
        self._ensure_local_auth_enabled()
        _check_ip_rate_limit(f"patient_forgot:{client_ip}", max_attempts=10, window_seconds=300)

        normalized_email = normalize_email_address(payload.email)
        generic_msg = (
            "If a Patient account exists for this email address, password reset instructions "
            "have been sent."
        )
        user = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()
        if user is None or user.account_status != AccountStatus.ACTIVE.value:
            return PatientGenericMessageResponse(status="sent", message=generic_msg)

        roles = self._get_active_roles(user.user_id)
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if RoleName.PATIENT.value not in roles or cred is None or not cred.is_enabled:
            return PatientGenericMessageResponse(status="sent", message=generic_msg)

        now = datetime.now(UTC)
        self._session.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.user_id == user.user_id,
                AuthActionToken.token_type == "PasswordReset",  # noqa: S105
                AuthActionToken.status == "Pending",
            )
            .values(status="Revoked", revoked_at=now)
        )

        raw_token = generate_secure_token()
        expires_at = now + timedelta(minutes=self._settings.password_reset_token_ttl_minutes)
        self._session.add(
            AuthActionToken(
                user_id=user.user_id,
                token_type="PasswordReset",  # noqa: S106
                token_hash=hash_action_token(raw_token),
                target_email=normalized_email,
                status="Pending",
                expires_at=expires_at,
                created_at=now,
            )
        )
        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientPasswordResetRequested",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient password reset requested.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()

        base_url = self._settings.patient_portal_base_url.strip().rstrip("/")
        reset_url = f"{base_url}/reset-password?token={raw_token}"
        try:
            self._email_service.send_template_email(
                template_key="patient_password_reset",
                recipient_email=normalized_email,
                recipient_name=user.display_name,
                context={
                    "recipient_name": user.display_name,
                    "cta_url": reset_url,
                    "expires_at": expires_at,
                },
            )
        except Exception as exc:
            logger.warning(
                "patient_password_reset_email_failed",
                user_id=user.user_id,
                error_type=type(exc).__name__,
            )

        return PatientGenericMessageResponse(status="sent", message=generic_msg)

    def reset_password(
        self,
        payload: PatientResetPasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> PatientGenericMessageResponse:
        """Validate a single-use PasswordReset token and update the Patient's password."""
        self._ensure_local_auth_enabled()
        if payload.new_password != payload.confirm_password:
            raise DomainValidationError("New password and confirmation password do not match.")

        token_hash = hash_action_token(payload.token.strip())
        tok = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "PasswordReset",  # noqa: S105
            )
        ).scalar_one_or_none()
        if tok is None or tok.status != "Pending":
            raise AuthenticationError("Invalid or expired password reset link.")

        now = datetime.now(UTC)
        if _as_utc(tok.expires_at) <= now:
            tok.status = "Expired"
            self._session.commit()
            raise AuthenticationError("This password reset link has expired.")

        user = self._session.get(UserAccount, tok.user_id)
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == tok.user_id)
        ).scalar_one_or_none()
        if user is None or cred is None or RoleName.PATIENT.value not in self._get_active_roles(
            user.user_id
        ):
            raise AuthenticationError("Invalid or expired password reset link.")

        self._hasher.ensure_valid_password(payload.new_password, email=user.email)

        updated = cast(
            CursorResult[Any],
            self._session.execute(
                update(AuthActionToken)
                .where(
                    AuthActionToken.token_id == tok.token_id,
                    AuthActionToken.status == "Pending",
                    AuthActionToken.consumed_at.is_(None),
                )
                .values(status="Consumed", consumed_at=now)
            ),
        )
        if updated.rowcount != 1:
            raise AuthenticationError("This password reset link has already been used.")

        cred.password_hash = self._hasher.hash_password(payload.new_password)
        cred.failed_login_attempts = 0
        cred.locked_until = None
        cred.must_change_password = False
        cred.password_updated_at = now
        cred.updated_at = now

        get_token_revocation_store().revoke_subject(f"local-user:{user.user_id}")
        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientPasswordResetCompleted",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient password reset completed.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()

        if user.email:
            try:
                self._email_service.send_template_email(
                    template_key="patient_password_changed",
                    recipient_email=user.email,
                    recipient_name=user.display_name,
                    context={"recipient_name": user.display_name},
                )
            except Exception as exc:
                logger.warning(
                    "patient_password_changed_email_failed",
                    user_id=user.user_id,
                    error_type=type(exc).__name__,
                )

        return PatientGenericMessageResponse(
            status="password_reset",
            message="Your password has been reset. Please sign in with your new password.",
        )

    def change_password(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientChangePasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> PatientChangePasswordResponse:
        """Change password for an authenticated Patient."""
        self._ensure_local_auth_enabled()
        if payload.new_password != payload.confirm_password:
            raise DomainValidationError("New password and confirmation password do not match.")

        user = self._session.get(UserAccount, principal.user_id)
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == principal.user_id)
        ).scalar_one_or_none()
        if user is None or cred is None or not cred.is_enabled:
            raise AuthorizationError("Local password credential is not enabled.")
        if not self._hasher.verify_password(cred.password_hash, payload.current_password):
            raise AuthenticationError("Current password is incorrect.")

        self._hasher.ensure_valid_password(payload.new_password, email=user.email)
        now = datetime.now(UTC)
        cred.password_hash = self._hasher.hash_password(payload.new_password)
        cred.password_updated_at = now
        cred.updated_at = now

        get_token_revocation_store().revoke_subject(f"local-user:{user.user_id}")
        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientPasswordChanged",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient changed password.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()

        token, expires_in = issue_patient_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            auth_method="local_password",
            min_iat=now.timestamp(),
        )
        return PatientChangePasswordResponse(
            access_token=token,
            expires_in=expires_in,
            message="Password updated successfully.",
        )

    def get_google_config(self) -> PatientGoogleOAuthConfigResponse:
        """Expose whether Google OAuth 2.0 is configured for Patient Portal login."""
        return PatientGoogleOAuthConfigResponse(
            enabled=self._settings.is_patient_google_oauth_configured
        )

    def create_google_authorize_url(self) -> PatientGoogleOAuthAuthorizeResponse:
        """Generate an authorization-code URL with signed HMAC state and nonce."""
        if not self._settings.is_patient_google_oauth_configured:
            raise DomainValidationError(
                "Google OAuth is not configured for the Patient Portal.",
                error_code="GOOGLE_OAUTH_NOT_CONFIGURED",
            )
        now = datetime.now(UTC)
        nonce = secrets.token_urlsafe(24)
        state_jti = str(uuid.uuid4())
        state_claims = {
            "iss": _GOOGLE_STATE_ISSUER,
            "jti": state_jti,
            "nonce": nonce,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=_GOOGLE_STATE_TTL_SECONDS)).timestamp()),
        }
        state = jwt.encode(
            state_claims,
            get_local_jwt_signing_key(self._settings),
            algorithm="HS256",
        )
        params = urlencode(
            {
                "client_id": self._settings.google_client_id.strip(),
                "redirect_uri": self._settings.resolved_google_patient_redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "prompt": "select_account",
            }
        )
        return PatientGoogleOAuthAuthorizeResponse(
            authorize_url=f"{_GOOGLE_AUTH_URL}?{params}",
            state=state,
        )

    def handle_google_callback(
        self,
        payload: PatientGoogleOAuthCallbackRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientLoginResponse:
        """Exchange Google auth code, verify ID token, link registered Patient, and issue JWT."""
        if not self._settings.is_patient_google_oauth_configured:
            raise DomainValidationError(
                "Google OAuth is not configured for the Patient Portal.",
                error_code="GOOGLE_OAUTH_NOT_CONFIGURED",
            )
        _check_ip_rate_limit(f"patient_google:{client_ip}")

        signing_key = get_local_jwt_signing_key(self._settings)
        try:
            state_claims: dict[str, Any] = jwt.decode(
                payload.state,
                key=signing_key,
                algorithms=["HS256"],
                issuer=_GOOGLE_STATE_ISSUER,
                options={"require": ["exp", "iss", "jti", "nonce"], "verify_exp": True},
            )
        except InvalidTokenError as exc:
            raise AuthenticationError("Invalid or expired Google OAuth state.") from exc

        state_jti = str(state_claims.get("jti") or "")
        expected_nonce = str(state_claims.get("nonce") or "")
        revocation_store = get_token_revocation_store()
        with _GOOGLE_STATE_LOCK:
            if revocation_store.is_token_revoked(payload.state, jti=state_jti):
                raise AuthenticationError("Google OAuth state has already been consumed.")
            revocation_store.revoke_token(
                payload.state,
                jti=state_jti,
                expires_at=(
                    datetime.now(UTC) + timedelta(seconds=_GOOGLE_STATE_TTL_SECONDS)
                ).timestamp(),
            )

        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            token_resp = client.post(
                _GOOGLE_TOKEN_URL,
                data={
                    "code": payload.code,
                    "client_id": self._settings.google_client_id.strip(),
                    "client_secret": (self._settings.google_client_secret or "").strip(),
                    "redirect_uri": self._settings.resolved_google_patient_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
        except httpx.HTTPError as exc:
            raise AuthenticationError("Failed to contact Google OAuth token endpoint.") from exc
        finally:
            if client_owned:
                client.close()

        if token_resp.status_code != 200:
            raise AuthenticationError("Google authorization code exchange failed.")
        token_data = token_resp.json()
        raw_id_token = token_data.get("id_token")
        if not isinstance(raw_id_token, str) or not raw_id_token.strip():
            raise AuthenticationError("Google response did not include an ID token.")

        jwks = self._jwks_client or _get_google_jwks_client()
        try:
            signing = jwks.get_signing_key_from_jwt(raw_id_token)
            id_claims: dict[str, Any] = jwt.decode(
                raw_id_token,
                key=signing.key,
                algorithms=["RS256"],
                audience=self._settings.google_client_id.strip(),
                options={"require": ["exp", "iss", "aud", "sub"], "verify_exp": True},
            )
        except Exception as exc:
            raise AuthenticationError("Google ID token verification failed.") from exc

        if id_claims.get("iss") not in _GOOGLE_ISSUERS:
            raise AuthenticationError("Google ID token issuer is invalid.")
        if id_claims.get("nonce") != expected_nonce:
            raise AuthenticationError("Google ID token nonce mismatch.")
        if id_claims.get("email_verified") is not True:
            raise AuthenticationError("Your Google account email must be verified.")

        google_sub = str(id_claims.get("sub") or "").strip()
        raw_email = str(id_claims.get("email") or "").strip()
        normalized_email = normalize_email_address(raw_email)
        if not google_sub or not normalized_email:
            raise AuthenticationError("Google ID token is missing required identity claims.")

        now = datetime.now(UTC)
        oauth_link = self._session.execute(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.provider == "Google",
                UserOAuthIdentity.provider_subject == google_sub,
            )
        ).scalar_one_or_none()

        if oauth_link is not None:
            user = self._session.get(UserAccount, oauth_link.user_id)
            if user is None:
                raise AuthorizationError("Linked patient account was not found.")
        else:
            user = self._session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == IdentityProvider.ENTRA_EXTERNAL_ID.value,
                    func.lower(UserAccount.email) == normalized_email,
                )
            ).scalar_one_or_none()
            if user is None:
                raise AuthorizationError(
                    "No registered Patient account exists for this Google email. "
                    "Please create a MediConnect patient account first."
                )
            if user.account_status != AccountStatus.ACTIVE.value:
                raise AuthorizationError(
                    "Please verify your email address to activate your patient account "
                    "before signing in with Google."
                )
            existing_user_google = self._session.execute(
                select(UserOAuthIdentity).where(
                    UserOAuthIdentity.user_id == user.user_id,
                    UserOAuthIdentity.provider == "Google",
                )
            ).scalar_one_or_none()
            if (
                existing_user_google is not None
                and existing_user_google.provider_subject != google_sub
            ):
                raise AuthorizationError(
                    "A different Google account is already linked to this patient account."
                )

        roles = self._get_active_roles(user.user_id)
        if RoleName.PATIENT.value not in roles:
            raise AuthorizationError("This account is not authorized as a Patient.")
        if user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("This patient account is not active.")

        patient = self._session.execute(
            select(Patient).where(Patient.user_id == user.user_id)
        ).scalar_one_or_none()
        if patient is None or not patient.is_active:
            raise AuthorizationError("Patient profile is not active.")

        if oauth_link is None:
            oauth_link = UserOAuthIdentity(
                user_id=user.user_id,
                provider="Google",
                provider_subject=google_sub,
                verified_email=normalized_email,
                email_verified_at=now,
                linked_at=now,
                last_login_at=now,
            )
            self._session.add(oauth_link)
        else:
            oauth_link.last_login_at = now

        self._session.add(
            AuditEvent(
                actor_user_id=user.user_id,
                event_type="PatientGoogleLoginSucceeded",
                entity_name="UserAccount",
                entity_id=str(user.user_id),
                event_summary="Patient signed in with Google OAuth.",
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
        )
        self._session.commit()

        token, expires_in = issue_patient_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="google_oauth",
        )
        return PatientLoginResponse(
            access_token=token,
            expires_in=expires_in,
            user_id=user.user_id,
            patient_id=patient.patient_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="google_oauth",
            onboarding_completed=self._is_onboarding_completed(patient),
        )
