"""Identity API routes — authenticated principal inspection and Phase 3 role endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.dependencies import get_current_user
from app.core.security import AuthenticatedUser
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider

router = APIRouter(prefix="/identity", tags=["Identity & Access"])


class CurrentPrincipalResponse(BaseModel):
    """Verified identity claims resolved by the backend JWT validator."""

    subject_id: str
    identity_provider: IdentityProvider
    roles: list[RoleName]
    email: str | None
    display_name: str | None
    mfa_verified: bool


@router.get(
    "/me",
    response_model=CurrentPrincipalResponse,
    summary="Inspect authenticated caller identity",
)
async def read_current_principal(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> CurrentPrincipalResponse:
    """Return the cryptographically verified caller principal from the bearer token."""
    return CurrentPrincipalResponse(
        subject_id=user.subject_id,
        identity_provider=user.identity_provider,
        roles=sorted(user.roles, key=lambda r: r.value),
        email=user.email,
        display_name=user.display_name,
        mfa_verified=user.mfa_verified,
    )
