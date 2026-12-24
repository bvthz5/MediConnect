"""HospitalAdmin local password activation, login, password reset, and Google OAuth service."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import InvalidTokenError, PyJWKClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email_validation import normalize_email_address
from app.core.exceptions import AuthenticationError, AuthorizationError, DomainValidationError
from app.core.local_jwt import (
    get_local_jwt_signing_key,
    issue_hospital_admin_local_access_token,
)
from app.core.logging import get_logger
from app.core.password_hashing import (
    PasswordHashingService,
    generate_secure_token,
    hash_action_token,
)
from app.core.token_revocation import get_token_revocation_store
from app.modules.audit.models import AuditEvent
from app.modules.hospital.models import Hospital, HospitalAdminInvitation, HospitalMembership
from app.modules.identity.hospital_admin_auth_schemas import (
    GoogleOAuthAuthorizeResponse,
    GoogleOAuthCallbackRequest,
    GoogleOAuthConfigResponse,
    HospitalAdminActivateAccountRequest,
    HospitalAdminActivateAccountResponse,
    HospitalAdminActivationStatusResponse,
    HospitalAdminAuthLoginResponse,
    HospitalAdminChangePasswordRequest,
    HospitalAdminChangePasswordResponse,
    HospitalAdminForgotPasswordRequest,
    HospitalAdminGenericMessageResponse,
    HospitalAdminPasswordLoginRequest,
    HospitalAdminResetPasswordRequest,
)
from app.modules.identity.models import (
    AuthActionToken,
    Role,
    UserAccount,
    UserLocalCredential,
    UserOAuthIdentity,
    UserRole,
)
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notifications.email_service import MediConnectEmailService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

logger = get_logger(__name__)

_RATE_LOCK = threading.Lock()
_GOOGLE_STATE_LOCK = threading.Lock()
_IP_ATTEMPTS: dict[str, list[float]] = {}
_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
_GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
_GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
_GOOGLE_STATE_ISSUER = "mediconnect-google-oauth-state"
_GOOGLE_STATE_TTL_SECONDS = 600

_google_jwks_client: PyJWKClient | None = None


def _get_google_jwks_client() -> PyJWKClient:
    global _google_jwks_client
    if _google_jwks_client is None:
        _google_jwks_client = PyJWKClient(_GOOGLE_JWKS_URL, cache_keys=True, lifespan=3600)
    return _google_jwks_client


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local[0]}***@{domain}"
    return f"{local[:2]}***@{domain}"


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


class HospitalAdminAuthService:
    """Handles HospitalAdmin local-password lifecycle and Google OAuth 2.0 authentication."""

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
        self._email_service = email_service or MediConnectEmailService(settings=settings)
        self._hasher = PasswordHashingService(settings=settings)
        self._http_client = http_client
        self._jwks_client = jwks_client

    def _ensure_local_auth_enabled(self) -> None:
        if not self._settings.local_password_auth_enabled:
            raise AuthorizationError(
                "MediConnect local password authentication is disabled in this environment."
            )

    def _get_active_roles(self, user_id: int) -> set[str]:
        rows = self._session.execute(
            select(Role.role_name)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(UserRole.user_id == user_id, UserRole.is_active == True)  # noqa: E712
        ).scalars().all()
        return set(rows)

    def _has_active_hospital_admin_membership(self, user_id: int) -> bool:
        row = self._session.execute(
            select(HospitalMembership.membership_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .where(
                HospitalMembership.user_id == user_id,
                Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                HospitalMembership.is_active == True,  # noqa: E712
                Hospital.hospital_status == "Active",
            )
            .limit(1)
        ).first()
        return row is not None

    def _record_audit(
        self,
        *,
        actor_user_id: int | None,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        summary: str,
        hospital_id: int | None = None,
        correlation_id: str | None = None,
    ) -> None:
        if hospital_id is None:
            return
        parsed_corr: uuid.UUID | None = None
        if correlation_id:
            try:
                parsed_corr = uuid.UUID(str(correlation_id).strip())
            except ValueError:
                parsed_corr = None
        self._session.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                hospital_id=hospital_id,
                event_type=event_type[:60],
                entity_name=entity_name[:128],
                entity_id=entity_id[:80] if entity_id else None,
                event_summary=summary[:500],
                correlation_id=parsed_corr,
            )
        )

    def get_activation_status(self, raw_token: str) -> HospitalAdminActivationStatusResponse:
        """Validate a HospitalAdmin activation token without consuming it."""
        self._ensure_local_auth_enabled()
        token_hash = hash_action_token(raw_token)
        token_row = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "HospitalAdminActivation",  # noqa: S105
            )
        ).scalar_one_or_none()
        if token_row is None:
            return HospitalAdminActivationStatusResponse(
                status="invalid",
                detail="This activation link is invalid or has already been replaced.",
            )
        if token_row.status == "Consumed" or token_row.consumed_at is not None:
            return HospitalAdminActivationStatusResponse(
                status="consumed",
                detail=(
                    "This Hospital Administrator account has already been activated. "
                    "Sign in to continue."
                ),
            )
        if token_row.status == "Revoked" or token_row.revoked_at is not None:
            return HospitalAdminActivationStatusResponse(
                status="revoked",
                detail="This invitation has been revoked. Contact a Platform SuperAdmin.",
            )
        now = datetime.now(UTC)
        if token_row.status == "Expired" or _as_utc(token_row.expires_at) <= now:
            return HospitalAdminActivationStatusResponse(
                status="expired",
                expires_at=_as_utc(token_row.expires_at),
                detail="This activation link has expired. Ask a Platform SuperAdmin to resend it.",
            )

        user = self._session.get(UserAccount, token_row.user_id)
        hospital = (
            self._session.get(Hospital, token_row.hospital_id)
            if token_row.hospital_id is not None
            else None
        )
        return HospitalAdminActivationStatusResponse(
            status="valid",
            email_masked=_mask_email(token_row.target_email),
            hospital_name=hospital.hospital_name if hospital is not None else None,
            admin_name=user.display_name if user is not None else None,
            expires_at=_as_utc(token_row.expires_at),
            detail="Activation link is valid. Create your password to activate your account.",
        )

    def activate_hospital_admin_account(
        self,
        payload: HospitalAdminActivateAccountRequest,
        *,
        correlation_id: str | None = None,
    ) -> HospitalAdminActivateAccountResponse:
        """Consume a single-use activation token, set Argon2id password, and activate membership."""
        self._ensure_local_auth_enabled()
        if not payload.accept_terms:
            raise DomainValidationError("You must accept the MediConnect administrator terms.")
        if payload.password != payload.confirm_password:
            raise DomainValidationError("Password and confirmation password do not match.")

        token_hash = hash_action_token(payload.token)
        token_row = self._session.execute(
            select(AuthActionToken)
            .where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "HospitalAdminActivation",  # noqa: S105
            )
            .with_for_update()
        ).scalar_one_or_none()
        if token_row is None:
            raise DomainValidationError("Activation link is invalid or unrecognized.")
        if token_row.status == "Consumed" or token_row.consumed_at is not None:
            raise DomainValidationError(
                "This activation link has already been used. Please sign in instead."
            )
        if token_row.status == "Revoked" or token_row.revoked_at is not None:
            raise DomainValidationError("This activation link has been revoked.")

        now = datetime.now(UTC)
        if token_row.status == "Expired" or _as_utc(token_row.expires_at) <= now:
            token_row.status = "Expired"
            self._session.commit()
            raise DomainValidationError(
                "This activation link has expired. Ask a Platform SuperAdmin to resend it."
            )

        user = self._session.get(UserAccount, token_row.user_id)
        if user is None:
            raise DomainValidationError("Associated user account could not be found.")
        if user.account_status in (
            AccountStatus.SUSPENDED.value,
            AccountStatus.DEPROVISIONED.value,
        ):
            raise AuthorizationError("This account is suspended or deprovisioned.")

        self._hasher.ensure_valid_password(payload.password, email=user.email)

        password_hash = self._hasher.hash_password(payload.password)
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None:
            cred = UserLocalCredential(
                user_id=user.user_id,
                password_hash=password_hash,
                hash_algorithm="argon2id",
                is_enabled=True,
                must_change_password=False,
                email_verified_at=now,
                password_updated_at=now,
            )
            self._session.add(cred)
        else:
            cred.password_hash = password_hash
            cred.hash_algorithm = "argon2id"
            cred.is_enabled = True
            cred.must_change_password = False
            cred.email_verified_at = now
            cred.password_updated_at = now
            cred.failed_login_attempts = 0
            cred.locked_until = None
            cred.updated_at = now

        user.account_status = AccountStatus.ACTIVE.value
        hospital_name: str | None = None
        if token_row.membership_id is not None:
            membership = self._session.get(HospitalMembership, token_row.membership_id)
            if membership is not None:
                membership.is_active = True
                hospital = self._session.get(Hospital, membership.hospital_id)
                hospital_name = hospital.hospital_name if hospital is not None else None
        if token_row.invitation_id is not None:
            inv = self._session.get(HospitalAdminInvitation, token_row.invitation_id)
            if inv is not None and inv.revoked_at is None:
                inv.invitation_status = "Accepted"
                inv.delivery_status = "membership_active"
                inv.redeemed_at = now

        token_row.status = "Consumed"
        token_row.consumed_at = now

        self._record_audit(
            actor_user_id=user.user_id,
            event_type="HospitalAdminAccountActivated",
            entity_name="UserAccount",
            entity_id=str(user.user_id),
            summary="HospitalAdmin activated account via single-use SMTP activation token.",
            hospital_id=token_row.hospital_id,
            correlation_id=correlation_id,
        )
        self._session.commit()
        logger.info("hospital_admin_account_activated", user_id=user.user_id)
        return HospitalAdminActivateAccountResponse(
            status="activated",
            email=user.email or token_row.target_email,
            hospital_name=hospital_name,
            message="Your Hospital Administrator account is active. You can now sign in.",
        )

    def login_with_password(
        self,
        payload: HospitalAdminPasswordLoginRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> HospitalAdminAuthLoginResponse:
        """Authenticate an active HospitalAdmin with normalized email and Argon2id password."""
        self._ensure_local_auth_enabled()
        _check_ip_rate_limit(f"ha_login:{client_ip}")
        normalized_email = normalize_email_address(payload.email)
        invalid_msg = "Invalid email address or password."

        user = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()
        if user is None:
            raise AuthenticationError(invalid_msg)

        roles = self._get_active_roles(user.user_id)
        if RoleName.SUPER_ADMIN.value in roles:
            raise AuthorizationError(
                "Platform SuperAdmin accounts must sign in with Microsoft Entra ID and MFA."
            )
        if RoleName.HOSPITAL_ADMIN.value not in roles:
            raise AuthenticationError(invalid_msg)

        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None or not cred.is_enabled:
            raise AuthenticationError(invalid_msg)

        now = datetime.now(UTC)
        if cred.locked_until is not None and _as_utc(cred.locked_until) > now:
            raise AuthenticationError(
                "Account is temporarily locked due to repeated failed sign-in attempts. "
                "Please wait and try again or reset your password."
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
            raise AuthenticationError(invalid_msg)

        if user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError(
                "Your administrator account is not active yet. "
                "Check your activation email or contact support."
            )
        if not self._has_active_hospital_admin_membership(user.user_id):
            raise AuthorizationError(
                "No active hospital administrator membership is assigned to this account."
            )

        cred.failed_login_attempts = 0
        cred.locked_until = None
        cred.last_login_at = now
        cred.updated_at = now
        self._session.commit()

        token, expires_in = issue_hospital_admin_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="local_password",
            must_change_password=cred.must_change_password,
        )
        logger.info("hospital_admin_local_login_succeeded", user_id=user.user_id)
        return HospitalAdminAuthLoginResponse(
            access_token=token,
            expires_in=expires_in,
            must_change_password=cred.must_change_password,
            user_id=user.user_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="local_password",
        )

    def request_password_reset(
        self,
        payload: HospitalAdminForgotPasswordRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> HospitalAdminGenericMessageResponse:
        """Issue a single-use password reset link via SMTP without disclosing account existence."""
        self._ensure_local_auth_enabled()
        _check_ip_rate_limit(f"ha_forgot:{client_ip}", max_attempts=10, window_seconds=300)
        generic = HospitalAdminGenericMessageResponse(
            status="accepted",
            message=(
                "If an active Hospital Administrator account exists for that email address, "
                "a password reset link has been sent."
            ),
        )
        normalized_email = normalize_email_address(payload.email)
        user = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.email) == normalized_email,
            )
        ).scalar_one_or_none()
        if user is None or user.account_status != AccountStatus.ACTIVE.value:
            return generic

        roles = self._get_active_roles(user.user_id)
        if RoleName.SUPER_ADMIN.value in roles or RoleName.HOSPITAL_ADMIN.value not in roles:
            return generic

        now = datetime.now(UTC)
        # Supersede prior pending password resets
        prior_tokens = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.user_id == user.user_id,
                AuthActionToken.token_type == "PasswordReset",  # noqa: S105
                AuthActionToken.status == "Pending",
            )
        ).scalars().all()
        for t in prior_tokens:
            t.status = "Revoked"
            t.revoked_at = now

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
                created_by_user_id=user.user_id,
            )
        )
        self._session.commit()

        reset_url = (
            f"{self._settings.resolved_admin_portal_base_url}/reset-password?token={raw_token}"
        )
        self._email_service.send_template_email(
            template_key="password_reset",
            recipient_email=normalized_email,
            recipient_name=user.display_name,
            context={
                "recipient_name": user.display_name,
                "recipient_email": normalized_email,
                "role_name": "HospitalAdmin",
                "cta_url": reset_url,
                "expires_at": expires_at,
                "portal_base_url": self._settings.resolved_admin_portal_base_url,
            },
            idempotency_key=f"ha-reset-{user.user_id}-{int(now.timestamp())}",
        )
        return generic

    def reset_password(
        self,
        payload: HospitalAdminResetPasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> HospitalAdminGenericMessageResponse:
        """Consume a single-use PasswordReset token, update Argon2id hash, and revoke sessions."""
        self._ensure_local_auth_enabled()
        if payload.new_password != payload.confirm_password:
            raise DomainValidationError("New password and confirmation password do not match.")

        token_hash = hash_action_token(payload.token)
        token_row = self._session.execute(
            select(AuthActionToken)
            .where(
                AuthActionToken.token_hash == token_hash,
                AuthActionToken.token_type == "PasswordReset",  # noqa: S105
            )
            .with_for_update()
        ).scalar_one_or_none()
        if token_row is None:
            raise DomainValidationError("Password reset link is invalid.")
        if token_row.status != "Pending" or token_row.consumed_at is not None:
            raise DomainValidationError("Password reset link has already been used or revoked.")
        now = datetime.now(UTC)
        if _as_utc(token_row.expires_at) <= now:
            token_row.status = "Expired"
            self._session.commit()
            raise DomainValidationError("Password reset link has expired. Request a new one.")

        user = self._session.get(UserAccount, token_row.user_id)
        if user is None or user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("Account is not active.")

        self._hasher.ensure_valid_password(payload.new_password, email=user.email)

        new_hash = self._hasher.hash_password(payload.new_password)
        cred = self._session.execute(
            select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
        ).scalar_one_or_none()
        if cred is None:
            cred = UserLocalCredential(
                user_id=user.user_id,
                password_hash=new_hash,
                hash_algorithm="argon2id",
                is_enabled=True,
                must_change_password=False,
                email_verified_at=now,
                password_updated_at=now,
            )
            self._session.add(cred)
        else:
            cred.password_hash = new_hash
            cred.is_enabled = True
            cred.must_change_password = False
            cred.password_updated_at = now
            cred.failed_login_attempts = 0
            cred.locked_until = None
            cred.updated_at = now

        token_row.status = "Consumed"
        token_row.consumed_at = now
        self._session.commit()

        # Revoke all existing local/Google sessions for this user
        get_token_revocation_store().revoke_subject(f"local-user:{user.user_id}")
        if user.email:
            self._email_service.send_template_email(
                template_key="password_changed",
                recipient_email=user.email,
                recipient_name=user.display_name,
                context={
                    "recipient_name": user.display_name,
                    "recipient_email": user.email,
                    "role_name": "HospitalAdmin",
                    "portal_base_url": self._settings.resolved_admin_portal_base_url,
                },
                idempotency_key=f"ha-pwchanged-{user.user_id}-{int(now.timestamp())}",
            )
        return HospitalAdminGenericMessageResponse(
            status="password_reset",
            message="Your password has been reset. Please sign in with your new password.",
        )

    def change_password(
        self,
        principal: AuthenticatedPrincipal,
        payload: HospitalAdminChangePasswordRequest,
        *,
        correlation_id: str | None = None,
    ) -> HospitalAdminChangePasswordResponse:
        """Change password for an authenticated HospitalAdmin."""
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
        cred.must_change_password = False
        cred.password_updated_at = now
        cred.updated_at = now
        self._session.commit()

        token, expires_in = issue_hospital_admin_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            auth_method="local_password",
            must_change_password=False,
            min_iat=now.timestamp(),
        )
        return HospitalAdminChangePasswordResponse(
            access_token=token,
            expires_in=expires_in,
            must_change_password=False,
            message="Password updated successfully.",
        )

    def get_google_config(self) -> GoogleOAuthConfigResponse:
        """Expose whether Google OAuth 2.0 is configured for HospitalAdmin login."""
        return GoogleOAuthConfigResponse(enabled=self._settings.is_google_oauth_configured)

    def create_google_authorize_url(self) -> GoogleOAuthAuthorizeResponse:
        """Generate an authorization-code URL with signed HMAC state and nonce."""
        if not self._settings.is_google_oauth_configured:
            raise DomainValidationError(
                "Google OAuth is not configured for this environment.",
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
                "redirect_uri": self._settings.google_redirect_uri.strip(),
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "prompt": "select_account",
            }
        )
        return GoogleOAuthAuthorizeResponse(
            authorize_url=f"{_GOOGLE_AUTH_URL}?{params}",
            state=state,
        )

    def handle_google_callback(
        self,
        payload: GoogleOAuthCallbackRequest,
        *,
        client_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> HospitalAdminAuthLoginResponse:
        """Exchange Google auth code, verify ID token, link/verify subject, and issue session."""
        if not self._settings.is_google_oauth_configured:
            raise DomainValidationError(
                "Google OAuth is not configured for this environment.",
                error_code="GOOGLE_OAUTH_NOT_CONFIGURED",
            )
        _check_ip_rate_limit(f"ha_google:{client_ip}")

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

        # Exchange authorization code for tokens
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            token_resp = client.post(
                _GOOGLE_TOKEN_URL,
                data={
                    "code": payload.code,
                    "client_id": self._settings.google_client_id.strip(),
                    "client_secret": (self._settings.google_client_secret or "").strip(),
                    "redirect_uri": self._settings.google_redirect_uri.strip(),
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
                raise AuthorizationError("Linked administrator account was not found.")
        else:
            user = self._session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                    func.lower(UserAccount.email) == normalized_email,
                )
            ).scalar_one_or_none()
            if user is None:
                raise AuthorizationError(
                    "No activated Hospital Administrator account exists for this Google email."
                )
            if user.account_status != AccountStatus.ACTIVE.value:
                raise AuthorizationError(
                    "Activate your Hospital Administrator account via your invitation link "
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
                    "A different Google account is already linked to this administrator."
                )

        roles = self._get_active_roles(user.user_id)
        if RoleName.SUPER_ADMIN.value in roles:
            raise AuthorizationError(
                "Platform SuperAdmin accounts must authenticate with Microsoft Entra ID and MFA."
            )
        if RoleName.HOSPITAL_ADMIN.value not in roles:
            raise AuthorizationError("This account is not authorized as a Hospital Administrator.")
        if user.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("This administrator account is not active.")
        if not self._has_active_hospital_admin_membership(user.user_id):
            raise AuthorizationError(
                "No active hospital administrator membership is assigned to this account."
            )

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
            try:
                self._session.commit()
            except IntegrityError as exc:
                self._session.rollback()
                existing_by_sub = self._session.execute(
                    select(UserOAuthIdentity).where(
                        UserOAuthIdentity.provider == "Google",
                        UserOAuthIdentity.provider_subject == google_sub,
                    )
                ).scalar_one_or_none()
                if existing_by_sub is not None and existing_by_sub.user_id == user.user_id:
                    existing_by_sub.last_login_at = now
                    self._session.commit()
                elif existing_by_sub is not None:
                    raise AuthorizationError(
                        "This Google account is already linked to another administrator."
                    ) from exc
                else:
                    raise AuthorizationError(
                        "A different Google account is already linked to this administrator."
                    ) from exc
        else:
            oauth_link.last_login_at = now
            self._session.commit()

        token, expires_in = issue_hospital_admin_local_access_token(
            self._settings,
            user_id=user.user_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="google_oauth",
        )
        logger.info("hospital_admin_google_login_succeeded", user_id=user.user_id)
        return HospitalAdminAuthLoginResponse(
            access_token=token,
            expires_in=expires_in,
            must_change_password=False,
            user_id=user.user_id,
            email=user.email or normalized_email,
            display_name=user.display_name,
            auth_method="google_oauth",
        )
