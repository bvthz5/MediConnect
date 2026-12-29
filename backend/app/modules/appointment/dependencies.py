"""FastAPI dependencies for the Doctor Appointment Management module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.appointment.repository import (
    AppointmentRepositoryProtocol,
    SqlAppointmentRepository,
)
from app.modules.appointment.service import DoctorAppointmentService


def get_appointment_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> AppointmentRepositoryProtocol:
    """Provide the SQLAlchemy-backed Appointment repository."""
    return SqlAppointmentRepository(session=session)


def get_doctor_appointment_service(
    repository: Annotated[AppointmentRepositoryProtocol, Depends(get_appointment_repository)],
) -> DoctorAppointmentService:
    """Provide DoctorAppointmentService for authenticated doctor endpoints."""
    return DoctorAppointmentService(repository=repository)
