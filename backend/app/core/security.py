"""Authentication and role/policy-based authorization primitives.

Supports:
- Dual Microsoft Entra JWT validation:
  * Microsoft Entra External ID (patients) -> IdentityProvider.ENTRA_EXTERNAL_ID
  * Microsoft Entra ID (doctors & hospital administrators) -> IdentityProvider.ENTRA_ID
- Doctor MFA enforcement via JWT `amr` claims.
- Explicitly guarded local development authentication mode (`dev_mock`) that refuses
  to operate outside `local`/`development` environments.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

import jwt
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.local_jwt import (
    LOCAL_ADMIN_JWT_AUDIENCE,
    LOCAL_JWT_ISSUER,
    LOCAL_PATIENT_JWT_AUDIENCE,
    verify_local_access_token,
)
from app.core.logging import get_logger
from app.core.telemetry import SecurityEventName, emit_security_event
from app.core.token_revocation import (
    TokenRevocationUnavailableError,
    get_token_revocation_store,
)
from app.integrations.entra.jwks import EntraJwksProvider
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider

logger = get_logger(__name__)

_MFA_REQUIRED_ROLES: frozenset[RoleName] = frozenset(
    {RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN, RoleName.DOCTOR}
)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Verified identity principal extracted from an Entra JWT (or local dev mock)."""

    subject_id: str
    identity_provider: IdentityProvider
    roles: frozenset[RoleName]
    email: str | None = None
    display_name: str | None = None
    mfa_verified: bool = False
    auth_method: Literal["entra", "dev_mock", "local_password", "google_oauth"] = "entra"
    local_user_id: int | None = None
    must_change_password: bool = False
    raw_claims: dict[str, Any] = field(default_factory=dict)

    def has_role(self, role: RoleName) -> bool:
        return role in self.roles

    def has_any_role(self, allowed_roles: set[RoleName] | frozenset[RoleName]) -> bool:
        return bool(self.roles & allowed_roles)


def _extract_roles(claims: dict[str, Any]) -> frozenset[RoleName]:
    """Map Entra `roles` / `extension_role` claims onto canonical MediConnect RoleName values."""
    raw_roles: list[str] = []
    if isinstance(claims.get("roles"), list):
        raw_roles.extend(str(r) for r in claims["roles"])
    elif isinstance(claims.get("role"), str):
        raw_roles.append(claims["role"])

    role_lookup = {role.value.lower(): role for role in RoleName}
    resolved: set[RoleName] = set()
    for candidate in raw_roles:
        mapped = role_lookup.get(candidate.strip().lower())
        if mapped is not None:
            resolved.add(mapped)
    return frozenset(resolved)


def _has_mfa_claim(claims: dict[str, Any]) -> bool:
    """Check whether the Entra token carries Multi-Factor Authentication evidence (`amr`)."""
    amr = claims.get("amr")
    if isinstance(amr, list):
        normalized = {str(item).lower() for item in amr}
        return "mfa" in normalized
    return False


