"""FastAPI dependencies for Patient Profile & Consent Management."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.patient.repository import PatientRepositoryProtocol, SqlPatientRepository
from app.modules.patient.service import PatientService


def get_patient_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> PatientRepositoryProtocol:
    """Provide the SQLAlchemy-backed Patient repository."""
    return SqlPatientRepository(session=session)


def get_patient_service(
    repository: Annotated[PatientRepositoryProtocol, Depends(get_patient_repository)],
) -> PatientService:
    """Provide the PatientService for profile and consent management."""
    return PatientService(repository=repository)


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
