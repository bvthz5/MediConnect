"""Shared FastAPI dependency providers for authentication, authorization, pagination, and DB."""

from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import AuthenticatedUser, TokenVerifier, enforce_roles
from app.integrations.entra.jwks import EntraJwksProvider
from app.shared.constants.headers import CORRELATION_ID_HEADER
from app.shared.constants.roles import RoleName
from app.shared.utilities.pagination import PageParams, SortOrder, SortParams

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=4)
def _get_jwks_provider(cache_ttl_seconds: int) -> EntraJwksProvider:
    return EntraJwksProvider(cache_ttl_seconds=cache_ttl_seconds)


def get_correlation_id(request: Request) -> str:
    """Return the active request correlation ID set by CorrelationIdMiddleware."""
    cid = getattr(request.state, "correlation_id", None)
    if isinstance(cid, str) and cid:
        return cid
    return request.headers.get(CORRELATION_ID_HEADER, "")


def get_token_verifier(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenVerifier:
    return TokenVerifier(
        settings=settings,
        jwks_provider=_get_jwks_provider(settings.jwks_cache_ttl_seconds),
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> AuthenticatedUser:
    """Extract and cryptographically verify the authenticated principal."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Bearer authentication credentials were not provided.")
    return await verifier.verify_bearer_token(credentials.credentials)


def require_roles(
    *roles: RoleName,
    require_mfa: bool = True,
) -> Callable[..., AuthenticatedUser]:
    """Dependency factory enforcing RBAC and Doctor/Admin MFA policy (SDR-20)."""
    allowed = frozenset(roles)

    def _dependency(
        user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        return enforce_roles(user, allowed, require_mfa=require_mfa)

    return _dependency


def get_pagination_params(
    page: Annotated[int, Query(ge=1, description="1-based page number")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page (max 100)")] = 20,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


def get_sort_params(
    sort_by: Annotated[
        str | None, Query(max_length=64, description="Field name to sort by")
    ] = None,
    sort_order: Annotated[SortOrder, Query(description="Sort direction: asc or desc")] = "asc",
) -> SortParams:
    return SortParams(sort_by=sort_by, sort_order=sort_order)
