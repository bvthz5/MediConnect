"""Production Entra workforce OperatorIdentityResolver implementation.

Resolves an authenticated workforce operator exclusively from a trusted Entra JWT
(validated via `TokenVerifier` for RS256, issuer, audience, tenant ID, expiry, UUID `oid`,
and `amr=mfa`) and maps it to an active, non-duplicate, privileged `UserAccount` via
`IdentityRepositoryProtocol`.

Execution Contract:
    This resolver is intentionally synchronous for CLI/batch execution and uses
    `asyncio.run()` internally. It must not be invoked from an active asyncio event loop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import NoReturn, Protocol

from sqlalchemy.exc import MultipleResultsFound
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import AuthenticatedUser, TokenVerifier
from app.core.telemetry import SecurityEventName, emit_security_event
from app.integrations.entra.jwks import EntraJwksProvider
from app.modules.identity.repository import IdentityRepositoryProtocol, SqlIdentityRepository
from app.modules.identity.staff_cli import VerifiedOperator
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

TARGET_ROLE_PERMITTED_OPERATORS: dict[RoleName, frozenset[RoleName]] = {
    RoleName.SUPER_ADMIN: frozenset({RoleName.SUPER_ADMIN}),
    RoleName.HOSPITAL_ADMIN: frozenset({RoleName.SUPER_ADMIN}),
    RoleName.DOCTOR: frozenset({RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN}),
    RoleName.PATIENT: frozenset(),
}

DEFAULT_OPERATOR_ROLES: frozenset[RoleName] = frozenset(
    {RoleName.SUPER_ADMIN, RoleName.HOSPITAL_ADMIN}
)


class TrustedEntraTokenSource(Protocol):
    """Port for obtaining an operator's Entra workforce JWT from a trusted host context."""

    def get_operator_token(self) -> str: ...


