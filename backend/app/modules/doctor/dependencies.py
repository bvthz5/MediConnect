"""FastAPI dependencies for the Doctor self-service module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.doctor.repository import DoctorRepositoryProtocol, SqlDoctorRepository
from app.modules.doctor.service import DoctorService


def get_doctor_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> DoctorRepositoryProtocol:
    """Provide the SQLAlchemy-backed Doctor repository."""
    return SqlDoctorRepository(session=session)


def get_doctor_service(
    repository: Annotated[DoctorRepositoryProtocol, Depends(get_doctor_repository)],
) -> DoctorService:
    """Provide the DoctorService for authenticated doctor endpoints."""
    return DoctorService(repository=repository)

