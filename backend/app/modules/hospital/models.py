"""SQLAlchemy 2.x ORM models for the hospital master data module (Wave 2).

Owns: Department, Specialization, HospitalConfiguration (3 tables, 12 columns).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Identity, Integer, text
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.doctor.models import DoctorDepartment, DoctorSpecialization


class Department(Base):
    """Hospital departments. Only active departments are shown to patients."""

    __tablename__ = "Department"

    department_id: Mapped[int] = mapped_column(
        "DepartmentID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    department_name: Mapped[str] = mapped_column(
        "DepartmentName", NVARCHAR(100), nullable=False, unique=True
    )
    description: Mapped[str | None] = mapped_column("Description", NVARCHAR(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )

    doctor_links: Mapped[list["DoctorDepartment"]] = relationship(
        "DoctorDepartment", back_populates="department", passive_deletes=True
    )


class Specialization(Base):
    """Controlled list of doctor specializations used to search for doctors."""

    __tablename__ = "Specialization"

    specialization_id: Mapped[int] = mapped_column(
        "SpecializationID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    specialization_name: Mapped[str] = mapped_column(
        "SpecializationName", NVARCHAR(100), nullable=False, unique=True
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )

    doctor_links: Mapped[list["DoctorSpecialization"]] = relationship(
        "DoctorSpecialization", back_populates="specialization", passive_deletes=True
    )


class HospitalConfiguration(Base):
    """Hospital-level key/value configuration (time zone, reminder hours, slot duration)."""

    __tablename__ = "HospitalConfiguration"

    config_id: Mapped[int] = mapped_column(
        "ConfigID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    config_key: Mapped[str] = mapped_column("ConfigKey", NVARCHAR(100), nullable=False, unique=True)
    config_value: Mapped[str] = mapped_column("ConfigValue", NVARCHAR(500), nullable=False)
    description: Mapped[str | None] = mapped_column("Description", NVARCHAR(250), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
