"""Persistence and application services for hospital-scoped master data."""

import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.modules.audit.models import AuditEvent
from app.modules.hospital.context import HospitalContext, validate_hospital_id_value
from app.modules.hospital.master_data_schemas import (
    DepartmentCreateRequest,
    DepartmentListResponse,
    DepartmentResponse,
    DepartmentSortField,
    DepartmentUpdateRequest,
    SortDirection,
    SpecializationCreateRequest,
    SpecializationListResponse,
    SpecializationResponse,
    SpecializationSortField,
)
from app.modules.hospital.models import Department, HospitalSpecialization, Specialization
from app.modules.identity.models import UserAccount
from app.modules.platform.schemas import AuditLogItem, AuditLogListResponse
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

    def list_departments(
        self,
        hospital_id: int,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: DepartmentSortField = "department_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Department], int, int, int]:
        counts_row = self.session.execute(
            select(
                func.count(Department.department_id),
                func.coalesce(
                    func.sum(case((Department.is_active == True, 1), else_=0)),  # noqa: E712
                    0,
                ),
                func.coalesce(
                    func.sum(case((Department.is_active == False, 1), else_=0)),  # noqa: E712
                    0,
                ),
            ).where(Department.hospital_id == hospital_id)
        ).one()
        active_count = int(counts_row[1] or 0)
        inactive_count = int(counts_row[2] or 0)

        filters = [Department.hospital_id == hospital_id]
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Department.department_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(Department.description, "")).contains(
                        term, autoescape=True
                    )
                )
        if is_active is not None:
            filters.append(Department.is_active.is_(is_active))

        total = int(
            self.session.execute(
                select(func.count(Department.department_id)).where(*filters)
            ).scalar_one()
        )

        sort_column = {
            "department_name": Department.department_name,
            "is_active": Department.is_active,
            "department_id": Department.department_id,
        }[sort_by]
        order_expr = sort_column.asc() if sort_dir == "asc" else sort_column.desc()

        rows = list(
            self.session.execute(
                select(Department)
                .where(*filters)
                .order_by(order_expr, Department.department_id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return rows, total, active_count, inactive_count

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

    def department_name_exists(
        self, hospital_id: int, department_name: str, *, exclude_department_id: int | None = None
    ) -> bool:
        stmt = select(Department.department_id).where(
            Department.hospital_id == hospital_id,
            func.lower(Department.department_name) == department_name.lower(),
        )
        if exclude_department_id is not None:
            stmt = stmt.where(Department.department_id != exclude_department_id)
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def list_specializations(
        self,
        hospital_id: int,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: SpecializationSortField = "specialization_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Specialization, bool]], int, int, int]:
        counts_row = self.session.execute(
            select(
                func.count(HospitalSpecialization.hospital_specialization_id),
                func.coalesce(
                    func.sum(
                        case((HospitalSpecialization.is_active == True, 1), else_=0)  # noqa: E712
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case((HospitalSpecialization.is_active == False, 1), else_=0)  # noqa: E712
                    ),
                    0,
                ),
            ).where(HospitalSpecialization.hospital_id == hospital_id)
        ).one()
        active_count = int(counts_row[1] or 0)
        inactive_count = int(counts_row[2] or 0)

        filters = [HospitalSpecialization.hospital_id == hospital_id]
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Specialization.specialization_name).contains(term, autoescape=True)
                )
        if is_active is not None:
            filters.append(HospitalSpecialization.is_active.is_(is_active))

        total = int(
            self.session.execute(
                select(func.count(HospitalSpecialization.hospital_specialization_id))
                .join(
                    Specialization,
                    Specialization.specialization_id == HospitalSpecialization.specialization_id,
                )
                .where(*filters)
            ).scalar_one()
        )

        sort_column = {
            "specialization_name": Specialization.specialization_name,
            "is_active": HospitalSpecialization.is_active,
            "specialization_id": Specialization.specialization_id,
        }[sort_by]
        order_expr = sort_column.asc() if sort_dir == "asc" else sort_column.desc()

        rows = self.session.execute(
            select(Specialization, HospitalSpecialization.is_active)
            .join(
                HospitalSpecialization,
                HospitalSpecialization.specialization_id == Specialization.specialization_id,
            )
            .where(*filters)
            .order_by(order_expr, Specialization.specialization_id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return [(spec, bool(active)) for spec, active in rows], total, active_count, inactive_count

    def get_specialization(
        self, hospital_id: int, specialization_id: int
    ) -> tuple[Specialization, bool]:
        row = self.session.execute(
            select(Specialization, HospitalSpecialization.is_active)
            .join(
                HospitalSpecialization,
                HospitalSpecialization.specialization_id == Specialization.specialization_id,
            )
            .where(
                HospitalSpecialization.hospital_id == hospital_id,
                HospitalSpecialization.specialization_id == specialization_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Specialization was not found in the active hospital.")
        spec, active = row
        return spec, bool(active)

    def add_specialization(
        self, hospital_id: int, name: str, actor_user_id: int, correlation_id: str | None
    ) -> tuple[Specialization, bool]:
        specialization = self.session.execute(
            select(Specialization).where(
                func.lower(Specialization.specialization_name) == name.lower()
            )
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
            f"Added specialization '{specialization.specialization_name}' to hospital.",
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
            .join(
                Specialization,
                Specialization.specialization_id == HospitalSpecialization.specialization_id,
            )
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
            (
                f"{'Activated' if is_active else 'Deactivated'} specialization "
                f"'{specialization.specialization_name}'."
            ),
            correlation_id,
        )
        return specialization, bool(mapping.is_active)

    def list_hospital_audit_logs(
        self,
        hospital_id: int,
        *,
        event_type: str | None = None,
        entity_name: str | None = None,
        search: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEvent], int, list[str], list[str], dict[int, tuple[str, str | None]]]:
        filters = [AuditEvent.hospital_id == hospital_id]
        if event_type:
            filters.append(AuditEvent.event_type == event_type.strip())
        if entity_name:
            filters.append(AuditEvent.entity_name == entity_name.strip())
        if date_from is not None:
            filters.append(AuditEvent.occurred_at >= datetime.combine(date_from, time.min))
        if date_to is not None:
            filters.append(
                AuditEvent.occurred_at
                < datetime.combine(date_to + timedelta(days=1), time.min)
            )
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(AuditEvent.event_type).contains(term, autoescape=True)
                    | func.lower(AuditEvent.entity_name).contains(term, autoescape=True)
                    | func.lower(AuditEvent.event_summary).contains(term, autoescape=True)
                )
        total = int(
            self.session.execute(
                select(func.count(AuditEvent.audit_event_id)).where(*filters)
            ).scalar_one()
        )
        rows = list(
            self.session.execute(
                select(AuditEvent)
                .where(*filters)
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        available_event_types = sorted(
            {
                str(val)
                for (val,) in self.session.execute(
                    select(AuditEvent.event_type)
                    .where(AuditEvent.hospital_id == hospital_id)
                    .distinct()
                ).all()
                if val
            }
        )
        available_entity_names = sorted(
            {
                str(val)
                for (val,) in self.session.execute(
                    select(AuditEvent.entity_name)
                    .where(AuditEvent.hospital_id == hospital_id)
                    .distinct()
                ).all()
                if val
            }
        )
        actor_ids = sorted({int(r.actor_user_id) for r in rows if r.actor_user_id is not None})
        actor_map: dict[int, tuple[str, str | None]] = {}
        if actor_ids:
            try:
                for uid, dname, email in self.session.execute(
                    select(UserAccount.user_id, UserAccount.display_name, UserAccount.email).where(
                        UserAccount.user_id.in_(actor_ids)
                    )
                ).all():
                    actor_map[int(uid)] = (str(dname), str(email) if email else None)
            except OperationalError:
                actor_map = {}
        return rows, total, available_event_types, available_entity_names, actor_map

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

    @staticmethod
    def _specialization_response(
        hospital_id: int, row: Specialization, is_active: bool
    ) -> SpecializationResponse:
        return SpecializationResponse(
            specialization_id=row.specialization_id,
            hospital_id=hospital_id,
            specialization_name=row.specialization_name,
            is_active=is_active,
        )

    def list_departments(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: DepartmentSortField = "department_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> DepartmentListResponse:
        hospital_id = _require_admin(context)
        rows, total, active_count, inactive_count = self.repository.list_departments(
            hospital_id,
            search=search,
            is_active=is_active,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return DepartmentListResponse(
            items=[self._department_response(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            active_count=active_count,
            inactive_count=inactive_count,
        )

    def get_department(self, context: HospitalContext, department_id: int) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        return self._department_response(self.repository.get_department(hospital_id, department_id))

    def create_department(
        self, context: HospitalContext, payload: DepartmentCreateRequest, correlation_id: str | None
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        if self.repository.department_name_exists(hospital_id, payload.department_name):
            raise ConflictError(
                "A department with this name already exists in the active hospital."
            )
        row = Department(
            hospital_id=hospital_id,
            department_name=payload.department_name,
            description=payload.description,
            is_active=True,
        )
        self.repository.session.add(row)
        self.repository.session.flush()
        self.repository._audit(
            hospital_id,
            context.user_id,
            "DepartmentCreated",
            "Department",
            str(row.department_id),
            f"Created department '{payload.department_name}'.",
            correlation_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return self._department_response(row)

    def update_department(
        self,
        context: HospitalContext,
        department_id: int,
        payload: DepartmentUpdateRequest,
        correlation_id: str | None,
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        row = self.repository.get_department(hospital_id, department_id)
        changes = payload.model_dump(exclude_unset=True)
        if (
            "department_name" in changes
            and changes["department_name"] is not None
            and self.repository.department_name_exists(
                hospital_id,
                str(changes["department_name"]),
                exclude_department_id=department_id,
            )
        ):
            raise ConflictError(
                "A department with this name already exists in the active hospital."
            )
        for field, value in changes.items():
            setattr(row, field, value)
        self.repository._audit(
            hospital_id,
            context.user_id,
            "DepartmentUpdated",
            "Department",
            str(department_id),
            f"Updated department fields: {', '.join(sorted(changes))}.",
            correlation_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return self._department_response(row)

    def set_department_active(
        self,
        context: HospitalContext,
        department_id: int,
        is_active: bool,
        correlation_id: str | None,
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        row = self.repository.get_department(hospital_id, department_id)
        row.is_active = is_active
        self.repository._audit(
            hospital_id,
            context.user_id,
            "DepartmentActivated" if is_active else "DepartmentDeactivated",
            "Department",
            str(department_id),
            f"{'Activated' if is_active else 'Deactivated'} department '{row.department_name}'.",
            correlation_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return self._department_response(row)

    def list_specializations(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: SpecializationSortField = "specialization_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> SpecializationListResponse:
        hospital_id = _require_admin(context)
        rows, total, active_count, inactive_count = self.repository.list_specializations(
            hospital_id,
            search=search,
            is_active=is_active,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return SpecializationListResponse(
            items=[self._specialization_response(hospital_id, row, active) for row, active in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            active_count=active_count,
            inactive_count=inactive_count,
        )

    def get_specialization(
        self, context: HospitalContext, specialization_id: int
    ) -> SpecializationResponse:
        hospital_id = _require_admin(context)
        row, active = self.repository.get_specialization(hospital_id, specialization_id)
        return self._specialization_response(hospital_id, row, active)

    def add_specialization(
        self,
        context: HospitalContext,
        payload: SpecializationCreateRequest,
        correlation_id: str | None,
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
        return self._specialization_response(hospital_id, row, is_active)

    def set_specialization_active(
        self,
        context: HospitalContext,
        specialization_id: int,
        is_active: bool,
        correlation_id: str | None,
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
        return self._specialization_response(hospital_id, row, active)

    def list_audit_logs(
        self,
        context: HospitalContext,
        *,
        event_type: str | None = None,
        entity_name: str | None = None,
        search: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> AuditLogListResponse:
        hospital_id = _require_admin(context)
        rows, total, available_events, available_entities, actor_map = (
            self.repository.list_hospital_audit_logs(
                hospital_id,
                event_type=event_type,
                entity_name=entity_name,
                search=search,
                date_from=date_from,
                date_to=date_to,
                page=page,
                page_size=page_size,
            )
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return AuditLogListResponse(
            items=[
                AuditLogItem(
                    audit_event_id=r.audit_event_id,
                    actor_user_id=r.actor_user_id,
                    actor_display_name=(
                        actor_map[r.actor_user_id][0]
                        if r.actor_user_id in actor_map
                        else None
                    ),
                    actor_email=(
                        actor_map[r.actor_user_id][1]
                        if r.actor_user_id in actor_map
                        else None
                    ),
                    event_type=r.event_type,
                    entity_name=r.entity_name,
                    entity_id=r.entity_id,
                    event_summary=r.event_summary,
                    occurred_at=r.occurred_at,
                    hospital_id=r.hospital_id,
                    correlation_id=str(r.correlation_id) if r.correlation_id else None,
                    outcome=(
                        "Denied"
                        if "Denied" in r.event_type
                        else ("Failure" if "Failed" in r.event_type else "Success")
                    ),
                )
                for r in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            available_event_types=available_events,
            available_entity_names=available_entities,
        )
