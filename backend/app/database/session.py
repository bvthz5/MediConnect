"""SQLAlchemy 2.x session factory, request-scoped session dependency, and context binders."""

from collections.abc import Generator
from typing import TYPE_CHECKING

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

import app.database.models  # noqa: F401  # Register all 32 ORM mappers before queries execute
from app.core.exceptions import AuthorizationError, ServiceUnavailableError
from app.database.connection import get_engine
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus

if TYPE_CHECKING:
    from app.modules.hospital.context import HospitalContext
    from app.modules.identity.schemas import AuthenticatedPrincipal


def _validate_positive_int(value: object, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise AuthorizationError(
            f"Valid positive integer {label} is required for session context.",
            error_code="invalid_session_context",
        )
    return value


def bind_hospital_session_context(session: Session, context: "HospitalContext") -> None:
    """Bind a verified HospitalContext to the current SQL Server connection SESSION_CONTEXT."""
    from app.modules.hospital.context import HospitalContext

    if not isinstance(context, HospitalContext):
        raise AuthorizationError(
            "Trusted HospitalContext is required to bind tenant session context.",
            error_code="invalid_hospital_context",
        )
    if context.effective_role == RoleName.SUPER_ADMIN:
        raise AuthorizationError(
            "SuperAdmin cannot bind hospital clinical session context.",
            error_code="superadmin_hospital_context_denied",
        )
    hospital_id = _validate_positive_int(context.hospital_id, label="hospital_id")

    try:
        session.execute(
            text("EXEC sec.usp_set_hospital_context @HospitalID = :hospital_id"),
            {"hospital_id": hospital_id},
        )
    except (SQLAlchemyError, RuntimeError) as exc:
        raise ServiceUnavailableError("Unable to bind hospital tenant session context.") from exc


def bind_global_patient_session_context(
    session: Session,
    principal: "AuthenticatedPrincipal",
) -> None:
    """Bind an authenticated Patient principal's PatientID for global self-service RLS."""
    from app.modules.identity.schemas import AuthenticatedPrincipal

    if not isinstance(principal, AuthenticatedPrincipal):
        raise AuthorizationError(
            "Authenticated principal is required for patient session context.",
            error_code="invalid_patient_context",
        )
    if principal.account_status != AccountStatus.ACTIVE:
        raise AuthorizationError(
            "Active patient account is required for patient session context.",
            error_code="inactive_account",
        )
    if principal.roles != frozenset({RoleName.PATIENT}):
        raise AuthorizationError(
            "Only exclusive canonical Patient principals may bind global patient context.",
            error_code="forbidden_role",
        )
    if principal.doctor_id is not None:
        raise AuthorizationError(
            "Principals with a doctor identity cannot bind global patient context.",
            error_code="forbidden_role",
        )
    patient_id = _validate_positive_int(principal.patient_id, label="patient_id")

    try:
        session.execute(
            text("EXEC sec.usp_set_global_patient_context @PatientID = :patient_id"),
            {"patient_id": patient_id},
        )
    except (SQLAlchemyError, RuntimeError) as exc:
        raise ServiceUnavailableError(
            "Unable to bind patient self-service session context."
        ) from exc


def clear_tenant_session_context(session: Session) -> None:
    """Clear SQL Server SESSION_CONTEXT tenant/patient keys on the current session."""
    try:
        session.execute(text("EXEC sec.usp_clear_tenant_context"))
    except (SQLAlchemyError, RuntimeError) as exc:
        raise ServiceUnavailableError("Unable to clear tenant session context.") from exc


def get_session_factory() -> sessionmaker[Session]:
    """Build a SQLAlchemy 2.x sessionmaker bound to the active Azure SQL engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )


def get_db_session() -> Generator[Session, None, None]:
    """Provide a request-scoped database session with safe rollback on error."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