class TokenVerifier:
    """Validates bearer tokens against Microsoft Entra ID and Entra External ID."""

    def __init__(self, settings: Settings, jwks_provider: EntraJwksProvider | None = None) -> None:
        self._settings = settings
        self._jwks_provider = jwks_provider or EntraJwksProvider(
            cache_ttl_seconds=settings.jwks_cache_ttl_seconds
        )

    async def verify_bearer_token(self, token: str) -> AuthenticatedUser:
        """Verify JWT signature, issuer, audience, expiry, revocation status, and principal."""
        if not token or not token.strip():
            raise AuthenticationError("Missing bearer token.")

        revocation_store = get_token_revocation_store()
        try:
            revoked = revocation_store.is_token_revoked(token)
        except TokenRevocationUnavailableError as exc:
            raise AuthenticationError(
                "Authentication service cannot verify session revocation state."
            ) from exc
        if revoked:
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="HIGH",
                outcome="DENIED",
                reason_code="TOKEN_REVOKED",
            )
            raise AuthenticationError("Session token has been revoked. Please sign in again.")

        if self._settings.auth_mode == "dev_mock" and token.strip().startswith("dev:"):
            return self._verify_dev_mock_token(token)

        # Route MediConnect local-password HS256 JWTs only when iss == LOCAL_JWT_ISSUER
        try:
            unverified_claims = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
            )
        except InvalidTokenError:
            unverified_claims = {}

        if (
            isinstance(unverified_claims, dict)
            and str(unverified_claims.get("iss") or "").strip() == LOCAL_JWT_ISSUER
        ):
            return self._verify_local_password_jwt(token)

        return await self._verify_entra_jwt(token)

    def _verify_local_password_jwt(self, token: str) -> AuthenticatedUser:
        """Validate a MediConnect local-password or Google OAuth JWT and check revocation."""
        verified = verify_local_access_token(self._settings, token)
        raw_uid = verified.get("uid")
        if not isinstance(raw_uid, int):
            raise AuthenticationError("Local session token is missing valid user identifier.")

        raw_auth_method = str(verified.get("auth_method") or "local_password")
        auth_method: Literal["local_password", "google_oauth"] = (
            "google_oauth" if raw_auth_method == "google_oauth" else "local_password"
        )
        audience = str(verified.get("aud") or "")
        if audience == LOCAL_ADMIN_JWT_AUDIENCE:
            roles = frozenset({RoleName.HOSPITAL_ADMIN})
            identity_provider = IdentityProvider.ENTRA_ID
        elif audience == LOCAL_PATIENT_JWT_AUDIENCE:
            roles = frozenset({RoleName.PATIENT})
            identity_provider = IdentityProvider.ENTRA_EXTERNAL_ID
        else:
            roles = frozenset({RoleName.DOCTOR})
            identity_provider = IdentityProvider.ENTRA_ID

        subject = f"local-user:{raw_uid}"
        raw_jti = verified.get("jti")
        token_jti = str(raw_jti).strip() if isinstance(raw_jti, str) and raw_jti.strip() else None
        raw_iat = verified.get("iat")
        token_iat = float(raw_iat) if isinstance(raw_iat, (int, float)) else None
        revocation_store = get_token_revocation_store()
        try:
            is_revoked = (
                (token_jti and revocation_store.is_token_revoked(token, jti=token_jti))
                or revocation_store.is_subject_revoked(subject, issued_at=token_iat)
            )
        except TokenRevocationUnavailableError as exc:
            raise AuthenticationError(
                "Authentication service cannot verify session revocation state."
            ) from exc
        if is_revoked:
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="HIGH",
                outcome="DENIED",
                reason_code="TOKEN_REVOKED",
                metadata={"auth_method": auth_method},
            )
            raise AuthenticationError("Session token has been revoked. Please sign in again.")

        return AuthenticatedUser(
            subject_id=subject,
            identity_provider=identity_provider,
            roles=roles,
            email=verified.get("email"),
            display_name=verified.get("name"),
            mfa_verified=bool(verified.get("mfa_verified", False)),
            auth_method=auth_method,
            local_user_id=raw_uid,
            must_change_password=bool(verified.get("must_change_password", False)),
            raw_claims=verified,
        )

    def _verify_dev_mock_token(self, token: str) -> AuthenticatedUser:
        """Strictly local-only deterministic token format: `dev:<role>:<subject>[:mfa]`.

        Double-checked against runtime settings so it can never bypass production auth.
        """
        if not self._settings.is_local or not self._settings.dev_auth_allow_insecure_local:
            raise AuthenticationError("Development authentication mode is disabled.")

        parts = token.strip().split(":")
        if len(parts) < 3 or parts[0] != "dev":
            raise AuthenticationError(
                "Invalid local dev token format. Expected 'dev:<role>:<subject>[:mfa]'."
            )

        role_str, subject_id = parts[1].strip().lower(), parts[2].strip()
        mfa_flag = len(parts) >= 4 and parts[3].strip().lower() == "mfa"

        role_lookup = {r.value.lower(): r for r in RoleName}
        role = role_lookup.get(role_str)
        if role is None or not subject_id:
            raise AuthenticationError("Unknown role or empty subject in local dev token.")

        provider = (
            IdentityProvider.ENTRA_EXTERNAL_ID
            if role == RoleName.PATIENT
            else IdentityProvider.ENTRA_ID
        )

        return AuthenticatedUser(
            subject_id=subject_id,
            identity_provider=provider,
            roles=frozenset({role}),
            email=f"{subject_id}@mediconnect.local",
            display_name=f"Local {role.value} ({subject_id})",
            mfa_verified=mfa_flag,
        )

    async def _verify_entra_jwt(self, token: str) -> AuthenticatedUser:
        """Validate JWT signature and claims against configured Entra staff or patient issuers."""
        try:
            unverified_header = jwt.get_unverified_header(token)
            unverified_claims = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
            )
        except InvalidTokenError as exc:
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="JWT_MALFORMED",
                metadata={"error_type": type(exc).__name__},
            )
            raise AuthenticationError("Malformed JWT.") from exc

        alg = str(unverified_header.get("alg", ""))
        if alg != "RS256":
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="HIGH",
                outcome="DENIED",
                reason_code="JWT_UNSUPPORTED_ALGORITHM",
            )
            raise AuthenticationError("Unsupported JWT signing algorithm.")

        kid = unverified_header.get("kid")
        issuer = str(unverified_claims.get("iss", "")).rstrip("/")
        if not isinstance(kid, str) or not kid or not issuer:
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="JWT_MISSING_KID_OR_ISSUER",
            )
            raise AuthenticationError("JWT missing required 'kid' or 'iss' claim.")

        provider, expected_audience, expected_tenant_id, metadata_url, jwks_uri = (
            self._resolve_issuer_config(issuer)
        )
        signing_key = await self._jwks_provider.get_signing_key(
            issuer=issuer,
            kid=kid,
            metadata_url=metadata_url or None,
            jwks_uri=jwks_uri or None,
        )

        try:
            verified: dict[str, Any] = jwt.decode(
                token,
                key=signing_key,
                algorithms=["RS256"],
                audience=expected_audience,
                issuer=issuer,
                options={
                    "require": ["exp", "iss", "aud", "sub", "tid"],
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except InvalidTokenError as exc:
            logger.warning(
                "jwt_validation_failed",
                identity_provider=provider.value,
                error_type=type(exc).__name__,
            )
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="WARNING",
                outcome="DENIED",
                reason_code="JWT_SIGNATURE_OR_CLAIMS_FAILED",
                metadata={"identity_provider": provider.value, "error_type": type(exc).__name__},
            )
            raise AuthenticationError("JWT signature or claims validation failed.") from exc

        token_tid = str(verified.get("tid") or "").strip()
        if not token_tid or token_tid != expected_tenant_id:
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="HIGH",
                outcome="DENIED",
                reason_code="JWT_TENANT_MISMATCH",
                metadata={"identity_provider": provider.value},
            )
            raise AuthenticationError("JWT tenant ID validation failed.")

        if provider == IdentityProvider.ENTRA_ID:
            raw_oid = verified.get("oid")
            if not isinstance(raw_oid, str) or not raw_oid.strip():
                logger.warning(
                    "workforce_jwt_missing_oid",
                    identity_provider=provider.value,
                )
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="HIGH",
                    outcome="DENIED",
                    reason_code="WORKFORCE_JWT_MISSING_OID",
                    metadata={"identity_provider": provider.value},
                )
                raise AuthenticationError("Workforce JWT missing required 'oid' claim.")
            try:
                subject = str(uuid.UUID(raw_oid.strip()))
            except ValueError as exc:
                logger.warning(
                    "workforce_jwt_invalid_oid",
                    identity_provider=provider.value,
                )
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="HIGH",
                    outcome="DENIED",
                    reason_code="WORKFORCE_JWT_INVALID_OID",
                    metadata={"identity_provider": provider.value},
                )
                raise AuthenticationError("Workforce JWT has invalid 'oid' claim.") from exc
        else:
            subject = str(verified.get("oid") or verified.get("sub") or "").strip()
            if not subject:
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="WARNING",
                    outcome="DENIED",
                    reason_code="PATIENT_JWT_MISSING_SUBJECT",
                    metadata={"identity_provider": provider.value},
                )
                raise AuthenticationError("JWT missing subject identifier.")

        raw_jti = verified.get("jti")
        token_jti = str(raw_jti).strip() if isinstance(raw_jti, str) and raw_jti.strip() else None
        raw_iat = verified.get("iat")
        token_iat = float(raw_iat) if isinstance(raw_iat, (int, float)) else None
        revocation_store = get_token_revocation_store()
        try:
            is_revoked = (
                (token_jti and revocation_store.is_token_revoked(token, jti=token_jti))
                or revocation_store.is_subject_revoked(subject, issued_at=token_iat)
            )
        except TokenRevocationUnavailableError as exc:
            raise AuthenticationError(
                "Authentication service cannot verify session revocation state."
            ) from exc
        if is_revoked:
            emit_security_event(
                SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                severity="HIGH",
                outcome="DENIED",
                reason_code="TOKEN_REVOKED",
                metadata={"identity_provider": provider.value},
            )
            raise AuthenticationError("Session token has been revoked. Please sign in again.")

        return AuthenticatedUser(
            subject_id=subject,
            identity_provider=provider,
            roles=_extract_roles(verified),
            email=verified.get("preferred_username") or verified.get("email"),
            display_name=verified.get("name"),
            mfa_verified=_has_mfa_claim(verified),
            raw_claims=verified,
        )

    def _resolve_issuer_config(self, issuer: str) -> tuple[IdentityProvider, str, str, str, str]:
        normalized = issuer.rstrip("/")
        staff_issuer = self._settings.resolved_staff_issuer.rstrip("/")
        patient_issuer = self._settings.resolved_patient_issuer.rstrip("/")

        if staff_issuer and normalized == staff_issuer:
            if not self._settings.entra_staff_audience:
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="CRITICAL",
                    outcome="FAILED",
                    reason_code="STAFF_IDP_AUDIENCE_UNCONFIGURED",
                )
                raise AuthenticationError("Staff identity provider audience is not configured.")
            if not self._settings.entra_staff_tenant_id.strip():
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="CRITICAL",
                    outcome="FAILED",
                    reason_code="STAFF_IDP_TENANT_UNCONFIGURED",
                )
                raise AuthenticationError("Staff identity provider tenant ID is not configured.")
            return (
                IdentityProvider.ENTRA_ID,
                self._settings.entra_staff_audience,
                self._settings.entra_staff_tenant_id.strip(),
                self._settings.resolved_staff_metadata_url,
                self._settings.entra_staff_jwks_uri,
            )

        if patient_issuer and normalized == patient_issuer:
            if not self._settings.entra_patient_audience:
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="CRITICAL",
                    outcome="FAILED",
                    reason_code="PATIENT_IDP_AUDIENCE_UNCONFIGURED",
                )
                raise AuthenticationError("Patient identity provider audience is not configured.")
            if not self._settings.entra_patient_tenant_id.strip():
                emit_security_event(
                    SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
                    severity="CRITICAL",
                    outcome="FAILED",
                    reason_code="PATIENT_IDP_TENANT_UNCONFIGURED",
                )
                raise AuthenticationError("Patient identity provider tenant ID is not configured.")
            return (
                IdentityProvider.ENTRA_EXTERNAL_ID,
                self._settings.entra_patient_audience,
                self._settings.entra_patient_tenant_id.strip(),
                self._settings.resolved_patient_metadata_url,
                self._settings.entra_patient_jwks_uri,
            )

        emit_security_event(
            SecurityEventName.AUTHENTICATION_TOKEN_REJECTED,
            severity="HIGH",
            outcome="DENIED",
            reason_code="JWT_UNTRUSTED_ISSUER",
        )
        raise AuthenticationError("Untrusted JWT issuer.")


def enforce_roles(
    user: AuthenticatedUser,
    allowed_roles: set[RoleName] | frozenset[RoleName],
    *,
    require_mfa: bool = True,
) -> AuthenticatedUser:
    """Enforce role membership and mandatory Workforce MFA policy (SDR-20)."""
    if not user.has_any_role(allowed_roles):
        raise AuthorizationError("You do not have permission to perform this operation.")

    if require_mfa and user.has_any_role(_MFA_REQUIRED_ROLES) and not user.mfa_verified:
        emit_security_event(
            SecurityEventName.AUTHENTICATION_MFA_DENIED,
            severity="WARNING",
            outcome="DENIED",
            reason_code="WORKFORCE_MFA_REQUIRED",
            metadata={"identity_provider": user.identity_provider.value},
        )
        raise AuthorizationError(
            "Multi-factor authentication (MFA) is required for doctors and administrators."
        )

    return user
