"""FastAPI dependencies for the Doctor Electronic Prescriptions module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.prescription.repository import (
    PrescriptionRepositoryProtocol,
    SqlPrescriptionRepository,
)
from app.modules.prescription.service import DoctorPrescriptionService


def get_prescription_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> PrescriptionRepositoryProtocol:
    """Provide the SQLAlchemy-backed Prescription repository."""
    return SqlPrescriptionRepository(session=session)


def get_doctor_prescription_service(
    repository: Annotated[PrescriptionRepositoryProtocol, Depends(get_prescription_repository)],
) -> DoctorPrescriptionService:
    """Provide DoctorPrescriptionService for authenticated doctor endpoints."""
    return DoctorPrescriptionService(repository=repository)
