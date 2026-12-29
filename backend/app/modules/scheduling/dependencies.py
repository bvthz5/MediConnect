"""FastAPI dependencies for the Doctor Scheduling module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.scheduling.repository import SchedulingRepositoryProtocol, SqlSchedulingRepository
from app.modules.scheduling.service import DoctorSchedulingService


def get_scheduling_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> SchedulingRepositoryProtocol:
    """Provide the SQLAlchemy-backed Doctor scheduling repository."""
    return SqlSchedulingRepository(session=session)


def get_doctor_scheduling_service(
    repository: Annotated[SchedulingRepositoryProtocol, Depends(get_scheduling_repository)],
) -> DoctorSchedulingService:
    """Provide the DoctorSchedulingService for authenticated doctor schedule endpoints."""
    return DoctorSchedulingService(repository=repository)
