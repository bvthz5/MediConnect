"""Persistence and application services for hospital-scoped master data."""

import uuid
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.modules.audit.models import AuditEvent
from app.modules.hospital.context import HospitalContext, validate_hospital_id_value
from app.modules.hospital.models import Department, HospitalSpecialization, Specialization
from app.modules.hospital.master_data_schemas import (
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    SpecializationCreateRequest,
    SpecializationResponse,
)
from app.shared.constants.roles import RoleName


def _correlation_uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def _require_admin(context: HospitalContext) -> int:
    if not isinstance(context, HospitalContext):
        raise AuthorizationError("Trusted hospital context is required.")
    validate_hospital_id_value(context.hospital_id)
    if context.effective_role != RoleName.HOSPITAL_ADMIN:
        raise AuthorizationError("HospitalAdmin role is required.")
    return context.hospital_id


@dataclass(frozen=True, slots=True)
class HospitalMasterDataRepository:
    """SQL Server repository for department and hospital-specialization records."""

    session: Session

    def list_departments(self, hospital_id: int) -> list[Department]:
        return list(
            self.session.execute(
                select(Department)
                .where(Department.hospital_id == hospital_id)
                .order_by(Department.department_name.asc())
            ).scalars()
        )

    def get_department(self, hospital_id: int, department_id: int) -> Department:
        row = self.session.execute(
            select(Department).where(
                Department.hospital_id == hospital_id,
                Department.department_id == department_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Department was not found in the active hospital.")
        return row

    def list_specializations(self, hospital_id: int) -> list[tuple[Specialization, bool]]:
        rows = self.session.execute(
            select(Specialization, HospitalSpecialization.is_active)
            .join(
                HospitalSpecialization,
                HospitalSpecialization.specialization_id == Specialization.specialization_id,
            )
            .where(HospitalSpecialization.hospital_id == hospital_id)
            .order_by(Specialization.specialization_name.asc())
        ).all()
        return [(specialization, bool(is_active)) for specialization, is_active in rows]

    def add_specialization(
        self, hospital_id: int, name: str, actor_user_id: int, correlation_id: str | None
    ) -> tuple[Specialization, bool]:
        specialization = self.session.execute(
            select(Specialization).where(Specialization.specialization_name == name)
        ).scalar_one_or_none()
        if specialization is None:
            specialization = Specialization(specialization_name=name, is_active=True)
            self.session.add(specialization)
            self.session.flush()

        existing = self.session.execute(
            select(HospitalSpecialization).where(
                HospitalSpecialization.hospital_id == hospital_id,
                HospitalSpecialization.specialization_id == specialization.specialization_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("This specialization is already configured for the hospital.")

        self.session.add(
            HospitalSpecialization(
                hospital_id=hospital_id,
                specialization_id=specialization.specialization_id,
                is_active=True,
            )
        )
        self._audit(
            hospital_id,
            actor_user_id,
            "HospitalSpecializationAdded",
            "HospitalSpecialization",
            str(specialization.specialization_id),
            f"Added specialization '{name}' to hospital.",
            correlation_id,
        )
        return specialization, True

    def set_specialization_active(
        self,
        hospital_id: int,
        specialization_id: int,
        is_active: bool,
        actor_user_id: int,
        correlation_id: str | None,
    ) -> tuple[Specialization, bool]:
        row = self.session.execute(
            select(HospitalSpecialization, Specialization)
            .join(Specialization, Specialization.specialization_id == HospitalSpecialization.specialization_id)
            .where(
                HospitalSpecialization.hospital_id == hospital_id,
                HospitalSpecialization.specialization_id == specialization_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Specialization was not found in the active hospital.")
        mapping, specialization = row
        mapping.is_active = is_active
        self._audit(
            hospital_id,
            actor_user_id,
            "HospitalSpecializationActivated" if is_active else "HospitalSpecializationDeactivated",
            "HospitalSpecialization",
            str(specialization_id),
            f"{'Activated' if is_active else 'Deactivated'} specialization '{specialization.specialization_name}'.",
            correlation_id,
        )
        return specialization, bool(mapping.is_active)

    def _audit(
        self,
        hospital_id: int,
        actor_user_id: int,
        event_type: str,
        entity_name: str,
        entity_id: str,
        summary: str,
        correlation_id: str | None,
    ) -> None:
        self.session.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                event_type=event_type,
                entity_name=entity_name,
                entity_id=entity_id,
                event_summary=summary[:500],
                correlation_id=_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )

    def commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError("A matching master-data record already exists.") from exc
        except Exception:
            self.session.rollback()
            raise

    def rollback(self) -> None:
        self.session.rollback()


class HospitalMasterDataService:
    """Validates tenant scope and coordinates department/specialization operations."""

    def __init__(self, repository: HospitalMasterDataRepository) -> None:
        self.repository = repository

    @staticmethod
    def _department_response(row: Department) -> DepartmentResponse:
        return DepartmentResponse(
            department_id=row.department_id,
            hospital_id=row.hospital_id,
            department_name=row.department_name,
            description=row.description,
            is_active=bool(row.is_active),
        )

    def list_departments(self, context: HospitalContext) -> list[DepartmentResponse]:
        hospital_id = _require_admin(context)
        return [self._department_response(row) for row in self.repository.list_departments(hospital_id)]

    def create_department(
        self, context: HospitalContext, payload: DepartmentCreateRequest, correlation_id: str | None
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        row = Department(
            hospital_id=hospital_id,
            department_name=payload.department_name,
            description=payload.description,
            is_active=True,
        )
        self.repository.session.add(row)
        self.repository.session.flush()
        self.repository._audit(
            hospital_id, context.user_id, "DepartmentCreated", "Department", str(row.department_id),
            f"Created department '{payload.department_name}'.", correlation_id
        )
        try:
            self.repository.commit()
            self.repository.session.refresh(row)
        except Exception:
            raise
        return self._department_response(row)

    def update_department(
        self, context: HospitalContext, department_id: int, payload: DepartmentUpdateRequest,
        correlation_id: str | None
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        row = self.repository.get_department(hospital_id, department_id)
        changes = payload.model_dump(exclude_unset=True)
        for field, value in changes.items():
            setattr(row, field, value)
        self.repository._audit(
            hospital_id, context.user_id, "DepartmentUpdated", "Department", str(department_id),
            f"Updated department fields: {', '.join(sorted(changes))}.", correlation_id
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return self._department_response(row)

    def set_department_active(
        self, context: HospitalContext, department_id: int, is_active: bool,
        correlation_id: str | None
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        row = self.repository.get_department(hospital_id, department_id)
        row.is_active = is_active
        self.repository._audit(
            hospital_id, context.user_id,
            "DepartmentActivated" if is_active else "DepartmentDeactivated",
            "Department", str(department_id),
            f"{'Activated' if is_active else 'Deactivated'} department '{row.department_name}'.",
            correlation_id
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return self._department_response(row)

    def list_specializations(self, context: HospitalContext) -> list[SpecializationResponse]:
        hospital_id = _require_admin(context)
        return [
            SpecializationResponse(
                specialization_id=row.specialization_id,
                specialization_name=row.specialization_name,
                is_active=is_active,
            )
            for row, is_active in self.repository.list_specializations(hospital_id)
        ]

    def add_specialization(
        self, context: HospitalContext, payload: SpecializationCreateRequest,
        correlation_id: str | None
    ) -> SpecializationResponse:
        hospital_id = _require_admin(context)
        try:
            row, is_active = self.repository.add_specialization(
                hospital_id, payload.specialization_name, context.user_id, correlation_id
            )
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            raise
        return SpecializationResponse(
            specialization_id=row.specialization_id,
            specialization_name=row.specialization_name,
            is_active=is_active,
        )

    def set_specialization_active(
        self, context: HospitalContext, specialization_id: int, is_active: bool,
        correlation_id: str | None
    ) -> SpecializationResponse:
        hospital_id = _require_admin(context)
        try:
            row, active = self.repository.set_specialization_active(
                hospital_id, specialization_id, is_active, context.user_id, correlation_id
            )
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            raise
        return SpecializationResponse(
            specialization_id=row.specialization_id,
            specialization_name=row.specialization_name,
            is_active=active,
        )
