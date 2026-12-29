"""FastAPI dependencies for the Doctor Consultations & Clinical Notes module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.consultation.repository import (
    ConsultationRepositoryProtocol,
    SqlConsultationRepository,
)
from app.modules.consultation.service import DoctorConsultationService


def get_consultation_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> ConsultationRepositoryProtocol:
    """Provide the SQLAlchemy-backed Consultation repository."""
    return SqlConsultationRepository(session=session)


def get_doctor_consultation_service(
    repository: Annotated[ConsultationRepositoryProtocol, Depends(get_consultation_repository)],
) -> DoctorConsultationService:
    """Provide DoctorConsultationService for authenticated doctor endpoints."""
    return DoctorConsultationService(repository=repository)
