"""FastAPI dependencies for Patient Profile & Consent Management."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import bind_global_patient_session_context, get_db_session
from app.modules.identity.dependencies import require_principal_roles
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.ai_service import PatientAiService
from app.modules.patient.appointments_service import PatientAppointmentsService
from app.modules.patient.clinical_records_service import PatientClinicalRecordsService
from app.modules.patient.doctor_discovery_service import PatientDoctorDiscoveryService
from app.modules.patient.hospital_discovery_service import PatientHospitalDiscoveryService
from app.modules.patient.repository import PatientRepositoryProtocol, SqlPatientRepository
from app.modules.patient.service import PatientService
from app.shared.constants.roles import RoleName


def require_patient_self_principal(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.PATIENT, require_mfa=False)),
    ],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedPrincipal:
    """Require an active Patient principal and bind global patient context when RLS is enabled."""
    if settings.db_rls_enabled:
        bind_global_patient_session_context(session, principal)
    return principal


def get_patient_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientRepositoryProtocol:
    """Provide the SQLAlchemy-backed Patient repository."""
    return SqlPatientRepository(session=session)


def get_patient_service(
    repository: Annotated[PatientRepositoryProtocol, Depends(get_patient_repository)],
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientService:
    """Provide the PatientService for profile and consent management."""
    return PatientService(repository=repository, session=session)


def get_patient_hospital_discovery_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientHospitalDiscoveryService:
    """Provide the read-only PatientHospitalDiscoveryService."""
    return PatientHospitalDiscoveryService(session=session)


def get_patient_doctor_discovery_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientDoctorDiscoveryService:
    """Provide the read-only PatientDoctorDiscoveryService."""
    return PatientDoctorDiscoveryService(session=session)


def get_patient_appointments_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientAppointmentsService:
    """Provide the PatientAppointmentsService."""
    return PatientAppointmentsService(session=session)


def get_patient_clinical_records_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientClinicalRecordsService:
    """Provide the read-only PatientClinicalRecordsService."""
    return PatientClinicalRecordsService(session=session)


def get_patient_ai_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientAiService:
    """Provide the dynamic PatientAiService."""
    return PatientAiService(session=session)


def get_source_ip(request: Request) -> str:
    """Extract client IP address safely for PatientRecordAccessLog."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        first_ip = forwarded.split(",", 1)[0].strip()
        if first_ip:
            return first_ip[:45]
    if request.client and request.client.host:
        return request.client.host[:45]
    return "unknown"
