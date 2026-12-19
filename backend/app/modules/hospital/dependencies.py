"""FastAPI dependencies for Hospital Configuration and Multi-Hospital Tenant Context."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import bind_hospital_session_context, get_db_session
from app.modules.hospital.context import (
    HospitalContext,
    HospitalContextService,
    HospitalTenantRepositoryProtocol,
    SqlHospitalTenantRepository,
)
from app.modules.hospital.repository import HospitalRepositoryProtocol, SqlHospitalRepository
from app.modules.hospital.service import HospitalConfigurationService
from app.modules.identity.dependencies import (
    get_current_principal,
    require_doctor_mfa,
    require_hospital_admin_mfa,
)
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.shared.constants.headers import CORRELATION_ID_HEADER, HOSPITAL_ID_HEADER
from app.shared.constants.roles import RoleName


def get_hospital_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> HospitalRepositoryProtocol:
    """Provide the default SQLAlchemy-backed Hospital Configuration repository."""
    return SqlHospitalRepository(session=session)


def get_hospital_configuration_service(
    repository: Annotated[HospitalRepositoryProtocol, Depends(get_hospital_repository)],
) -> HospitalConfigurationService:
    """Provide HospitalConfigurationService for Admin configuration endpoints."""
    return HospitalConfigurationService(repository=repository)


def get_hospital_tenant_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> HospitalTenantRepositoryProtocol:
    """Provide the SQLAlchemy-backed hospital tenant repository."""
    return SqlHospitalTenantRepository(session)


def get_hospital_context_service(
    repository: Annotated[
        HospitalTenantRepositoryProtocol, Depends(get_hospital_tenant_repository)
    ],
) -> HospitalContextService:
    """Provide the trusted hospital context resolver."""
    return HospitalContextService(repository)


def _extract_correlation_id(request: Request) -> str | None:
    cid = getattr(request.state, "correlation_id", None)
    if isinstance(cid, str) and cid:
        return cid
    header_val = request.headers.get(CORRELATION_ID_HEADER)
    return header_val if header_val else None


def _resolve_and_bind_context(
    *,
    request: Request,
    x_hospital_id: str | None,
    principal: AuthenticatedPrincipal,
    service: HospitalContextService,
    session: Session,
    settings: Settings,
    allowed_roles: frozenset[RoleName] | None = None,
) -> HospitalContext:
    """Resolve HospitalContext, then bind SQL Server SESSION_CONTEXT if RLS is enabled."""
    context = service.resolve_context(
        principal=principal,
        raw_hospital_id=x_hospital_id,
        allowed_roles=allowed_roles,
        correlation_id=_extract_correlation_id(request),
    )
    if settings.db_rls_enabled:
        bind_hospital_session_context(session, context)
    return context


def require_hospital_context(
    request: Request,
    x_hospital_id: Annotated[str | None, Header(alias=HOSPITAL_ID_HEADER)] = None,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)] = ...,  # type: ignore[assignment]
    service: Annotated[HospitalContextService, Depends(get_hospital_context_service)] = ...,  # type: ignore[assignment]
    session: Annotated[Session, Depends(get_db_session)] = ...,  # type: ignore[assignment]
    settings: Annotated[Settings, Depends(get_settings)] = ...,  # type: ignore[assignment]
) -> HospitalContext:
    """Resolve and verify a trusted HospitalContext for any permitted non-SuperAdmin role."""
    return _resolve_and_bind_context(
        request=request,
        x_hospital_id=x_hospital_id,
        principal=principal,
        service=service,
        session=session,
        settings=settings,
    )


def require_hospital_roles(*allowed_roles: RoleName) -> Callable[..., HospitalContext]:
    """Dependency factory enforcing specific roles within the requested hospital context."""
    role_set = frozenset(allowed_roles)

    def _dependency(
        request: Request,
        x_hospital_id: Annotated[str | None, Header(alias=HOSPITAL_ID_HEADER)] = None,
        principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)] = ...,  # type: ignore[assignment]
        service: Annotated[HospitalContextService, Depends(get_hospital_context_service)] = ...,  # type: ignore[assignment]
        session: Annotated[Session, Depends(get_db_session)] = ...,  # type: ignore[assignment]
        settings: Annotated[Settings, Depends(get_settings)] = ...,  # type: ignore[assignment]
    ) -> HospitalContext:
        return _resolve_and_bind_context(
            request=request,
            x_hospital_id=x_hospital_id,
            principal=principal,
            service=service,
            session=session,
            settings=settings,
            allowed_roles=role_set,
        )

    return _dependency


def require_hospital_admin_context(
    request: Request,
    x_hospital_id: Annotated[str | None, Header(alias=HOSPITAL_ID_HEADER)] = None,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_hospital_admin_mfa)] = ...,  # type: ignore[assignment]
    service: Annotated[HospitalContextService, Depends(get_hospital_context_service)] = ...,  # type: ignore[assignment]
    session: Annotated[Session, Depends(get_db_session)] = ...,  # type: ignore[assignment]
    settings: Annotated[Settings, Depends(get_settings)] = ...,  # type: ignore[assignment]
) -> HospitalContext:
    """Require MFA-verified HospitalAdmin with active membership in the requested hospital."""
    return _resolve_and_bind_context(
        request=request,
        x_hospital_id=x_hospital_id,
        principal=principal,
        service=service,
        session=session,
        settings=settings,
        allowed_roles=frozenset({RoleName.HOSPITAL_ADMIN}),
    )


def require_doctor_hospital_context(
    request: Request,
    x_hospital_id: Annotated[str | None, Header(alias=HOSPITAL_ID_HEADER)] = None,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_doctor_mfa)] = ...,  # type: ignore[assignment]
    service: Annotated[HospitalContextService, Depends(get_hospital_context_service)] = ...,  # type: ignore[assignment]
    session: Annotated[Session, Depends(get_db_session)] = ...,  # type: ignore[assignment]
    settings: Annotated[Settings, Depends(get_settings)] = ...,  # type: ignore[assignment]
) -> HospitalContext:
    """Require MFA-verified Doctor with active HospitalDoctor and HospitalMembership."""
    return _resolve_and_bind_context(
        request=request,
        x_hospital_id=x_hospital_id,
        principal=principal,
        service=service,
        session=session,
        settings=settings,
        allowed_roles=frozenset({RoleName.DOCTOR}),
    )


def require_patient_hospital_context(
    request: Request,
    x_hospital_id: Annotated[str | None, Header(alias=HOSPITAL_ID_HEADER)] = None,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)] = ...,  # type: ignore[assignment]
    service: Annotated[HospitalContextService, Depends(get_hospital_context_service)] = ...,  # type: ignore[assignment]
    session: Annotated[Session, Depends(get_db_session)] = ...,  # type: ignore[assignment]
    settings: Annotated[Settings, Depends(get_settings)] = ...,  # type: ignore[assignment]
) -> HospitalContext:
    """Require Patient with active HospitalPatient enrollment in the requested hospital."""
    return _resolve_and_bind_context(
        request=request,
        x_hospital_id=x_hospital_id,
        principal=principal,
        service=service,
        session=session,
        settings=settings,
        allowed_roles=frozenset({RoleName.PATIENT}),
    )
