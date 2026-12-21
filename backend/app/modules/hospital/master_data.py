"""Persistence and application services for hospital-scoped master data."""

import math
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import DoctorDepartment, DoctorSpecialization
from app.modules.hospital.context import HospitalContext, validate_hospital_id_value
from app.modules.hospital.master_data_schemas import (
    DepartmentCreateRequest,
    DepartmentListResponse,
    DepartmentRef,
    DepartmentResponse,
    DepartmentSortField,
    DepartmentUpdateRequest,
    GlobalSpecializationCatalogItem,
    GlobalSpecializationCatalogResponse,
    SortDirection,
    SpecializationCreateRequest,
    SpecializationListResponse,
    SpecializationRef,
    SpecializationResponse,
    SpecializationSortField,
    SpecializationUpdateRequest,
)
from app.modules.hospital.models import (
    Department,
    DepartmentSpecialization,
    HospitalDoctor,
    HospitalSpecialization,
    Specialization,
)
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
        department_id: int | None = None,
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

        filters = [
            HospitalSpecialization.hospital_id == hospital_id,
            (Specialization.hospital_id.is_(None)) | (Specialization.hospital_id == hospital_id),
        ]
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Specialization.specialization_name).contains(term, autoescape=True)
                )
        if is_active is not None:
            filters.append(HospitalSpecialization.is_active.is_(is_active))
        if department_id is not None:
            dept_spec_ids = select(DepartmentSpecialization.specialization_id).where(
                DepartmentSpecialization.hospital_id == hospital_id,
                DepartmentSpecialization.department_id == department_id,
                DepartmentSpecialization.is_active == True,  # noqa: E712
            )
            filters.append(HospitalSpecialization.specialization_id.in_(dept_spec_ids))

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
                (Specialization.hospital_id.is_(None))
                | (Specialization.hospital_id == hospital_id),
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Specialization was not found in the active hospital.")
        spec, active = row
        return spec, bool(active)

    def add_specialization(
        self,
        hospital_id: int,
        *,
        specialization_id: int | None,
        specialization_name: str | None,
        description: str | None,
        is_active: bool,
        department_ids: list[int],
        actor_user_id: int,
        correlation_id: str | None,
    ) -> tuple[Specialization, bool]:
        if specialization_id is not None:
            specialization = self.session.execute(
                select(Specialization).where(
                    Specialization.specialization_id == specialization_id,
                    Specialization.source_type == "Global",
                    Specialization.hospital_id.is_(None),
                )
            ).scalar_one_or_none()
            if specialization is None:
                raise NotFoundError(
                    "Specialization was not found in the SuperAdmin-managed global catalogue."
                )
            if not bool(specialization.is_active):
                raise DomainValidationError(
                    "This global specialization is inactive and cannot be adopted.",
                    error_code="inactive_global_specialization",
                )
            existing = self.session.execute(
                select(HospitalSpecialization).where(
                    HospitalSpecialization.hospital_id == hospital_id,
                    HospitalSpecialization.specialization_id == specialization.specialization_id,
                )
            ).scalar_one_or_none()
            if existing is not None:
                raise ConflictError("This specialization is already configured for the hospital.")
            valid_dept_ids = self._validate_active_hospital_departments(hospital_id, department_ids)
            self.session.add(
                HospitalSpecialization(
                    hospital_id=hospital_id,
                    specialization_id=specialization.specialization_id,
                    is_active=True,
                )
            )
            for dept_id in valid_dept_ids:
                self.session.add(
                    DepartmentSpecialization(
                        hospital_id=hospital_id,
                        department_id=dept_id,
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
                (
                    f"Adopted global specialization '{specialization.specialization_name}' "
                    "to hospital."
                ),
                correlation_id,
            )
            return specialization, True

        assert specialization_name is not None
        normalized = specialization_name.strip().lower()
        global_dup = self.session.execute(
            select(Specialization.specialization_id).where(
                Specialization.hospital_id.is_(None),
                Specialization.normalized_name == normalized,
            )
        ).scalar_one_or_none()
        if global_dup is not None:
            raise ConflictError(
                "A global specialization with this name already exists in the catalog. "
                "Adopt it from the global catalog instead."
            )
        local_dup = self.session.execute(
            select(Specialization.specialization_id).where(
                Specialization.hospital_id == hospital_id,
                Specialization.normalized_name == normalized,
            )
        ).scalar_one_or_none()
        if local_dup is not None:
            raise ConflictError(
                f"Specialization '{specialization_name}' already exists in this hospital."
            )

        valid_dept_ids = self._validate_active_hospital_departments(hospital_id, department_ids)

        specialization = Specialization(
            hospital_id=hospital_id,
            specialization_name=specialization_name,
            normalized_name=normalized,
            description=description,
            source_type="HospitalLocal",
            is_active=is_active,
            created_by_user_id=actor_user_id,
        )
        self.session.add(specialization)
        try:
            self.session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                f"Specialization '{specialization_name}' already exists in this hospital."
            ) from exc

        self.session.add(
            HospitalSpecialization(
                hospital_id=hospital_id,
                specialization_id=specialization.specialization_id,
                is_active=is_active,
            )
        )
        for dept_id in valid_dept_ids:
            self.session.add(
                DepartmentSpecialization(
                    hospital_id=hospital_id,
                    department_id=dept_id,
                    specialization_id=specialization.specialization_id,
                    is_active=True,
                )
            )
        self._audit(
            hospital_id,
            actor_user_id,
            "HospitalLocalSpecializationCreated",
            "Specialization",
            str(specialization.specialization_id),
            f"Created hospital-local specialization '{specialization.specialization_name}'.",
            correlation_id,
        )
        return specialization, is_active

    def update_specialization(
        self,
        hospital_id: int,
        specialization_id: int,
        payload: SpecializationUpdateRequest,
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
                (Specialization.hospital_id.is_(None))
                | (Specialization.hospital_id == hospital_id),
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Specialization was not found in the active hospital.")
        mapping, spec = row
        if spec.source_type != "HospitalLocal" or spec.hospital_id != hospital_id:
            raise DomainValidationError(
                "Only hospital-specific specializations can be edited. "
                "Global catalog entries are managed by SuperAdmin.",
                error_code="global_specialization_immutable",
            )

        changes = payload.model_dump(exclude_unset=True)
        if "specialization_name" in changes and changes["specialization_name"] is not None:
            new_name = str(changes["specialization_name"])
            new_norm = new_name.strip().lower()
            global_dup = self.session.execute(
                select(Specialization.specialization_id).where(
                    Specialization.hospital_id.is_(None),
                    Specialization.normalized_name == new_norm,
                )
            ).scalar_one_or_none()
            if global_dup is not None:
                raise ConflictError(
                    "A global specialization with this name already exists in the catalog."
                )
            local_dup = self.session.execute(
                select(Specialization.specialization_id).where(
                    Specialization.hospital_id == hospital_id,
                    Specialization.normalized_name == new_norm,
                    Specialization.specialization_id != specialization_id,
                )
            ).scalar_one_or_none()
            if local_dup is not None:
                raise ConflictError(
                    f"Specialization '{new_name}' already exists in this hospital."
                )
            spec.specialization_name = new_name
            spec.normalized_name = new_norm

        if "description" in changes:
            spec.description = changes["description"]
        if "is_active" in changes and changes["is_active"] is not None:
            next_active = bool(changes["is_active"])
            spec.is_active = next_active
            mapping.is_active = next_active

        if "department_ids" in changes and changes["department_ids"] is not None:
            valid_dept_ids = self._validate_active_hospital_departments(
                hospital_id, list(changes["department_ids"])
            )
            existing_links = list(
                self.session.execute(
                    select(DepartmentSpecialization).where(
                        DepartmentSpecialization.hospital_id == hospital_id,
                        DepartmentSpecialization.specialization_id == specialization_id,
                    )
                ).scalars()
            )
            for link in existing_links:
                self.session.delete(link)
            self.session.flush()
            for dept_id in valid_dept_ids:
                self.session.add(
                    DepartmentSpecialization(
                        hospital_id=hospital_id,
                        department_id=dept_id,
                        specialization_id=specialization_id,
                        is_active=True,
                    )
                )

        spec.updated_at = datetime.now(UTC).replace(tzinfo=None)
        try:
            self.session.flush()
        except IntegrityError as exc:
            raise ConflictError("Duplicate specialization name in this hospital.") from exc

        self._audit(
            hospital_id,
            actor_user_id,
            "HospitalLocalSpecializationUpdated",
            "Specialization",
            str(specialization_id),
            f"Updated hospital-local specialization '{spec.specialization_name}'.",
            correlation_id,
        )
        return spec, bool(mapping.is_active)

    def _validate_active_hospital_departments(
        self, hospital_id: int, department_ids: list[int]
    ) -> list[int]:
        unique_ids = sorted({int(d) for d in department_ids})
        if not unique_ids:
            return []
        rows = self.session.execute(
            select(Department.department_id, Department.is_active).where(
                Department.hospital_id == hospital_id,
                Department.department_id.in_(unique_ids),
            )
        ).all()
        if len(rows) != len(unique_ids):
            raise NotFoundError("One or more selected departments do not belong to this hospital.")
        inactive = [int(did) for did, active in rows if not bool(active)]
        if inactive:
            raise DomainValidationError(
                "Inactive departments cannot be associated with specializations.",
                error_code="inactive_department",
            )
        return unique_ids

    def list_global_specialization_catalogue(
        self, hospital_id: int
    ) -> list[GlobalSpecializationCatalogItem]:
        globals_rows = list(
            self.session.execute(
                select(Specialization)
                .where(
                    Specialization.source_type == "Global",
                    Specialization.hospital_id.is_(None),
                )
                .order_by(Specialization.specialization_name.asc())
            ).scalars()
        )
        adopted_rows = self.session.execute(
            select(
                HospitalSpecialization.specialization_id, HospitalSpecialization.is_active
            ).where(HospitalSpecialization.hospital_id == hospital_id)
        ).all()
        adopted_map = {int(sid): bool(active) for sid, active in adopted_rows}
        return [
            GlobalSpecializationCatalogItem(
                specialization_id=s.specialization_id,
                specialization_name=s.specialization_name,
                is_active=bool(s.is_active),
                adopted=s.specialization_id in adopted_map,
                hospital_is_active=adopted_map.get(s.specialization_id),
            )
            for s in globals_rows
        ]

    def load_department_links_and_doctor_counts(
        self, hospital_id: int, department_ids: list[int]
    ) -> tuple[dict[int, list[SpecializationRef]], dict[int, int]]:
        specs_by_dept: dict[int, list[SpecializationRef]] = {did: [] for did in department_ids}
        doctor_counts: dict[int, int] = {did: 0 for did in department_ids}
        if not department_ids:
            return specs_by_dept, doctor_counts

        try:
            spec_rows = self.session.execute(
                select(
                    DepartmentSpecialization.department_id,
                    Specialization.specialization_id,
                    Specialization.specialization_name,
                    HospitalSpecialization.is_active,
                )
                .join(
                    Specialization,
                    Specialization.specialization_id == DepartmentSpecialization.specialization_id,
                )
                .join(
                    HospitalSpecialization,
                    (HospitalSpecialization.hospital_id == DepartmentSpecialization.hospital_id)
                    & (
                        HospitalSpecialization.specialization_id
                        == DepartmentSpecialization.specialization_id
                    ),
                )
                .where(
                    DepartmentSpecialization.hospital_id == hospital_id,
                    DepartmentSpecialization.department_id.in_(department_ids),
                    DepartmentSpecialization.is_active == True,  # noqa: E712
                )
                .order_by(Specialization.specialization_name.asc())
            ).all()
            for dept_id, spec_id, spec_name, hosp_active in spec_rows:
                specs_by_dept.setdefault(int(dept_id), []).append(
                    SpecializationRef(
                        specialization_id=int(spec_id),
                        specialization_name=str(spec_name),
                        is_active=bool(hosp_active),
                    )
                )
        except OperationalError:
            pass

        try:
            doc_rows = self.session.execute(
                select(DoctorDepartment.department_id, func.count(DoctorDepartment.doctor_id))
                .join(
                    HospitalDoctor,
                    (HospitalDoctor.hospital_id == DoctorDepartment.hospital_id)
                    & (HospitalDoctor.doctor_id == DoctorDepartment.doctor_id),
                )
                .where(
                    DoctorDepartment.hospital_id == hospital_id,
                    DoctorDepartment.department_id.in_(department_ids),
                    HospitalDoctor.doctor_status != "Suspended",
                )
                .group_by(DoctorDepartment.department_id)
            ).all()
            for dept_id, cnt in doc_rows:
                doctor_counts[int(dept_id)] = int(cnt or 0)
        except OperationalError:
            pass

        return specs_by_dept, doctor_counts

    def load_specialization_departments(
        self, hospital_id: int, specialization_ids: list[int]
    ) -> dict[int, list[DepartmentRef]]:
        depts_by_spec: dict[int, list[DepartmentRef]] = {sid: [] for sid in specialization_ids}
        if not specialization_ids:
            return depts_by_spec
        try:
            rows = self.session.execute(
                select(
                    DepartmentSpecialization.specialization_id,
                    Department.department_id,
                    Department.department_name,
                    Department.is_active,
                )
                .join(
                    Department,
                    Department.department_id == DepartmentSpecialization.department_id,
                )
                .where(
                    DepartmentSpecialization.hospital_id == hospital_id,
                    DepartmentSpecialization.specialization_id.in_(specialization_ids),
                    DepartmentSpecialization.is_active == True,  # noqa: E712
                )
                .order_by(Department.department_name.asc())
            ).all()
            for spec_id, dept_id, dept_name, dept_active in rows:
                depts_by_spec.setdefault(int(spec_id), []).append(
                    DepartmentRef(
                        department_id=int(dept_id),
                        department_name=str(dept_name),
                        is_active=bool(dept_active),
                    )
                )
        except OperationalError:
            pass
        return depts_by_spec

    def replace_specialization_departments(
        self,
        hospital_id: int,
        specialization_id: int,
        department_ids: list[int],
        actor_user_id: int,
        correlation_id: str | None,
    ) -> tuple[Specialization, bool]:
        spec, active = self.get_specialization(hospital_id, specialization_id)
        if not (bool(active) and bool(spec.is_active)):
            raise DomainValidationError(
                "Inactive specializations cannot be associated with departments.",
                error_code="inactive_specialization",
            )
        valid_dept_ids = self._validate_active_hospital_departments(hospital_id, department_ids)

        existing = list(
            self.session.execute(
                select(DepartmentSpecialization).where(
                    DepartmentSpecialization.hospital_id == hospital_id,
                    DepartmentSpecialization.specialization_id == specialization_id,
                )
            ).scalars()
        )
        for row in existing:
            self.session.delete(row)
        self.session.flush()

        for dept_id in valid_dept_ids:
            self.session.add(
                DepartmentSpecialization(
                    hospital_id=hospital_id,
                    department_id=dept_id,
                    specialization_id=specialization_id,
                    is_active=True,
                )
            )
        self._audit(
            hospital_id,
            actor_user_id,
            "HospitalSpecializationDepartmentsUpdated",
            "HospitalSpecialization",
            str(specialization_id),
            f"Updated department associations ({len(valid_dept_ids)}) for "
            f"specialization '{spec.specialization_name}'.",
            correlation_id,
        )
        return spec, active

    def replace_department_specializations(
        self,
        hospital_id: int,
        department_id: int,
        specialization_ids: list[int],
        actor_user_id: int,
        correlation_id: str | None,
    ) -> Department:
        dept = self.get_department(hospital_id, department_id)
        unique_spec_ids = sorted({int(s) for s in specialization_ids})
        if unique_spec_ids:
            rows = self.session.execute(
                select(
                    HospitalSpecialization.specialization_id,
                    HospitalSpecialization.is_active,
                    Specialization.is_active,
                )
                .join(
                    Specialization,
                    Specialization.specialization_id == HospitalSpecialization.specialization_id,
                )
                .where(
                    HospitalSpecialization.hospital_id == hospital_id,
                    HospitalSpecialization.specialization_id.in_(unique_spec_ids),
                    (Specialization.hospital_id.is_(None))
                    | (Specialization.hospital_id == hospital_id),
                )
            ).all()
            if len(rows) != len(unique_spec_ids):
                raise NotFoundError(
                    "One or more selected specializations are not adopted by this hospital."
                )
            for _sid, hosp_active, global_active in rows:
                if not (bool(hosp_active) and bool(global_active)):
                    raise DomainValidationError(
                        "Inactive specializations cannot be assigned to a department.",
                        error_code="inactive_specialization",
                    )

        existing = list(
            self.session.execute(
                select(DepartmentSpecialization).where(
                    DepartmentSpecialization.hospital_id == hospital_id,
                    DepartmentSpecialization.department_id == department_id,
                )
            ).scalars()
        )
        for row in existing:
            self.session.delete(row)
        self.session.flush()

        for sid in unique_spec_ids:
            self.session.add(
                DepartmentSpecialization(
                    hospital_id=hospital_id,
                    department_id=department_id,
                    specialization_id=sid,
                    is_active=True,
                )
            )
        self._audit(
            hospital_id,
            actor_user_id,
            "DepartmentSpecializationsUpdated",
            "Department",
            str(department_id),
            f"Updated specialization associations ({len(unique_spec_ids)}) for "
            f"department '{dept.department_name}'.",
            correlation_id,
        )
        return dept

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
        if (
            specialization.source_type == "HospitalLocal"
            and specialization.hospital_id == hospital_id
        ):
            specialization.is_active = is_active
            specialization.updated_at = datetime.now(UTC).replace(tzinfo=None)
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

    def load_specialization_doctor_counts(
        self, hospital_id: int, specialization_ids: list[int]
    ) -> dict[int, int]:
        counts: dict[int, int] = {sid: 0 for sid in specialization_ids}
        if not specialization_ids:
            return counts
        try:
            rows = self.session.execute(
                select(
                    DoctorSpecialization.specialization_id,
                    func.count(func.distinct(DoctorSpecialization.doctor_id)),
                )
                .join(
                    HospitalDoctor,
                    (HospitalDoctor.hospital_id == hospital_id)
                    & (HospitalDoctor.doctor_id == DoctorSpecialization.doctor_id),
                )
                .where(
                    DoctorSpecialization.specialization_id.in_(specialization_ids),
                    HospitalDoctor.doctor_status != "Suspended",
                )
                .group_by(DoctorSpecialization.specialization_id)
            ).all()
            for sid, cnt in rows:
                counts[int(sid)] = int(cnt or 0)
        except OperationalError:
            pass
        return counts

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
    def _department_response(
        row: Department,
        *,
        doctor_count: int = 0,
        associated_specializations: list[SpecializationRef] | None = None,
    ) -> DepartmentResponse:
        return DepartmentResponse(
            department_id=row.department_id,
            hospital_id=row.hospital_id,
            department_name=row.department_name,
            description=row.description,
            is_active=bool(row.is_active),
            doctor_count=doctor_count,
            associated_specializations=associated_specializations or [],
        )

    @staticmethod
    def _specialization_response(
        hospital_id: int,
        row: Specialization,
        is_active: bool,
        *,
        departments: list[DepartmentRef] | None = None,
        doctor_count: int = 0,
    ) -> SpecializationResponse:
        return SpecializationResponse(
            specialization_id=row.specialization_id,
            hospital_id=hospital_id,
            specialization_name=row.specialization_name,
            description=row.description,
            source_type="HospitalLocal" if row.source_type == "HospitalLocal" else "Global",
            is_active=is_active,
            doctor_count=doctor_count,
            departments=departments or [],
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
        dept_ids = [r.department_id for r in rows]
        specs_by_dept, doc_counts = self.repository.load_department_links_and_doctor_counts(
            hospital_id, dept_ids
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return DepartmentListResponse(
            items=[
                self._department_response(
                    row,
                    doctor_count=doc_counts.get(row.department_id, 0),
                    associated_specializations=specs_by_dept.get(row.department_id, []),
                )
                for row in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            active_count=active_count,
            inactive_count=inactive_count,
        )

    def get_department(self, context: HospitalContext, department_id: int) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        row = self.repository.get_department(hospital_id, department_id)
        specs_by_dept, doc_counts = self.repository.load_department_links_and_doctor_counts(
            hospital_id, [department_id]
        )
        return self._department_response(
            row,
            doctor_count=doc_counts.get(department_id, 0),
            associated_specializations=specs_by_dept.get(department_id, []),
        )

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
        if not is_active and bool(row.is_active):
            _, doc_counts = self.repository.load_department_links_and_doctor_counts(
                hospital_id, [department_id]
            )
            if doc_counts.get(department_id, 0) > 0:
                raise ConflictError(
                    "Cannot deactivate department while active doctors are assigned to it. "
                    "Reassign doctors first."
                )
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
        specs_by_dept, doc_counts = self.repository.load_department_links_and_doctor_counts(
            hospital_id, [department_id]
        )
        return self._department_response(
            row,
            doctor_count=doc_counts.get(department_id, 0),
            associated_specializations=specs_by_dept.get(department_id, []),
        )

    def list_specializations(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        department_id: int | None = None,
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
            department_id=department_id,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        spec_ids = [r.specialization_id for r, _ in rows]
        depts_by_spec = self.repository.load_specialization_departments(hospital_id, spec_ids)
        doc_counts = self.repository.load_specialization_doctor_counts(hospital_id, spec_ids)
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return SpecializationListResponse(
            items=[
                self._specialization_response(
                    hospital_id,
                    row,
                    active,
                    departments=depts_by_spec.get(row.specialization_id, []),
                    doctor_count=doc_counts.get(row.specialization_id, 0),
                )
                for row, active in rows
            ],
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
        depts_by_spec = self.repository.load_specialization_departments(
            hospital_id, [specialization_id]
        )
        doc_counts = self.repository.load_specialization_doctor_counts(
            hospital_id, [specialization_id]
        )
        return self._specialization_response(
            hospital_id,
            row,
            active,
            departments=depts_by_spec.get(specialization_id, []),
            doctor_count=doc_counts.get(specialization_id, 0),
        )

    def add_specialization(
        self,
        context: HospitalContext,
        payload: SpecializationCreateRequest,
        correlation_id: str | None,
    ) -> SpecializationResponse:
        hospital_id = _require_admin(context)
        try:
            row, is_active = self.repository.add_specialization(
                hospital_id,
                specialization_id=payload.specialization_id,
                specialization_name=payload.specialization_name,
                description=payload.description,
                is_active=payload.is_active,
                department_ids=payload.department_ids,
                actor_user_id=context.user_id,
                correlation_id=correlation_id,
            )
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            raise
        depts_by_spec = self.repository.load_specialization_departments(
            hospital_id, [row.specialization_id]
        )
        return self._specialization_response(
            hospital_id,
            row,
            is_active,
            departments=depts_by_spec.get(row.specialization_id, []),
        )

    def update_specialization(
        self,
        context: HospitalContext,
        specialization_id: int,
        payload: SpecializationUpdateRequest,
        correlation_id: str | None,
    ) -> SpecializationResponse:
        hospital_id = _require_admin(context)
        try:
            row, is_active = self.repository.update_specialization(
                hospital_id,
                specialization_id,
                payload,
                context.user_id,
                correlation_id,
            )
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            raise
        depts_by_spec = self.repository.load_specialization_departments(
            hospital_id, [row.specialization_id]
        )
        doc_counts = self.repository.load_specialization_doctor_counts(
            hospital_id, [row.specialization_id]
        )
        return self._specialization_response(
            hospital_id,
            row,
            is_active,
            departments=depts_by_spec.get(row.specialization_id, []),
            doctor_count=doc_counts.get(row.specialization_id, 0),
        )

    def list_global_specialization_catalogue(
        self, context: HospitalContext
    ) -> GlobalSpecializationCatalogResponse:
        hospital_id = _require_admin(context)
        items = self.repository.list_global_specialization_catalogue(hospital_id)
        return GlobalSpecializationCatalogResponse(items=items, total=len(items))

    def replace_specialization_departments(
        self,
        context: HospitalContext,
        specialization_id: int,
        department_ids: list[int],
        correlation_id: str | None,
    ) -> SpecializationResponse:
        hospital_id = _require_admin(context)
        try:
            row, active = self.repository.replace_specialization_departments(
                hospital_id, specialization_id, department_ids, context.user_id, correlation_id
            )
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            raise
        depts_by_spec = self.repository.load_specialization_departments(
            hospital_id, [specialization_id]
        )
        return self._specialization_response(
            hospital_id,
            row,
            active,
            departments=depts_by_spec.get(specialization_id, []),
        )

    def replace_department_specializations(
        self,
        context: HospitalContext,
        department_id: int,
        specialization_ids: list[int],
        correlation_id: str | None,
    ) -> DepartmentResponse:
        hospital_id = _require_admin(context)
        try:
            row = self.repository.replace_department_specializations(
                hospital_id, department_id, specialization_ids, context.user_id, correlation_id
            )
            self.repository.commit()
        except Exception:
            self.repository.rollback()
            raise
        specs_by_dept, doc_counts = self.repository.load_department_links_and_doctor_counts(
            hospital_id, [department_id]
        )
        return self._department_response(
            row,
            doctor_count=doc_counts.get(department_id, 0),
            associated_specializations=specs_by_dept.get(department_id, []),
        )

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
