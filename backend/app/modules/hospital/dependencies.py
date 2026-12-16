"""FastAPI dependencies for the Hospital Configuration module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.hospital.repository import HospitalRepositoryProtocol, SqlHospitalRepository
from app.modules.hospital.service import HospitalConfigurationService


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
