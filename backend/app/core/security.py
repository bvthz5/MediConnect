"""Authentication and role/policy-based authorization primitives.

Supports:
- Dual Microsoft Entra JWT validation:
  * Microsoft Entra External ID (patients) -> IdentityProvider.ENTRA_EXTERNAL_ID
  * Microsoft Entra ID (doctors & hospital administrators) -> IdentityProvider.ENTRA_ID
- Doctor MFA enforcement via JWT `amr` claims.
- Explicitly guarded local development authentication mode (`dev_mock`) that refuses
  to operate outside `local`/`development` environments.
"""

from dataclasses import dataclass, field
from typing import Any

import jwt
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.integrations.entra.jwks import EntraJwksProvider
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Verified identity principal extracted from an Entra JWT (or local dev mock)."""

    subject_id: str
    identity_provider: IdentityProvider
    roles: frozenset[RoleName]
    email: str | None = None
    display_name: str | None = None
    mfa_verified: bool = False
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
        """Verify JWT signature, issuer, audience, expiry, and extract principal."""
        if not token or not token.strip():
            raise AuthenticationError("Missing bearer token.")

        if self._settings.auth_mode == "dev_mock":
            return self._verify_dev_mock_token(token)

        return await self._verify_entra_jwt(token)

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
            raise AuthenticationError("Malformed JWT.") from exc

        kid = unverified_header.get("kid")
        issuer = str(unverified_claims.get("iss", ""))
        if not kid or not issuer:
            raise AuthenticationError("JWT missing required 'kid' or 'iss' claim.")

        provider, expected_audience = self._resolve_issuer_config(issuer)
        signing_key = await self._jwks_provider.get_signing_key(issuer=issuer, kid=kid)

        try:
            verified: dict[str, Any] = jwt.decode(
                token,
                key=signing_key,
                algorithms=["RS256"],
                audience=expected_audience,
                issuer=issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except InvalidTokenError as exc:
            raise AuthenticationError("JWT signature or claims validation failed.") from exc

        subject = str(verified.get("oid") or verified.get("sub") or "")
        if not subject:
            raise AuthenticationError("JWT missing subject identifier.")

        return AuthenticatedUser(
            subject_id=subject,
            identity_provider=provider,
            roles=_extract_roles(verified),
            email=verified.get("preferred_username") or verified.get("email"),
            display_name=verified.get("name"),
            mfa_verified=_has_mfa_claim(verified),
            raw_claims=verified,
        )

    def _resolve_issuer_config(self, issuer: str) -> tuple[IdentityProvider, str]:
        staff_issuer = self._settings.resolved_staff_issuer
        patient_issuer = self._settings.resolved_patient_issuer

        if staff_issuer and issuer.rstrip("/") == staff_issuer.rstrip("/"):
            return IdentityProvider.ENTRA_ID, self._settings.entra_staff_audience
        if patient_issuer and issuer.rstrip("/") == patient_issuer.rstrip("/"):
            return IdentityProvider.ENTRA_EXTERNAL_ID, self._settings.entra_patient_audience

        raise AuthenticationError("Untrusted JWT issuer.")


def enforce_roles(
    user: AuthenticatedUser,
    allowed_roles: set[RoleName] | frozenset[RoleName],
    *,
    require_doctor_mfa: bool = True,
) -> AuthenticatedUser:
    """Enforce role membership and mandatory Doctor MFA policy at the API boundary."""
    if not user.has_any_role(allowed_roles):
        raise AuthorizationError("You do not have permission to perform this operation.")

    if require_doctor_mfa and user.has_role(RoleName.DOCTOR) and not user.mfa_verified:
        raise AuthorizationError("Multi-factor authentication (MFA) is required for doctors.")

    return user
