"""FastAPI dependencies for DB-backed identity resolution, MFA, and resource authorization."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id, get_current_user
from app.core.security import AuthenticatedUser
from app.database.session import get_db_session
from app.modules.identity.repository import IdentityRepositoryProtocol, SqlIdentityRepository
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.identity.service import IdentityService
from app.shared.constants.roles import RoleName


def get_identity_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> IdentityRepositoryProtocol:
    """Provide the default SQLAlchemy-backed identity repository."""
    return SqlIdentityRepository(session=session)


def get_identity_service(
    repository: Annotated[IdentityRepositoryProtocol, Depends(get_identity_repository)],
    session: Annotated[Session, Depends(get_db_session)],
) -> IdentityService:
    """Provide the IdentityService for principal resolution and authorization."""
    return IdentityService(repository=repository, session=session)


async def get_current_principal(
    token_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> AuthenticatedPrincipal:
    """Resolve the verified JWT into an active DB-backed AuthenticatedPrincipal."""
    return service.resolve_principal(token_user, correlation_id=correlation_id)


def require_principal_roles(
    *roles: RoleName,
    require_mfa: bool = True,
) -> Callable[..., AuthenticatedPrincipal]:
    """Dependency factory enforcing DB-backed roles and SDR-20 Doctor/Admin MFA."""
    allowed = frozenset(roles)

    def _dependency(
        principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
        service: Annotated[IdentityService, Depends(get_identity_service)],
        correlation_id: Annotated[str, Depends(get_correlation_id)],
    ) -> AuthenticatedPrincipal:
        return service.enforce_principal_roles(
            principal,
            allowed,
            require_mfa=require_mfa,
            correlation_id=correlation_id,
        )

    return _dependency


def require_doctor_mfa(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.DOCTOR, require_mfa=True)),
    ],
) -> AuthenticatedPrincipal:
    """Require an active Doctor principal with verified MFA."""
    return principal


def require_hospital_admin_mfa(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.HOSPITAL_ADMIN, require_mfa=True)),
    ],
) -> AuthenticatedPrincipal:
    """Require an active Hospital Administrator principal with verified MFA."""
    return principal


def require_super_admin_mfa(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.SUPER_ADMIN, require_mfa=True)),
    ],
) -> AuthenticatedPrincipal:
    """Require an active Platform Super Administrator principal with verified MFA."""
    return principal


def require_patient_ownership(
    patient_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.PATIENT, require_mfa=False)),
    ],
    service: Annotated[IdentityService, Depends(get_identity_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> AuthenticatedPrincipal:
    """Enforce that the authenticated Patient owns `patient_id`."""
    service.ensure_patient_ownership(principal, patient_id, correlation_id=correlation_id)
    return principal


def require_doctor_ownership(
    doctor_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_doctor_mfa)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> AuthenticatedPrincipal:
    """Enforce that the authenticated MFA-verified Doctor owns `doctor_id`."""
    service.ensure_doctor_ownership(principal, doctor_id, correlation_id=correlation_id)
    return principal
