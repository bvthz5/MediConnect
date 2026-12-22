"""Repository and service layer for SuperAdmin Clinical Directory administration."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

import app.database.models  # noqa: F401
from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.invitation_selector import acquire_identity_write_lock
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.platform.clinical_schemas import (
    DepartmentSortField,
    DoctorSortField,
    PlatformDepartmentAssignedDoctorItem,
    PlatformDepartmentCreateRequest,
    PlatformDepartmentDetailResponse,
    PlatformDepartmentItem,
    PlatformDepartmentListResponse,
    PlatformDepartmentUpdateRequest,
    PlatformDoctorAffiliationCreateRequest,
    PlatformDoctorAffiliationItem,
    PlatformDoctorAffiliationUpdateRequest,
    PlatformDoctorCreateRequest,
    PlatformDoctorDepartmentAssignmentItem,
    PlatformDoctorDepartmentsReplaceRequest,
    PlatformDoctorDetailResponse,
    PlatformDoctorLeaveItem,
    PlatformDoctorListResponse,
    PlatformDoctorScheduleSummary,
    PlatformDoctorSpecializationAssignmentItem,
    PlatformDoctorSpecializationsReplaceRequest,
    PlatformDoctorSummary,
    PlatformDoctorUpdateRequest,
    PlatformDoctorWorkingHourItem,
    PlatformHospitalSpecializationAdoptionItem,
    PlatformHospitalSpecializationAdoptionResponse,
    SortDirection,
)
from app.modules.platform.service import (
    PENDING_INVITE_PREFIX,
    _correlation_uuid,
    _require_super_admin,
    enrich_audit_events,
)
from app.modules.scheduling.models import AppointmentSlot, DoctorLeave, DoctorWorkingHour
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider


@dataclass(frozen=True, slots=True)
class PlatformClinicalRepository:
    """SQLAlchemy repository for SuperAdmin Clinical Directory administration."""

    session: Session

    def get_hospital(self, hospital_id: int) -> Hospital:
        row = self.session.execute(
            select(Hospital).where(Hospital.hospital_id == hospital_id)
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(f"Hospital {hospital_id} was not found.")
        return row

    def get_department_with_hospital(self, department_id: int) -> tuple[Department, Hospital]:
        row = self.session.execute(
            select(Department, Hospital)
            .join(Hospital, Hospital.hospital_id == Department.hospital_id)
            .where(Department.department_id == department_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Department {department_id} was not found.")
        return row[0], row[1]

    def get_doctor_with_user(self, doctor_id: int) -> tuple[Doctor, UserAccount]:
        row = self.session.execute(
            select(Doctor, UserAccount)
            .join(UserAccount, UserAccount.user_id == Doctor.user_id)
            .where(Doctor.doctor_id == doctor_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Doctor {doctor_id} was not found.")
        return row[0], row[1]

    def get_role(self, role_name: str) -> Role:
        role = self.session.execute(
            select(Role).where(Role.role_name == role_name)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError(f"Canonical role '{role_name}' was not found.")
        return role

    def add_audit(
        self,
        *,
        actor_user_id: int,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        summary: str,
        correlation_id: str | None,
        hospital_id: int | None,
    ) -> None:
        if hospital_id is None and get_settings().db_rls_enabled:
            return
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
            raise ConflictError("A conflicting clinical directory record already exists.") from exc
        except Exception:
            self.session.rollback()
            raise

    # -----------------------------------------------------------------------
    # Hydrators
    # -----------------------------------------------------------------------

    def hydrate_doctors(
        self, pairs: list[tuple[Doctor, UserAccount]]
    ) -> list[PlatformDoctorSummary]:
        if not pairs:
            return []
        doctor_ids = [d.doctor_id for d, _ in pairs]
        user_ids = [u.user_id for _, u in pairs]

        # Memberships for Doctor role
        membership_rows = self.session.execute(
            select(
                HospitalMembership.user_id,
                HospitalMembership.hospital_id,
                HospitalMembership.is_active,
            )
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.user_id.in_(user_ids),
                Role.role_name == RoleName.DOCTOR.value,
            )
        ).all()
        membership_map = {
            (int(uid), int(hid)): bool(active) for uid, hid, active in membership_rows
        }

        # HospitalDoctor affiliations
        aff_rows = self.session.execute(
            select(HospitalDoctor, Hospital)
            .join(Hospital, Hospital.hospital_id == HospitalDoctor.hospital_id)
            .where(HospitalDoctor.doctor_id.in_(doctor_ids))
            .order_by(Hospital.hospital_name.asc())
        ).all()
        user_by_doc = {d.doctor_id: u.user_id for d, u in pairs}
        aff_map: dict[int, list[PlatformDoctorAffiliationItem]] = {did: [] for did in doctor_ids}
        for hd, h in aff_rows:
            uid = user_by_doc[hd.doctor_id]
            aff_map[hd.doctor_id].append(
                PlatformDoctorAffiliationItem(
                    hospital_doctor_id=hd.hospital_doctor_id,
                    hospital_id=h.hospital_id,
                    hospital_code=h.hospital_code,
                    hospital_name=h.hospital_name,
                    doctor_status=hd.doctor_status,
                    is_online_enabled=bool(hd.is_online_enabled),
                    membership_active=membership_map.get((uid, h.hospital_id), False),
                    joined_at=hd.joined_at,
                )
            )

        # Department assignments
        dept_map: dict[int, list[PlatformDoctorDepartmentAssignmentItem]] = {
            did: [] for did in doctor_ids
        }
        try:
            dept_rows = self.session.execute(
                select(DoctorDepartment.doctor_id, Department, Hospital)
                .join(Department, Department.department_id == DoctorDepartment.department_id)
                .join(Hospital, Hospital.hospital_id == Department.hospital_id)
                .where(DoctorDepartment.doctor_id.in_(doctor_ids))
                .order_by(Hospital.hospital_name.asc(), Department.department_name.asc())
            ).all()
            for did, dept, hosp in dept_rows:
                dept_map[int(did)].append(
                    PlatformDoctorDepartmentAssignmentItem(
                        department_id=dept.department_id,
                        department_name=dept.department_name,
                        hospital_id=hosp.hospital_id,
                        hospital_code=hosp.hospital_code,
                        hospital_name=hosp.hospital_name,
                        is_active=bool(dept.is_active),
                    )
                )
        except SQLAlchemyError:
            pass

        # Specialization assignments
        spec_map: dict[int, list[PlatformDoctorSpecializationAssignmentItem]] = {
            did: [] for did in doctor_ids
        }
        try:
            spec_rows = self.session.execute(
                select(DoctorSpecialization.doctor_id, Specialization)
                .join(
                    Specialization,
                    Specialization.specialization_id == DoctorSpecialization.specialization_id,
                )
                .where(DoctorSpecialization.doctor_id.in_(doctor_ids))
                .order_by(Specialization.specialization_name.asc())
            ).all()
            for did, spec in spec_rows:
                spec_map[int(did)].append(
                    PlatformDoctorSpecializationAssignmentItem(
                        specialization_id=spec.specialization_id,
                        specialization_name=spec.specialization_name,
                        is_active=bool(spec.is_active),
                    )
                )
        except SQLAlchemyError:
            pass

        return [
            PlatformDoctorSummary(
                doctor_id=d.doctor_id,
                user_id=u.user_id,
                first_name=d.first_name,
                last_name=d.last_name,
                display_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                email=u.email or "",
                identity_provider=u.identity_provider,
                external_subject_id=u.external_subject_id,
                identity_linked=not u.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                account_status=u.account_status,
                professional_registration_no=d.professional_registration_no,
                profile_summary=d.profile_summary,
                is_online_enabled=bool(d.is_online_enabled),
                doctor_status=d.doctor_status,
                activated_at=d.activated_at,
                created_at=d.created_at,
                affiliations=aff_map.get(d.doctor_id, []),
                departments=dept_map.get(d.doctor_id, []),
                specializations=spec_map.get(d.doctor_id, []),
            )
            for d, u in pairs
        ]


class PlatformClinicalService:
    """Application service for hospital-aware SuperAdmin Clinical Directory operations."""

    def __init__(self, repository: PlatformClinicalRepository) -> None:
        self.repository = repository

    # =======================================================================
    # A. DEPARTMENTS
    # =======================================================================

    def list_departments(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: DepartmentSortField = "department_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformDepartmentListResponse:
        _require_super_admin(principal)
        base_filters: list[ColumnElement[bool]] = []
        if hospital_id is not None:
            self.repository.get_hospital(hospital_id)
            base_filters.append(Department.hospital_id == hospital_id)

        counts_row = self.repository.session.execute(
            select(
                func.coalesce(
                    func.sum(case((Department.is_active == True, 1), else_=0)),  # noqa: E712
                    0,
                ),
                func.coalesce(
                    func.sum(case((Department.is_active == False, 1), else_=0)),  # noqa: E712
                    0,
                ),
            ).where(*base_filters)
        ).one()
        active_count = int(counts_row[0] or 0)
        inactive_count = int(counts_row[1] or 0)

        filters = list(base_filters)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Department.department_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(Department.description, "")).contains(
                        term, autoescape=True
                    )
                    | func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_code).contains(term, autoescape=True)
                )
        if is_active is not None:
            filters.append(Department.is_active == bool(is_active))

        total = int(
            self.repository.session.execute(
                select(func.count(Department.department_id))
                .join(Hospital, Hospital.hospital_id == Department.hospital_id)
                .where(*filters)
            ).scalar_one()
        )

        sort_map: dict[str, Any] = {
            "department_name": Department.department_name,
            "is_active": Department.is_active,
            "department_id": Department.department_id,
            "hospital_name": Hospital.hospital_name,
        }
        sort_col = sort_map.get(sort_by, Department.department_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        rows = self.repository.session.execute(
            select(Department, Hospital)
            .join(Hospital, Hospital.hospital_id == Department.hospital_id)
            .where(*filters)
            .order_by(order_expr, Department.department_id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        dept_ids = [d.department_id for d, _ in rows]
        doc_count_map: dict[int, int] = {}
        active_doc_count_map: dict[int, int] = {}
        if dept_ids:
            try:
                cnt_rows = self.repository.session.execute(
                    select(
                        DoctorDepartment.department_id,
                        func.count(func.distinct(DoctorDepartment.doctor_id)),
                        func.coalesce(
                            func.sum(case((Doctor.doctor_status == "Active", 1), else_=0)), 0
                        ),
                    )
                    .join(Doctor, Doctor.doctor_id == DoctorDepartment.doctor_id)
                    .where(DoctorDepartment.department_id.in_(dept_ids))
                    .group_by(DoctorDepartment.department_id)
                ).all()
                for cnt_row in cnt_rows:
                    doc_count_map[int(cnt_row[0])] = int(cnt_row[1] or 0)
                    active_doc_count_map[int(cnt_row[0])] = int(cnt_row[2] or 0)
            except SQLAlchemyError:
                pass

        items = [
            PlatformDepartmentItem(
                department_id=d.department_id,
                hospital_id=h.hospital_id,
                hospital_code=h.hospital_code,
                hospital_name=h.hospital_name,
                department_name=d.department_name,
                description=d.description,
                is_active=bool(d.is_active),
                doctor_count=doc_count_map.get(d.department_id, 0),
                active_doctor_count=active_doc_count_map.get(d.department_id, 0),
            )
            for d, h in rows
        ]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformDepartmentListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            active_count=active_count,
            inactive_count=inactive_count,
        )

    def get_department_detail(
        self, principal: AuthenticatedPrincipal, department_id: int
    ) -> PlatformDepartmentDetailResponse:
        _require_super_admin(principal)
        dept, hosp = self.repository.get_department_with_hospital(department_id)

        assigned_doctors: list[PlatformDepartmentAssignedDoctorItem] = []
        try:
            doc_rows = self.repository.session.execute(
                select(Doctor, UserAccount, HospitalDoctor)
                .join(DoctorDepartment, DoctorDepartment.doctor_id == Doctor.doctor_id)
                .join(UserAccount, UserAccount.user_id == Doctor.user_id)
                .outerjoin(
                    HospitalDoctor,
                    (HospitalDoctor.doctor_id == Doctor.doctor_id)
                    & (HospitalDoctor.hospital_id == dept.hospital_id),
                )
                .where(DoctorDepartment.department_id == department_id)
                .order_by(Doctor.last_name.asc(), Doctor.first_name.asc())
            ).all()
            doc_ids = [d.doctor_id for d, _, _ in doc_rows]
            spec_map: dict[int, list[str]] = {did: [] for did in doc_ids}
            if doc_ids:
                for did, sname in self.repository.session.execute(
                    select(DoctorSpecialization.doctor_id, Specialization.specialization_name)
                    .join(
                        Specialization,
                        Specialization.specialization_id
                        == DoctorSpecialization.specialization_id,
                    )
                    .where(DoctorSpecialization.doctor_id.in_(doc_ids))
                    .order_by(Specialization.specialization_name.asc())
                ).all():
                    spec_map[int(did)].append(str(sname))
            for d, u, hd in doc_rows:
                assigned_doctors.append(
                    PlatformDepartmentAssignedDoctorItem(
                        doctor_id=d.doctor_id,
                        user_id=u.user_id,
                        first_name=d.first_name,
                        last_name=d.last_name,
                        display_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                        email=u.email or "",
                        professional_registration_no=d.professional_registration_no,
                        doctor_status=d.doctor_status,
                        hospital_doctor_status=hd.doctor_status if hd else d.doctor_status,
                        account_status=u.account_status,
                        is_online_enabled=bool(
                            hd.is_online_enabled if hd else d.is_online_enabled
                        ),
                        specializations=spec_map.get(d.doctor_id, []),
                    )
                )
        except SQLAlchemyError:
            assigned_doctors = []

        can_delete = len(assigned_doctors) == 0
        delete_block_reason = (
            None
            if can_delete
            else (
                f"{len(assigned_doctors)} doctor(s) are currently assigned to this department. "
                "Reassign doctors or deactivate/archive the department instead."
            )
        )
        audit_rows = list(
            self.repository.session.execute(
                select(AuditEvent)
                .where(
                    AuditEvent.entity_name == "Department",
                    AuditEvent.entity_id == str(department_id),
                )
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(20)
            ).scalars()
        )
        return PlatformDepartmentDetailResponse(
            department_id=dept.department_id,
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            department_name=dept.department_name,
            description=dept.description,
            is_active=bool(dept.is_active),
            doctor_count=len(assigned_doctors),
            active_doctor_count=sum(1 for d in assigned_doctors if d.doctor_status == "Active"),
            assigned_doctors=assigned_doctors,
            can_delete=can_delete,
            delete_block_reason=delete_block_reason,
            department_head_supported=False,
            department_code_supported=False,
            audit_history=enrich_audit_events(self.repository.session, audit_rows),
        )

    def create_department(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformDepartmentCreateRequest,
        correlation_id: str | None,
    ) -> PlatformDepartmentItem:
        _require_super_admin(principal)
        hosp = self.repository.get_hospital(payload.hospital_id)
        dup = self.repository.session.execute(
            select(Department.department_id).where(
                Department.hospital_id == hosp.hospital_id,
                func.lower(Department.department_name) == payload.department_name.lower(),
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError(
                f"Department '{payload.department_name}' already exists in '{hosp.hospital_name}'."
            )
        dept = Department(
            hospital_id=hosp.hospital_id,
            department_name=payload.department_name,
            description=payload.description,
            is_active=True,
        )
        self.repository.session.add(dept)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDepartmentCreated",
            entity_name="Department",
            entity_id=str(dept.department_id),
            summary=(
                f"Created department '{dept.department_name}' in hospital '{hosp.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hosp.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(dept)
        return PlatformDepartmentItem(
            department_id=dept.department_id,
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            department_name=dept.department_name,
            description=dept.description,
            is_active=bool(dept.is_active),
            doctor_count=0,
            active_doctor_count=0,
        )

    def update_department(
        self,
        principal: AuthenticatedPrincipal,
        department_id: int,
        payload: PlatformDepartmentUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformDepartmentItem:
        _require_super_admin(principal)
        dept, hosp = self.repository.get_department_with_hospital(department_id)
        changes = payload.model_dump(exclude_unset=True)
        if "department_name" in changes and changes["department_name"] is not None:
            dup = self.repository.session.execute(
                select(Department.department_id).where(
                    Department.hospital_id == dept.hospital_id,
                    func.lower(Department.department_name)
                    == str(changes["department_name"]).lower(),
                    Department.department_id != department_id,
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ConflictError(
                    "Another department with this name already exists in the hospital."
                )
        for field, value in changes.items():
            setattr(dept, field, value)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDepartmentUpdated",
            entity_name="Department",
            entity_id=str(department_id),
            summary=(
                f"Updated department '{dept.department_name}' ({', '.join(sorted(changes))}) "
                f"in '{hosp.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hosp.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(dept)
        return PlatformDepartmentItem(
            department_id=dept.department_id,
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            department_name=dept.department_name,
            description=dept.description,
            is_active=bool(dept.is_active),
        )

    def set_department_status(
        self,
        principal: AuthenticatedPrincipal,
        department_id: int,
        *,
        is_active: bool,
        archived: bool = False,
        correlation_id: str | None,
    ) -> PlatformDepartmentItem:
        _require_super_admin(principal)
        dept, hosp = self.repository.get_department_with_hospital(department_id)
        dept.is_active = is_active
        event_type = (
            "PlatformDepartmentArchived"
            if archived
            else ("PlatformDepartmentActivated" if is_active else "PlatformDepartmentDeactivated")
        )
        verb = "Archived" if archived else ("Activated" if is_active else "Deactivated")
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="Department",
            entity_id=str(department_id),
            summary=f"{verb} department '{dept.department_name}' in '{hosp.hospital_code}'.",
            correlation_id=correlation_id,
            hospital_id=hosp.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(dept)
        return PlatformDepartmentItem(
            department_id=dept.department_id,
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            department_name=dept.department_name,
            description=dept.description,
            is_active=bool(dept.is_active),
        )

    def delete_department(
        self,
        principal: AuthenticatedPrincipal,
        department_id: int,
        correlation_id: str | None,
    ) -> None:
        _require_super_admin(principal)
        dept, hosp = self.repository.get_department_with_hospital(department_id)
        assigned_count = int(
            self.repository.session.execute(
                select(func.count(DoctorDepartment.doctor_department_id)).where(
                    DoctorDepartment.department_id == department_id
                )
            ).scalar_one()
        )
        if assigned_count > 0:
            raise ConflictError(
                f"Cannot delete department '{dept.department_name}' because {assigned_count} "
                "doctor(s) are still assigned. Reassign doctors or archive the department instead."
            )
        dept_name = dept.department_name
        hosp_id = hosp.hospital_id
        hosp_code = hosp.hospital_code
        self.repository.session.delete(dept)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDepartmentDeleted",
            entity_name="Department",
            entity_id=str(department_id),
            summary=f"Deleted unassigned department '{dept_name}' from '{hosp_code}'.",
            correlation_id=correlation_id,
            hospital_id=hosp_id,
        )
        self.repository.commit()

    # =======================================================================
    # B. DOCTORS
    # =======================================================================

    def list_doctors(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        department_id: int | None = None,
        specialization_id: int | None = None,
        doctor_status: str | None = None,
        account_status: str | None = None,
        search: str | None = None,
        sort_by: DoctorSortField = "last_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformDoctorListResponse:
        _require_super_admin(principal)
        base_filters: list[ColumnElement[bool]] = []
        if hospital_id is not None:
            self.repository.get_hospital(hospital_id)
            hosp_doc_subq = select(HospitalDoctor.doctor_id).where(
                HospitalDoctor.hospital_id == hospital_id
            )
            base_filters.append(Doctor.doctor_id.in_(hosp_doc_subq))

        counts_row = self.repository.session.execute(
            select(
                func.coalesce(
                    func.sum(case((Doctor.doctor_status == "Active", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Doctor.doctor_status == "Pending", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Doctor.doctor_status == "Inactive", 1), else_=0)), 0
                ),
            ).where(*base_filters)
        ).one()
        active_count = int(counts_row[0] or 0)
        pending_count = int(counts_row[1] or 0)
        inactive_count = int(counts_row[2] or 0)

        filters = list(base_filters)
        if department_id is not None:
            dept_subq = select(DoctorDepartment.doctor_id).where(
                DoctorDepartment.department_id == department_id
            )
            filters.append(Doctor.doctor_id.in_(dept_subq))
        if specialization_id is not None:
            spec_subq = select(DoctorSpecialization.doctor_id).where(
                DoctorSpecialization.specialization_id == specialization_id
            )
            filters.append(Doctor.doctor_id.in_(spec_subq))
        if doctor_status:
            if hospital_id is not None:
                status_subq = select(HospitalDoctor.doctor_id).where(
                    HospitalDoctor.hospital_id == hospital_id,
                    HospitalDoctor.doctor_status == doctor_status,
                )
                filters.append(Doctor.doctor_id.in_(status_subq))
            else:
                filters.append(Doctor.doctor_status == doctor_status)
        if account_status:
            filters.append(UserAccount.account_status == account_status)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Doctor.first_name).contains(term, autoescape=True)
                    | func.lower(Doctor.last_name).contains(term, autoescape=True)
                    | func.lower(Doctor.professional_registration_no).contains(
                        term, autoescape=True
                    )
                    | func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                    | func.lower(UserAccount.external_subject_id).contains(term, autoescape=True)
                )

        total = int(
            self.repository.session.execute(
                select(func.count(Doctor.doctor_id))
                .join(UserAccount, UserAccount.user_id == Doctor.user_id)
                .where(*filters)
            ).scalar_one()
        )

        sort_map: dict[str, Any] = {
            "last_name": Doctor.last_name,
            "first_name": Doctor.first_name,
            "doctor_status": Doctor.doctor_status,
            "created_at": Doctor.created_at,
            "doctor_id": Doctor.doctor_id,
        }
        sort_col = sort_map.get(sort_by, Doctor.last_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        rows = self.repository.session.execute(
            select(Doctor, UserAccount)
            .join(UserAccount, UserAccount.user_id == Doctor.user_id)
            .where(*filters)
            .order_by(order_expr, Doctor.doctor_id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        pairs = [(r[0], r[1]) for r in rows]
        items = self.repository.hydrate_doctors(pairs)
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformDoctorListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            active_count=active_count,
            pending_count=pending_count,
            inactive_count=inactive_count,
        )

    def get_doctor_detail(
        self, principal: AuthenticatedPrincipal, doctor_id: int
    ) -> PlatformDoctorDetailResponse:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        summary = self.repository.hydrate_doctors([(doctor, user)])[0]

        working_hours: list[PlatformDoctorWorkingHourItem] = []
        try:
            wh_rows = self.repository.session.execute(
                select(DoctorWorkingHour, Hospital.hospital_name)
                .join(Hospital, Hospital.hospital_id == DoctorWorkingHour.hospital_id)
                .where(DoctorWorkingHour.doctor_id == doctor_id)
                .order_by(
                    Hospital.hospital_name.asc(),
                    DoctorWorkingHour.day_of_week.asc(),
                    DoctorWorkingHour.start_time.asc(),
                )
            ).all()
            working_hours = [
                PlatformDoctorWorkingHourItem(
                    working_hour_id=wh.working_hour_id,
                    hospital_id=wh.hospital_id,
                    hospital_name=str(hname),
                    day_of_week=int(wh.day_of_week),
                    start_time=wh.start_time,
                    end_time=wh.end_time,
                    is_active=bool(wh.is_active),
                )
                for wh, hname in wh_rows
            ]
        except SQLAlchemyError:
            working_hours = []

        leaves: list[PlatformDoctorLeaveItem] = []
        try:
            lv_rows = self.repository.session.execute(
                select(DoctorLeave, Hospital.hospital_name)
                .join(Hospital, Hospital.hospital_id == DoctorLeave.hospital_id)
                .where(DoctorLeave.doctor_id == doctor_id)
                .order_by(DoctorLeave.start_date.desc())
                .limit(20)
            ).all()
            leaves = [
                PlatformDoctorLeaveItem(
                    leave_id=lv.leave_id,
                    hospital_id=lv.hospital_id,
                    hospital_name=str(hname),
                    start_date=lv.start_date,
                    end_date=lv.end_date,
                    leave_reason=lv.leave_reason,
                    is_active=bool(lv.is_active),
                )
                for lv, hname in lv_rows
            ]
        except SQLAlchemyError:
            leaves = []

        sched = PlatformDoctorScheduleSummary()
        try:
            slot_row = self.repository.session.execute(
                select(
                    func.count(AppointmentSlot.slot_id),
                    func.coalesce(
                        func.sum(case((AppointmentSlot.slot_status == "Available", 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(case((AppointmentSlot.slot_status == "Reserved", 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(case((AppointmentSlot.slot_status == "Blocked", 1), else_=0)), 0
                    ),
                ).where(AppointmentSlot.doctor_id == doctor_id)
            ).one()
            appt_row = self.repository.session.execute(
                select(
                    func.coalesce(
                        func.sum(case((Appointment.appointment_status == "Booked", 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(
                            case((Appointment.appointment_status == "Completed", 1), else_=0)
                        ),
                        0,
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (Appointment.appointment_status.in_(["Cancelled", "NoShow"]), 1),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                ).where(Appointment.doctor_id == doctor_id)
            ).one()
            sched = PlatformDoctorScheduleSummary(
                total_slots=int(slot_row[0] or 0),
                available_slots=int(slot_row[1] or 0),
                reserved_slots=int(slot_row[2] or 0),
                blocked_slots=int(slot_row[3] or 0),
                booked_appointments=int(appt_row[0] or 0),
                completed_appointments=int(appt_row[1] or 0),
                cancelled_appointments=int(appt_row[2] or 0),
            )
        except SQLAlchemyError:
            pass

        audit_rows = list(
            self.repository.session.execute(
                select(AuditEvent)
                .where(
                    (
                        AuditEvent.entity_name.in_(
                            ["Doctor", "HospitalDoctor", "DoctorDepartment", "DoctorSpecialization"]
                        )
                        & (AuditEvent.entity_id == str(doctor_id))
                    )
                    | (
                        (AuditEvent.entity_name == "UserAccount")
                        & (AuditEvent.entity_id == str(user.user_id))
                    )
                )
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(25)
            ).scalars()
        )
        return PlatformDoctorDetailResponse(
            **summary.model_dump(),
            working_hours=working_hours,
            leaves=leaves,
            schedule_summary=sched,
            audit_history=enrich_audit_events(self.repository.session, audit_rows),
        )

    def create_doctor(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformDoctorCreateRequest,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        dup_reg = self.repository.session.execute(
            select(Doctor.doctor_id).where(
                func.lower(Doctor.professional_registration_no)
                == payload.professional_registration_no.lower()
            )
        ).scalar_one_or_none()
        if dup_reg is not None:
            raise ConflictError(
                f"A doctor profile with registration number "
                f"'{payload.professional_registration_no}' already exists. Use hospital "
                "affiliations to assign an existing doctor to another hospital."
            )

        hospital: Hospital | None = None
        if payload.hospital_id is not None:
            hospital = self.repository.get_hospital(payload.hospital_id)

        # Resolve or create EntraID UserAccount (never duplicate existing doctor)
        user: UserAccount
        if payload.existing_user_id is not None:
            found_user = self.repository.session.execute(
                select(UserAccount).where(UserAccount.user_id == payload.existing_user_id)
            ).scalar_one_or_none()
            if found_user is None:
                raise NotFoundError(f"UserAccount {payload.existing_user_id} was not found.")
            if found_user.identity_provider != IdentityProvider.ENTRA_ID.value:
                raise DomainValidationError(
                    "Doctor profiles require a Microsoft EntraID workforce account."
                )
            user = found_user
        else:
            assert payload.work_email is not None
            self.repository.session.rollback()
            acquire_identity_write_lock(
                self.repository.session,
                identity_provider=IdentityProvider.ENTRA_ID.value,
                email=payload.work_email,
            )
            if payload.hospital_id is not None:
                hospital = self.repository.get_hospital(payload.hospital_id)
            found_user = None
            if payload.external_subject_id:
                found_user = self.repository.session.execute(
                    select(UserAccount).where(
                        UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                        UserAccount.external_subject_id == payload.external_subject_id,
                    )
                ).scalar_one_or_none()
            if found_user is None:
                found_user = self.repository.session.execute(
                    select(UserAccount).where(
                        UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                        func.lower(UserAccount.email) == payload.work_email,
                    )
                ).scalar_one_or_none()
            if found_user is not None:
                user = found_user
                if (
                    payload.external_subject_id
                    and user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
                ):
                    dup_oid = self.repository.session.execute(
                        select(UserAccount.user_id).where(
                            UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                            UserAccount.external_subject_id == payload.external_subject_id,
                            UserAccount.user_id != user.user_id,
                        )
                    ).scalar_one_or_none()
                    if dup_oid is not None:
                        raise ConflictError(
                            "This Entra Object ID is already linked to another user account."
                        )
                    user.external_subject_id = payload.external_subject_id
                    user.account_status = AccountStatus.ACTIVE.value
            else:
                oid = payload.external_subject_id or f"{PENDING_INVITE_PREFIX}{uuid.uuid4()}"
                linked = not oid.startswith(PENDING_INVITE_PREFIX)
                user = UserAccount(
                    identity_provider=IdentityProvider.ENTRA_ID.value,
                    external_subject_id=oid,
                    email=payload.work_email,
                    display_name=f"Dr. {payload.first_name} {payload.last_name}".strip(),
                    account_status=(
                        AccountStatus.ACTIVE.value if linked else AccountStatus.PENDING.value
                    ),
                )
                self.repository.session.add(user)
                self.repository.session.flush()

        existing_doctor = self.repository.session.execute(
            select(Doctor.doctor_id).where(Doctor.user_id == user.user_id)
        ).scalar_one_or_none()
        if existing_doctor is not None:
            raise ConflictError(
                "This user already has a Doctor professional profile. "
                "Add a hospital affiliation instead of creating a duplicate doctor."
            )

        doctor_role = self.repository.get_role(RoleName.DOCTOR.value)
        existing_ur = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == doctor_role.role_id
            )
        ).scalar_one_or_none()
        if existing_ur is None:
            self.repository.session.add(
                UserRole(user_id=user.user_id, role_id=doctor_role.role_id, is_active=True)
            )
        elif not existing_ur.is_active:
            existing_ur.is_active = True

        doctor = Doctor(
            user_id=user.user_id,
            first_name=payload.first_name,
            last_name=payload.last_name,
            professional_registration_no=payload.professional_registration_no,
            profile_summary=payload.profile_summary,
            is_online_enabled=payload.is_online_enabled,
            doctor_status=payload.doctor_status,
            activated_at=datetime.now(UTC) if payload.doctor_status == "Active" else None,
        )
        self.repository.session.add(doctor)
        self.repository.session.flush()

        # Hospital affiliation + departments (hospital-isolated validation)
        if hospital is not None:
            linked_identity = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
            self.repository.session.add(
                HospitalDoctor(
                    hospital_id=hospital.hospital_id,
                    doctor_id=doctor.doctor_id,
                    doctor_status=payload.doctor_status,
                    is_online_enabled=payload.is_online_enabled,
                )
            )
            existing_hm = self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.hospital_id == hospital.hospital_id,
                    HospitalMembership.user_id == user.user_id,
                    HospitalMembership.role_id == doctor_role.role_id,
                )
            ).scalar_one_or_none()
            if existing_hm is None:
                self.repository.session.add(
                    HospitalMembership(
                        hospital_id=hospital.hospital_id,
                        user_id=user.user_id,
                        role_id=doctor_role.role_id,
                        is_active=bool(
                            linked_identity
                            and user.account_status == AccountStatus.ACTIVE.value
                            and payload.doctor_status == "Active"
                        ),
                    )
                )

            if payload.department_ids:
                unique_dept_ids = sorted(set(payload.department_ids))
                valid_depts = list(
                    self.repository.session.execute(
                        select(Department.department_id).where(
                            Department.hospital_id == hospital.hospital_id,
                            Department.department_id.in_(unique_dept_ids),
                        )
                    ).scalars()
                )
                if len(valid_depts) != len(unique_dept_ids):
                    raise DomainValidationError(
                        "One or more selected departments do not belong to the specified hospital."
                    )
                for did in unique_dept_ids:
                    self.repository.session.add(
                        DoctorDepartment(
                            doctor_id=doctor.doctor_id,
                            department_id=did,
                            hospital_id=hospital.hospital_id,
                        )
                    )

        # Specializations
        if payload.specialization_ids:
            unique_spec_ids = sorted(set(payload.specialization_ids))
            valid_specs = list(
                self.repository.session.execute(
                    select(Specialization.specialization_id).where(
                        Specialization.specialization_id.in_(unique_spec_ids)
                    )
                ).scalars()
            )
            if len(valid_specs) != len(unique_spec_ids):
                raise DomainValidationError("One or more selected specializations were not found.")
            for sid in unique_spec_ids:
                self.repository.session.add(
                    DoctorSpecialization(doctor_id=doctor.doctor_id, specialization_id=sid)
                )

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorCreated",
            entity_name="Doctor",
            entity_id=str(doctor.doctor_id),
            summary=(
                f"Created doctor profile 'Dr. {doctor.first_name} {doctor.last_name}' "
                f"(reg={doctor.professional_registration_no})"
                + (f" affiliated with '{hospital.hospital_code}'." if hospital else ".")
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id if hospital else None,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor.doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def update_doctor(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        payload: PlatformDoctorUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        changes = payload.model_dump(exclude_unset=True)
        if (
            "professional_registration_no" in changes
            and changes["professional_registration_no"] is not None
        ):
            dup = self.repository.session.execute(
                select(Doctor.doctor_id).where(
                    func.lower(Doctor.professional_registration_no)
                    == str(changes["professional_registration_no"]).lower(),
                    Doctor.doctor_id != doctor_id,
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ConflictError(
                    "Another doctor already holds this professional registration number."
                )
        for field, value in changes.items():
            setattr(doctor, field, value)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorUpdated",
            entity_name="Doctor",
            entity_id=str(doctor_id),
            summary=(
                f"Updated doctor 'Dr. {doctor.first_name} {doctor.last_name}' "
                f"fields: {', '.join(sorted(changes))}."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def set_doctor_lifecycle(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        action: str,
        correlation_id: str | None,
        *,
        hospital_id: int | None = None,
        reason: str | None = None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        doctor_role = self.repository.get_role(RoleName.DOCTOR.value)
        reason_note = f" Reason: {reason}." if reason else ""

        if action == "activate":
            doctor.doctor_status = "Active"
            if doctor.activated_at is None:
                doctor.activated_at = datetime.now(UTC)
            if hospital_id is not None:
                hd = self.repository.session.execute(
                    select(HospitalDoctor).where(
                        HospitalDoctor.doctor_id == doctor_id,
                        HospitalDoctor.hospital_id == hospital_id,
                    )
                ).scalar_one_or_none()
                if hd is None:
                    raise NotFoundError("Doctor is not affiliated with this hospital.")
                hd.doctor_status = "Active"
                hm = self.repository.session.execute(
                    select(HospitalMembership).where(
                        HospitalMembership.hospital_id == hospital_id,
                        HospitalMembership.user_id == user.user_id,
                        HospitalMembership.role_id == doctor_role.role_id,
                    )
                ).scalar_one_or_none()
                if hm is not None and not user.external_subject_id.startswith(
                    PENDING_INVITE_PREFIX
                ):
                    hm.is_active = True
            event_type = "PlatformDoctorActivated"
            summary = f"Activated doctor 'Dr. {doctor.first_name} {doctor.last_name}'.{reason_note}"

        elif action == "deactivate":
            if hospital_id is not None:
                hd = self.repository.session.execute(
                    select(HospitalDoctor).where(
                        HospitalDoctor.doctor_id == doctor_id,
                        HospitalDoctor.hospital_id == hospital_id,
                    )
                ).scalar_one_or_none()
                if hd is None:
                    raise NotFoundError("Doctor is not affiliated with this hospital.")
                hd.doctor_status = "Inactive"
            else:
                doctor.doctor_status = "Inactive"
            event_type = "PlatformDoctorDeactivated"
            summary = (
                f"Deactivated doctor 'Dr. {doctor.first_name} {doctor.last_name}'.{reason_note}"
            )

        elif action == "suspend":
            doctor.doctor_status = "Inactive"
            for hd in self.repository.session.execute(
                select(HospitalDoctor).where(HospitalDoctor.doctor_id == doctor_id)
            ).scalars():
                hd.doctor_status = "Inactive"
            for hm in self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.user_id == user.user_id,
                    HospitalMembership.role_id == doctor_role.role_id,
                    HospitalMembership.is_active == True,  # noqa: E712
                )
            ).scalars():
                hm.is_active = False
            event_type = "PlatformDoctorSuspended"
            summary = (
                f"Suspended doctor 'Dr. {doctor.first_name} {doctor.last_name}' across "
                f"hospital affiliations.{reason_note}"
            )

        elif action == "block_login":
            if user.user_id == principal.user_id:
                raise DomainValidationError("You cannot block your own administrator login.")
            user.account_status = AccountStatus.DISABLED.value
            for hm in self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.user_id == user.user_id,
                    HospitalMembership.is_active == True,  # noqa: E712
                )
            ).scalars():
                hm.is_active = False
            event_type = "PlatformDoctorLoginBlocked"
            summary = (
                f"Blocked login account for doctor 'Dr. {doctor.first_name} {doctor.last_name}' "
                f"({user.email}).{reason_note}"
            )

        elif action == "restore":
            if user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
                raise DomainValidationError(
                    "Cannot restore doctor login before a verified Entra Object ID is linked."
                )
            user.account_status = AccountStatus.ACTIVE.value
            doctor.doctor_status = "Active"
            if doctor.activated_at is None:
                doctor.activated_at = datetime.now(UTC)
            event_type = "PlatformDoctorRestored"
            summary = (
                f"Restored eligible doctor account and profile for "
                f"'Dr. {doctor.first_name} {doctor.last_name}'.{reason_note}"
            )
        else:
            raise DomainValidationError(f"Unsupported doctor lifecycle action '{action}'.")

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="Doctor",
            entity_id=str(doctor_id),
            summary=summary,
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def add_doctor_affiliation(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        payload: PlatformDoctorAffiliationCreateRequest,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        hosp = self.repository.get_hospital(payload.hospital_id)
        existing = self.repository.session.execute(
            select(HospitalDoctor).where(
                HospitalDoctor.hospital_id == hosp.hospital_id,
                HospitalDoctor.doctor_id == doctor_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(
                f"Doctor is already affiliated with hospital '{hosp.hospital_name}'."
            )

        doctor_role = self.repository.get_role(RoleName.DOCTOR.value)
        self.repository.session.add(
            HospitalDoctor(
                hospital_id=hosp.hospital_id,
                doctor_id=doctor_id,
                doctor_status=payload.doctor_status,
                is_online_enabled=payload.is_online_enabled,
            )
        )
        linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
        hm = self.repository.session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hosp.hospital_id,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == doctor_role.role_id,
            )
        ).scalar_one_or_none()
        should_activate = bool(
            linked
            and user.account_status == AccountStatus.ACTIVE.value
            and payload.doctor_status == "Active"
        )
        if hm is None:
            self.repository.session.add(
                HospitalMembership(
                    hospital_id=hosp.hospital_id,
                    user_id=user.user_id,
                    role_id=doctor_role.role_id,
                    is_active=should_activate,
                )
            )
        else:
            hm.is_active = should_activate

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorAffiliationAdded",
            entity_name="HospitalDoctor",
            entity_id=str(doctor_id),
            summary=(
                f"Affiliated doctor 'Dr. {doctor.first_name} {doctor.last_name}' "
                f"with hospital '{hosp.hospital_code}' (status={payload.doctor_status})."
            ),
            correlation_id=correlation_id,
            hospital_id=hosp.hospital_id,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def update_doctor_affiliation(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        hospital_id: int,
        payload: PlatformDoctorAffiliationUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        hosp = self.repository.get_hospital(hospital_id)
        hd = self.repository.session.execute(
            select(HospitalDoctor).where(
                HospitalDoctor.hospital_id == hospital_id,
                HospitalDoctor.doctor_id == doctor_id,
            )
        ).scalar_one_or_none()
        if hd is None:
            raise NotFoundError("Doctor affiliation for this hospital was not found.")

        changes = payload.model_dump(exclude_unset=True)
        if "doctor_status" in changes and changes["doctor_status"] is not None:
            hd.doctor_status = str(changes["doctor_status"])
        if "is_online_enabled" in changes and changes["is_online_enabled"] is not None:
            hd.is_online_enabled = bool(changes["is_online_enabled"])
        if "membership_active" in changes and changes["membership_active"] is not None:
            next_active = bool(changes["membership_active"])
            if next_active and user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
                raise DomainValidationError(
                    "Cannot activate hospital membership before a verified Entra OID is linked."
                )
            doctor_role = self.repository.get_role(RoleName.DOCTOR.value)
            hm = self.repository.session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.hospital_id == hospital_id,
                    HospitalMembership.user_id == user.user_id,
                    HospitalMembership.role_id == doctor_role.role_id,
                )
            ).scalar_one_or_none()
            if hm is None:
                self.repository.session.add(
                    HospitalMembership(
                        hospital_id=hospital_id,
                        user_id=user.user_id,
                        role_id=doctor_role.role_id,
                        is_active=next_active,
                    )
                )
            else:
                hm.is_active = next_active

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorAffiliationUpdated",
            entity_name="HospitalDoctor",
            entity_id=str(doctor_id),
            summary=(
                f"Updated affiliation for 'Dr. {doctor.first_name} {doctor.last_name}' at "
                f"'{hosp.hospital_code}' ({', '.join(sorted(changes))})."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def remove_doctor_affiliation(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        hospital_id: int,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        hosp = self.repository.get_hospital(hospital_id)
        hd = self.repository.session.execute(
            select(HospitalDoctor).where(
                HospitalDoctor.hospital_id == hospital_id,
                HospitalDoctor.doctor_id == doctor_id,
            )
        ).scalar_one_or_none()
        if hd is None:
            raise NotFoundError("Doctor affiliation for this hospital was not found.")

        appts = 0
        slots = 0
        try:
            appts = int(
                self.repository.session.execute(
                    select(func.count(Appointment.appointment_id)).where(
                        Appointment.doctor_id == doctor_id,
                        Appointment.hospital_id == hospital_id,
                    )
                ).scalar_one()
            )
            slots = int(
                self.repository.session.execute(
                    select(func.count(AppointmentSlot.slot_id)).where(
                        AppointmentSlot.doctor_id == doctor_id,
                        AppointmentSlot.hospital_id == hospital_id,
                    )
                ).scalar_one()
            )
        except SQLAlchemyError:
            pass

        if appts > 0 or slots > 0:
            raise ConflictError(
                f"Cannot remove affiliation at '{hosp.hospital_name}' because {appts} "
                f"appointment(s) and {slots} slot(s) exist. Set affiliation to Inactive instead."
            )

        # Clean up hospital-scoped department assignments and deactivate Doctor membership
        self.repository.session.execute(
            delete(DoctorDepartment).where(
                DoctorDepartment.doctor_id == doctor_id,
                DoctorDepartment.hospital_id == hospital_id,
            )
        )
        doctor_role = self.repository.get_role(RoleName.DOCTOR.value)
        hm = self.repository.session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hospital_id,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == doctor_role.role_id,
            )
        ).scalar_one_or_none()
        if hm is not None:
            hm.is_active = False

        self.repository.session.delete(hd)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorAffiliationRemoved",
            entity_name="HospitalDoctor",
            entity_id=str(doctor_id),
            summary=(
                f"Removed affiliation for 'Dr. {doctor.first_name} {doctor.last_name}' "
                f"from hospital '{hosp.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def replace_doctor_departments(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        hospital_id: int,
        payload: PlatformDoctorDepartmentsReplaceRequest,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        hosp = self.repository.get_hospital(hospital_id)
        aff = self.repository.session.execute(
            select(HospitalDoctor.hospital_doctor_id).where(
                HospitalDoctor.hospital_id == hospital_id,
                HospitalDoctor.doctor_id == doctor_id,
            )
        ).scalar_one_or_none()
        if aff is None:
            raise DomainValidationError(
                f"Doctor must be affiliated with '{hosp.hospital_name}' "
                "before assigning departments."
            )

        unique_ids = sorted(set(payload.department_ids))
        if unique_ids:
            valid_ids = list(
                self.repository.session.execute(
                    select(Department.department_id).where(
                        Department.hospital_id == hospital_id,
                        Department.department_id.in_(unique_ids),
                    )
                ).scalars()
            )
            if len(valid_ids) != len(unique_ids):
                raise DomainValidationError(
                    "All assigned departments must belong strictly to the target hospital."
                )

        self.repository.session.execute(
            delete(DoctorDepartment).where(
                DoctorDepartment.doctor_id == doctor_id,
                DoctorDepartment.hospital_id == hospital_id,
            )
        )
        for did in unique_ids:
            self.repository.session.add(
                DoctorDepartment(
                    doctor_id=doctor_id,
                    department_id=did,
                    hospital_id=hospital_id,
                )
            )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorDepartmentsUpdated",
            entity_name="DoctorDepartment",
            entity_id=str(doctor_id),
            summary=(
                f"Updated department assignments ({len(unique_ids)}) for "
                f"'Dr. {doctor.first_name} {doctor.last_name}' at '{hosp.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    def replace_doctor_specializations(
        self,
        principal: AuthenticatedPrincipal,
        doctor_id: int,
        payload: PlatformDoctorSpecializationsReplaceRequest,
        correlation_id: str | None,
    ) -> PlatformDoctorSummary:
        _require_super_admin(principal)
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        unique_ids = sorted(set(payload.specialization_ids))
        if unique_ids:
            valid_ids = list(
                self.repository.session.execute(
                    select(Specialization.specialization_id).where(
                        Specialization.specialization_id.in_(unique_ids)
                    )
                ).scalars()
            )
            if len(valid_ids) != len(unique_ids):
                raise DomainValidationError("One or more selected specializations were not found.")

        self.repository.session.execute(
            delete(DoctorSpecialization).where(DoctorSpecialization.doctor_id == doctor_id)
        )
        for sid in unique_ids:
            self.repository.session.add(
                DoctorSpecialization(doctor_id=doctor_id, specialization_id=sid)
            )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformDoctorSpecializationsUpdated",
            entity_name="DoctorSpecialization",
            entity_id=str(doctor_id),
            summary=(
                f"Updated clinical specializations ({len(unique_ids)}) for "
                f"'Dr. {doctor.first_name} {doctor.last_name}'."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        doctor, user = self.repository.get_doctor_with_user(doctor_id)
        return self.repository.hydrate_doctors([(doctor, user)])[0]

    # =======================================================================
    # C. HOSPITAL SPECIALIZATION ADOPTION (SEPARATE FROM GLOBAL MASTER DATA)
    # =======================================================================

    def get_hospital_specializations_adoption(
        self, principal: AuthenticatedPrincipal, hospital_id: int
    ) -> PlatformHospitalSpecializationAdoptionResponse:
        _require_super_admin(principal)
        hosp = self.repository.get_hospital(hospital_id)
        all_specs = list(
            self.repository.session.execute(
                select(Specialization).order_by(Specialization.specialization_name.asc())
            ).scalars()
        )
        hs_rows = self.repository.session.execute(
            select(
                HospitalSpecialization.specialization_id,
                HospitalSpecialization.is_active,
            ).where(HospitalSpecialization.hospital_id == hospital_id)
        ).all()
        adopted_map = {int(sid): bool(active) for sid, active in hs_rows}

        doc_count_map: dict[int, int] = {}
        try:
            doc_rows = self.repository.session.execute(
                select(
                    DoctorSpecialization.specialization_id,
                    func.count(func.distinct(DoctorSpecialization.doctor_id)),
                )
                .join(
                    HospitalDoctor,
                    HospitalDoctor.doctor_id == DoctorSpecialization.doctor_id,
                )
                .where(HospitalDoctor.hospital_id == hospital_id)
                .group_by(DoctorSpecialization.specialization_id)
            ).all()
            doc_count_map = {int(sid): int(cnt) for sid, cnt in doc_rows}
        except SQLAlchemyError:
            doc_count_map = {}

        items = [
            PlatformHospitalSpecializationAdoptionItem(
                specialization_id=s.specialization_id,
                specialization_name=s.specialization_name,
                global_is_active=bool(s.is_active),
                adopted=s.specialization_id in adopted_map,
                hospital_is_active=adopted_map.get(s.specialization_id, False),
                hospital_doctor_count=doc_count_map.get(s.specialization_id, 0),
            )
            for s in all_specs
        ]
        return PlatformHospitalSpecializationAdoptionResponse(
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            items=items,
            adopted_count=sum(1 for i in items if i.adopted),
            active_count=sum(1 for i in items if i.hospital_is_active),
        )

    def set_hospital_specialization_adoption(
        self,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        specialization_id: int,
        *,
        is_active: bool,
        correlation_id: str | None,
    ) -> PlatformHospitalSpecializationAdoptionItem:
        _require_super_admin(principal)
        hosp = self.repository.get_hospital(hospital_id)
        spec = self.repository.session.execute(
            select(Specialization).where(Specialization.specialization_id == specialization_id)
        ).scalar_one_or_none()
        if spec is None:
            raise NotFoundError(f"Specialization {specialization_id} was not found.")

        if is_active and not spec.is_active:
            raise DomainValidationError(
                f"Cannot enable '{spec.specialization_name}' for '{hosp.hospital_name}' while "
                "it is disabled in the global canonical catalog."
            )

        hs = self.repository.session.execute(
            select(HospitalSpecialization).where(
                HospitalSpecialization.hospital_id == hospital_id,
                HospitalSpecialization.specialization_id == specialization_id,
            )
        ).scalar_one_or_none()
        if hs is None:
            hs = HospitalSpecialization(
                hospital_id=hospital_id,
                specialization_id=specialization_id,
                is_active=is_active,
            )
            self.repository.session.add(hs)
            event_type = "PlatformHospitalSpecializationAdopted"
            summary = (
                f"Adopted canonical specialization '{spec.specialization_name}' "
                f"for hospital '{hosp.hospital_code}' (active={is_active})."
            )
        else:
            hs.is_active = is_active
            event_type = "PlatformHospitalSpecializationUpdated"
            summary = (
                f"{'Enabled' if is_active else 'Disabled'} specialization "
                f"'{spec.specialization_name}' for hospital '{hosp.hospital_code}'."
            )

        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="HospitalSpecialization",
            entity_id=str(specialization_id),
            summary=summary,
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        return PlatformHospitalSpecializationAdoptionItem(
            specialization_id=spec.specialization_id,
            specialization_name=spec.specialization_name,
            global_is_active=bool(spec.is_active),
            adopted=True,
            hospital_is_active=is_active,
        )