class EntraOperatorIdentityResolver:
    """Fail-closed `TargetAwareOperatorIdentityResolver` backed by Entra JWT + DB mapping."""

    def __init__(
        self,
        *,
        settings: Settings,
        token_source: TrustedEntraTokenSource | None,
        repository_factory: Callable[[], AbstractContextManager[IdentityRepositoryProtocol]],
        jwks_provider: EntraJwksProvider | None = None,
        allowed_roles: frozenset[RoleName] = DEFAULT_OPERATOR_ROLES,
    ) -> None:
        self._settings = settings
        self._token_source = token_source
        self._repository_factory = repository_factory
        self._jwks_provider = jwks_provider
        self._allowed_roles = allowed_roles

    @classmethod
    def from_session_factory(
        cls,
        *,
        settings: Settings,
        token_source: TrustedEntraTokenSource | None,
        session_factory: Callable[[], AbstractContextManager[Session]],
        jwks_provider: EntraJwksProvider | None = None,
        allowed_roles: frozenset[RoleName] = DEFAULT_OPERATOR_ROLES,
    ) -> EntraOperatorIdentityResolver:
        """Construct a resolver backed by `SqlIdentityRepository` on a read session."""

        class _RepoContext:
            def __init__(self) -> None:
                self._ctx = session_factory()

            def __enter__(self) -> IdentityRepositoryProtocol:
                session = self._ctx.__enter__()
                return SqlIdentityRepository(session=session)

            def __exit__(self, exc_type: object, exc: object, tb: object) -> bool | None:
                return self._ctx.__exit__(exc_type, exc, tb)  # type: ignore[arg-type]

        return cls(
            settings=settings,
            token_source=token_source,
            repository_factory=_RepoContext,
            jwks_provider=jwks_provider,
            allowed_roles=allowed_roles,
        )

    def _reject(
        self,
        reason_code: str,
        message: str,
        *,
        actor_user_id: int | None = None,
        outcome: str = "DENIED",
        error_type: str | None = None,
    ) -> NoReturn:
        metadata = {"error_type": error_type} if error_type else None
        emit_security_event(
            SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
            severity="HIGH",
            outcome="FAILED" if outcome == "FAILED" else "DENIED",
            reason_code=reason_code,
            actor_user_id=actor_user_id,
            metadata=metadata,
        )
        raise AuthorizationError(message)

    def _validate_settings_and_sync_context(self) -> None:
        if self._settings.auth_mode != "entra":
            self._reject(
                "OPERATOR_AUTH_MODE_UNTRUSTED",
                "Production operator resolution requires AUTH_MODE=entra.",
            )
        if (
            not self._settings.resolved_staff_issuer.strip()
            or not self._settings.entra_staff_audience.strip()
            or not self._settings.entra_staff_tenant_id.strip()
        ):
            self._reject(
                "OPERATOR_ENTRA_CONFIG_MISSING",
                "Workforce Entra issuer, audience, and tenant ID must be configured.",
            )
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self._reject(
            "OPERATOR_ASYNC_CONTEXT_UNSUPPORTED",
            "EntraOperatorIdentityResolver must be invoked from a synchronous CLI context.",
        )

    def _verify_operator_token(self) -> AuthenticatedUser:
        if self._token_source is None:
            self._reject(
                "OPERATOR_CONTEXT_UNAVAILABLE",
                "Trusted operator authentication context is unavailable.",
            )
        try:
            raw_token = self._token_source.get_operator_token()
        except AuthorizationError:
            self._reject(
                "OPERATOR_TOKEN_SOURCE_REJECTED",
                "Trusted operator authentication context rejected the request.",
            )
        except Exception as exc:
            self._reject(
                "OPERATOR_TOKEN_SOURCE_ERROR",
                "Trusted operator token acquisition failed.",
                outcome="FAILED",
                error_type=type(exc).__name__,
            )

        if not isinstance(raw_token, str) or not raw_token.strip():
            self._reject(
                "OPERATOR_TOKEN_MISSING",
                "Trusted operator authentication token is missing.",
            )

        verifier = TokenVerifier(
            settings=self._settings,
            jwks_provider=self._jwks_provider,
        )
        try:
            token_user = asyncio.run(verifier.verify_bearer_token(raw_token))
        except AuthenticationError as exc:
            emit_security_event(
                SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
                severity="HIGH",
                outcome="DENIED",
                reason_code="OPERATOR_TOKEN_INVALID",
            )
            raise AuthorizationError("Operator Entra token verification failed.") from exc

        if token_user.identity_provider != IdentityProvider.ENTRA_ID:
            self._reject(
                "OPERATOR_PROVIDER_MISMATCH",
                "Operator token must originate from Microsoft Entra ID workforce tenant.",
            )
        if not token_user.mfa_verified:
            self._reject(
                "OPERATOR_MFA_REQUIRED",
                "Verified MFA (amr=mfa) is required for provisioning operators.",
            )
        return token_user

    def resolve_operator(self) -> VerifiedOperator:
        """Resolve an active privileged operator without target-role escalation to SuperAdmin."""
        return self.resolve_operator_for_target(RoleName.DOCTOR)

    def resolve_operator_for_target(self, target_role: RoleName) -> VerifiedOperator:
        """Validate Entra token + MFA and enforce target-role privilege boundaries."""
        permitted_roles = self._allowed_roles & TARGET_ROLE_PERMITTED_OPERATORS.get(
            target_role, frozenset()
        )
        if not permitted_roles:
            self._reject(
                "TARGET_ROLE_NOT_PERMITTED",
                f"Staff CLI provisioning is not permitted for target role '{target_role.value}'.",
            )

        self._validate_settings_and_sync_context()
        token_user = self._verify_operator_token()

        with self._repository_factory() as repo:
            try:
                account = repo.get_user_by_external_identity(
                    identity_provider=IdentityProvider.ENTRA_ID.value,
                    external_subject_id=token_user.subject_id,
                )
            except MultipleResultsFound as exc:
                emit_security_event(
                    SecurityEventName.STAFF_PROVISIONING_AUTHORIZATION_DENIED,
                    severity="HIGH",
                    outcome="DENIED",
                    reason_code="OPERATOR_DUPLICATE_IDENTITY",
                )
                raise AuthorizationError("Duplicate UserAccount mapping detected.") from exc

            if account is None:
                self._reject(
                    "OPERATOR_ACCOUNT_NOT_FOUND",
                    "Authenticated operator is not provisioned in MediConnect.",
                )

            if account.identity_provider != IdentityProvider.ENTRA_ID.value:
                self._reject(
                    "OPERATOR_DB_PROVIDER_MISMATCH",
                    "Operator account identity provider mismatch.",
                    actor_user_id=account.user_id,
                )

            if account.account_status != AccountStatus.ACTIVE.value:
                self._reject(
                    "OPERATOR_ACCOUNT_INACTIVE",
                    "Operator UserAccount is not active.",
                    actor_user_id=account.user_id,
                )

            active_roles = frozenset(repo.get_active_roles_for_user(user_id=account.user_id))
            if not active_roles:
                self._reject(
                    "OPERATOR_NO_ACTIVE_ROLES",
                    "Operator UserAccount has no active role assignment.",
                    actor_user_id=account.user_id,
                )

            if RoleName.PATIENT in active_roles:
                self._reject(
                    "OPERATOR_PATIENT_ROLE_REJECTED",
                    "Patient identities cannot perform privileged staff provisioning.",
                    actor_user_id=account.user_id,
                )

            if not (active_roles & permitted_roles):
                self._reject(
                    "OPERATOR_TARGET_PRIVILEGE_DENIED",
                    f"Operator role is not authorized to provision '{target_role.value}'.",
                    actor_user_id=account.user_id,
                )

            return VerifiedOperator(
                user_id=account.user_id,
                external_subject_id=account.external_subject_id,
                display_name=account.display_name,
            )
