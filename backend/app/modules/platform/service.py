"""Repository and service layer for SuperAdmin platform governance endpoints."""

from __future__ import annotations

import math
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

import app.database.models  # noqa: F401
from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalConfiguration,
    HospitalDoctor,
    HospitalMembership,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.models import Patient
from app.modules.platform.schemas import (
    AuditLogItem,
    AuditLogListResponse,
    PlatformAssignHospitalAdminRequest,
    PlatformDashboardResponse,
    PlatformHospitalAdminInviteRequest,
    PlatformHospitalAdminInviteResponse,
    PlatformHospitalAdminListResponse,
    PlatformHospitalAdminMembershipItem,
    PlatformHospitalCreateRequest,
    PlatformHospitalDepartmentItem,
    PlatformHospitalDetailResponse,
    PlatformHospitalListResponse,
    PlatformHospitalSpecializationItem,
    PlatformHospitalSummary,
    PlatformHospitalUpdateRequest,
    PlatformLinkAdminIdentityRequest,
    PlatformNotificationItem,
    PlatformNotificationsResponse,
    PlatformReportsResponse,
    PlatformRolesResponse,
    PlatformSettingsResponse,
    PlatformSpecializationCreateRequest,
    PlatformSpecializationItem,
    PlatformSpecializationListResponse,
    PlatformSpecializationUpdateRequest,
    PlatformSystemHealthResponse,
    PlatformUserDetailResponse,
    PlatformUserListResponse,
    PlatformUserSummary,
    RoleCatalogItem,
    SortDirection,
    StatusBreakdownItem,
    TimeSeriesPoint,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

PENDING_INVITE_PREFIX = "pending-invite:"

ROLE_CATALOG_METADATA: dict[str, tuple[str, list[str]]] = {
    RoleName.SUPER_ADMIN.value: (
        "Platform-wide governance, hospital onboarding, admin membership lifecycle, "
        "and system audit.",
        [
            "platform:dashboard:read",
            "platform:hospitals:manage",
            "platform:hospital_admins:manage",
            "platform:users:manage",
            "platform:specializations:manage",
            "platform:audit:read",
            "platform:reports:read",
            "platform:system:read",
        ],
    ),
    RoleName.HOSPITAL_ADMIN.value: (
        "Hospital-scoped administration for departments, specializations, doctors, "
        "slots, and local audit.",
        [
            "hospital:dashboard:read",
            "hospital:departments:manage",
            "hospital:specializations:manage",
            "hospital:doctors:manage",
            "hospital:schedules:manage",
            "hospital:appointments:read",
            "hospital:settings:manage",
        ],
    ),
    RoleName.DOCTOR.value: (
        "Clinical schedule, consultation notes, prescription issuing, and assigned patient care.",
        [
            "doctor:appointments:read",
            "doctor:consultations:write",
            "doctor:prescriptions:write",
            "doctor:availability:manage",
        ],
    ),
    RoleName.PATIENT.value: (
        "Self-service appointment booking, medical profile, consent management, and notifications.",
        [
            "patient:profile:manage",
            "patient:consent:manage",
            "patient:appointments:manage",
            "patient:prescriptions:read",
        ],
    ),
}

SECURITY_EVENT_PREFIXES = (
    "Auth",
    "PlatformUser",
    "PlatformHospital",
    "PlatformAdmin",
    "HospitalAdmin",
)


def _as_utc_date(value: datetime) -> date:
    if value.tzinfo is not None:
        return value.astimezone(UTC).date()
    return value.date()


def _build_daily_series(timestamps: list[datetime], days: int) -> list[TimeSeriesPoint]:
    end_day = datetime.now(UTC).date()
    start_day = end_day - timedelta(days=days - 1)
    counts = Counter(_as_utc_date(ts) for ts in timestamps)
    return [
        TimeSeriesPoint(
            label=(start_day + timedelta(days=offset)).isoformat(),
            count=counts.get(start_day + timedelta(days=offset), 0),
        )
        for offset in range(days)
    ]


def _audit_to_item(event: AuditEvent) -> AuditLogItem:
    return AuditLogItem(
        audit_event_id=event.audit_event_id,
        actor_user_id=event.actor_user_id,
        event_type=event.event_type,
        entity_name=event.entity_name,
        entity_id=event.entity_id,
        event_summary=event.event_summary,
        occurred_at=event.occurred_at,
        hospital_id=event.hospital_id,
    )


def _hospital_to_summary(row: Hospital) -> PlatformHospitalSummary:
    return PlatformHospitalSummary(
        hospital_id=row.hospital_id,
        hospital_code=row.hospital_code,
        hospital_name=row.hospital_name,
        registration_number=row.registration_number,
        hospital_status=row.hospital_status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _derive_membership_status(
    user: UserAccount, membership: HospitalMembership
) -> tuple[str, bool]:
    linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
    if not linked or user.account_status == AccountStatus.PENDING.value:
        return "PendingInvitation", linked
    if membership.is_active and user.account_status == AccountStatus.ACTIVE.value:
        return "Active", linked
    return "Suspended", linked


def _require_super_admin(principal: AuthenticatedPrincipal) -> AuthenticatedPrincipal:
    if not isinstance(principal, AuthenticatedPrincipal):
        raise AuthorizationError("Authenticated principal is required.")
    if RoleName.SUPER_ADMIN not in principal.roles:
        raise AuthorizationError("SuperAdmin role is required.")
    if not principal.mfa_verified:
        raise AuthorizationError("MFA verification is required for SuperAdmin operations.")
    return principal


def _correlation_uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


@dataclass(frozen=True, slots=True)
class PlatformRepository:
    """SQLAlchemy repository for SuperAdmin platform governance queries."""

    session: Session

    def get_dashboard_counts(self, *, days: int = 30) -> PlatformDashboardResponse:
        h_row = self.session.execute(
            select(
                func.count(Hospital.hospital_id),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Active", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Pending", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Inactive", 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((Hospital.hospital_status == "Suspended", 1), else_=0)), 0
                ),
            )
        ).one()
        u_row = self.session.execute(
            select(
                func.count(UserAccount.user_id),
                func.coalesce(
                    func.sum(case((UserAccount.account_status == "Active", 1), else_=0)), 0
                ),
            )
        ).one()
        super_admin_count = int(
            self.session.execute(
                select(func.count(func.distinct(UserRole.user_id)))
                .join(Role, Role.role_id == UserRole.role_id)
                .where(
                    Role.role_name == RoleName.SUPER_ADMIN.value,
                    UserRole.is_active == True,  # noqa: E712
                )
            ).scalar_one()
        )
        admin_count = int(
            self.session.execute(
                select(func.count(func.distinct(UserRole.user_id)))
                .join(Role, Role.role_id == UserRole.role_id)
                .where(
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                    UserRole.is_active == True,  # noqa: E712
                )
            ).scalar_one()
        )
        active_memberships_count = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                    HospitalMembership.is_active == True,  # noqa: E712
                )
            ).scalar_one()
        )
        doctor_count = int(self.session.execute(select(func.count(Doctor.doctor_id))).scalar_one())
        patient_count = int(
            self.session.execute(select(func.count(Patient.patient_id))).scalar_one()
        )
        spec_count = int(
            self.session.execute(select(func.count(Specialization.specialization_id))).scalar_one()
        )
        audit_count = int(
            self.session.execute(select(func.count(AuditEvent.audit_event_id))).scalar_one()
        )

        cutoff = datetime.now(UTC) - timedelta(days=days)
        hospital_dates = list(
            self.session.execute(
                select(Hospital.created_at).where(Hospital.created_at >= cutoff)
            ).scalars()
        )
        user_dates = list(
            self.session.execute(
                select(UserAccount.created_at).where(UserAccount.created_at >= cutoff)
            ).scalars()
        )

        recent_hospitals = list(
            self.session.execute(
                select(Hospital)
                .order_by(Hospital.created_at.desc(), Hospital.hospital_id.desc())
                .limit(5)
            ).scalars()
        )
        recent_audits = list(
            self.session.execute(
                select(AuditEvent)
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(8)
            ).scalars()
        )
        security_events = [
            e
            for e in self.session.execute(
                select(AuditEvent)
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(40)
            ).scalars()
            if e.event_type.startswith(SECURITY_EVENT_PREFIXES)
        ][:5]

        total_h = int(h_row[0] or 0)
        active_h = int(h_row[1] or 0)
        pending_h = int(h_row[2] or 0)
        inactive_h = int(h_row[3] or 0)
        suspended_h = int(h_row[4] or 0)

        return PlatformDashboardResponse(
            total_hospitals=total_h,
            active_hospitals=active_h,
            pending_hospitals=pending_h,
            inactive_hospitals=inactive_h,
            suspended_hospitals=suspended_h,
            total_users=int(u_row[0] or 0),
            active_users=int(u_row[1] or 0),
            super_admin_count=super_admin_count,
            hospital_admin_count=admin_count,
            active_hospital_memberships=active_memberships_count,
            total_doctors=doctor_count,
            total_patients=patient_count,
            global_specializations_count=spec_count,
            recent_audit_events_count=audit_count,
            hospital_status_distribution=[
                StatusBreakdownItem(status="Active", count=active_h),
                StatusBreakdownItem(status="Pending", count=pending_h),
                StatusBreakdownItem(status="Suspended", count=suspended_h),
                StatusBreakdownItem(status="Inactive", count=inactive_h),
            ],
            hospital_growth=_build_daily_series(hospital_dates, days),
            user_registrations=_build_daily_series(user_dates, days),
            recent_hospitals=[_hospital_to_summary(h) for h in recent_hospitals],
            recent_audit_events=[_audit_to_item(e) for e in recent_audits],
            recent_security_events=[_audit_to_item(e) for e in security_events],
        )

    def list_hospitals(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Hospital], int]:
        filters: list[ColumnElement[bool]] = []
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_code).contains(term, autoescape=True)
                    | func.lower(Hospital.registration_number).contains(term, autoescape=True)
                )
        if status:
            filters.append(Hospital.hospital_status == status)
        if date_from is not None:
            filters.append(Hospital.created_at >= date_from)
        if date_to is not None:
            filters.append(Hospital.created_at <= date_to)

        sort_column_map: dict[str, Any] = {
            "hospital_name": Hospital.hospital_name,
            "hospital_code": Hospital.hospital_code,
            "hospital_status": Hospital.hospital_status,
            "created_at": Hospital.created_at,
            "updated_at": Hospital.updated_at,
        }
        sort_col = sort_column_map.get(sort_by, Hospital.hospital_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        total = int(
            self.session.execute(
                select(func.count(Hospital.hospital_id)).where(*filters)
            ).scalar_one()
        )
        rows = list(
            self.session.execute(
                select(Hospital)
                .where(*filters)
                .order_by(order_expr, Hospital.hospital_id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return rows, total

    def get_hospital(self, hospital_id: int) -> Hospital:
        row = self.session.execute(
            select(Hospital).where(Hospital.hospital_id == hospital_id)
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(f"Hospital {hospital_id} was not found.")
        return row

    def get_hospital_counts(self, hospital_id: int) -> tuple[int, int, int, int]:
        admin_count = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.hospital_id == hospital_id,
                    HospitalMembership.is_active == True,  # noqa: E712
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                )
            ).scalar_one()
        )
        dept_count = int(
            self.session.execute(
                select(func.count(Department.department_id)).where(
                    Department.hospital_id == hospital_id
                )
            ).scalar_one()
        )
        spec_count = int(
            self.session.execute(
                select(func.count(HospitalSpecialization.hospital_specialization_id)).where(
                    HospitalSpecialization.hospital_id == hospital_id
                )
            ).scalar_one()
        )
        doctor_count = int(
            self.session.execute(
                select(func.count(HospitalDoctor.hospital_doctor_id)).where(
                    HospitalDoctor.hospital_id == hospital_id
                )
            ).scalar_one()
        )
        return admin_count, dept_count, spec_count, doctor_count

    def get_hospital_configuration_summary(self, hospital_id: int) -> dict[str, str]:
        rows = self.session.execute(
            select(HospitalConfiguration.config_key, HospitalConfiguration.config_value)
            .where(HospitalConfiguration.hospital_id == hospital_id)
            .order_by(HospitalConfiguration.config_key.asc())
        ).all()
        return {str(key): str(val) for key, val in rows}

    def list_hospital_departments(self, hospital_id: int) -> list[PlatformHospitalDepartmentItem]:
        rows = list(
            self.session.execute(
                select(Department)
                .where(Department.hospital_id == hospital_id)
                .order_by(Department.department_name.asc())
            ).scalars()
        )
        return [
            PlatformHospitalDepartmentItem(
                department_id=d.department_id,
                department_name=d.department_name,
                description=d.description,
                is_active=bool(d.is_active),
            )
            for d in rows
        ]

    def list_hospital_specializations(
        self, hospital_id: int
    ) -> list[PlatformHospitalSpecializationItem]:
        rows = self.session.execute(
            select(
                Specialization.specialization_id,
                Specialization.specialization_name,
                HospitalSpecialization.is_active,
            )
            .join(
                HospitalSpecialization,
                HospitalSpecialization.specialization_id == Specialization.specialization_id,
            )
            .where(HospitalSpecialization.hospital_id == hospital_id)
            .order_by(Specialization.specialization_name.asc())
        ).all()
        return [
            PlatformHospitalSpecializationItem(
                specialization_id=int(spec_id),
                specialization_name=str(spec_name),
                is_active=bool(is_active),
            )
            for spec_id, spec_name, is_active in rows
        ]

    def list_users(
        self,
        *,
        search: str | None = None,
        role: str | None = None,
        account_status: str | None = None,
        identity_provider: str | None = None,
        hospital_id: int | None = None,
        sort_by: str = "user_id",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[UserAccount, list[str]]], int]:
        filters: list[ColumnElement[bool]] = []
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(UserAccount.email).contains(term, autoescape=True)
                    | func.lower(UserAccount.display_name).contains(term, autoescape=True)
                )
        if role:
            role_subq = (
                select(UserRole.user_id)
                .join(Role, Role.role_id == UserRole.role_id)
                .where(Role.role_name == role, UserRole.is_active == True)  # noqa: E712
            )
            filters.append(UserAccount.user_id.in_(role_subq))
        if account_status:
            filters.append(UserAccount.account_status == account_status)
        if identity_provider:
            filters.append(UserAccount.identity_provider == identity_provider)
        if hospital_id is not None:
            hosp_subq = select(HospitalMembership.user_id).where(
                HospitalMembership.hospital_id == hospital_id
            )
            filters.append(UserAccount.user_id.in_(hosp_subq))

        sort_column_map: dict[str, Any] = {
            "user_id": UserAccount.user_id,
            "display_name": UserAccount.display_name,
            "email": UserAccount.email,
            "account_status": UserAccount.account_status,
            "created_at": UserAccount.created_at,
        }
        sort_col = sort_column_map.get(sort_by, UserAccount.user_id)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        total = int(
            self.session.execute(
                select(func.count(UserAccount.user_id)).where(*filters)
            ).scalar_one()
        )
        users = list(
            self.session.execute(
                select(UserAccount)
                .where(*filters)
                .order_by(order_expr, UserAccount.user_id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        if not users:
            return [], total

        user_ids = [u.user_id for u in users]
        role_rows = self.session.execute(
            select(UserRole.user_id, Role.role_name)
            .join(Role, Role.role_id == UserRole.role_id)
            .where(UserRole.user_id.in_(user_ids), UserRole.is_active == True)  # noqa: E712
        ).all()
        role_map: dict[int, list[str]] = {uid: [] for uid in user_ids}
        for uid, role_name in role_rows:
            role_map[uid].append(str(role_name))

        return [(u, sorted(role_map.get(u.user_id, []))) for u in users], total

    def get_user_with_roles(self, user_id: int) -> tuple[UserAccount, list[str]]:
        user = self.session.execute(
            select(UserAccount).where(UserAccount.user_id == user_id)
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError(f"User {user_id} was not found.")
        role_names = list(
            self.session.execute(
                select(Role.role_name)
                .join(UserRole, UserRole.role_id == Role.role_id)
                .where(UserRole.user_id == user_id, UserRole.is_active == True)  # noqa: E712
                .order_by(Role.role_name.asc())
            ).scalars()
        )
        return user, [str(r) for r in role_names]

    def list_hospital_admin_memberships(
        self,
        *,
        hospital_id: int | None = None,
        user_id: int | None = None,
        search: str | None = None,
        account_status: str | None = None,
        invitation_status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[PlatformHospitalAdminMembershipItem], int]:
        filters: list[ColumnElement[bool]] = [Role.role_name == RoleName.HOSPITAL_ADMIN.value]
        if hospital_id is not None:
            filters.append(HospitalMembership.hospital_id == hospital_id)
        if user_id is not None:
            filters.append(HospitalMembership.user_id == user_id)
        if account_status:
            filters.append(UserAccount.account_status == account_status)
        if invitation_status == "PendingInvitation":
            filters.append(
                UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX)
                | (UserAccount.account_status == AccountStatus.PENDING.value)
            )
        elif invitation_status == "Active":
            filters.extend(
                [
                    ~UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                    UserAccount.account_status == AccountStatus.ACTIVE.value,
                    HospitalMembership.is_active == True,  # noqa: E712
                ]
            )
        elif invitation_status == "Suspended":
            filters.extend(
                [
                    ~UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                    UserAccount.account_status != AccountStatus.PENDING.value,
                    (HospitalMembership.is_active == False)  # noqa: E712
                    | (UserAccount.account_status != AccountStatus.ACTIVE.value),
                ]
            )
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(UserAccount.email).contains(term, autoescape=True)
                    | func.lower(UserAccount.display_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                )

        sort_column_map: dict[str, Any] = {
            "hospital_name": Hospital.hospital_name,
            "display_name": UserAccount.display_name,
            "created_at": HospitalMembership.created_at,
            "account_status": UserAccount.account_status,
        }
        sort_col = sort_column_map.get(sort_by, Hospital.hospital_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        base_stmt = (
            select(HospitalMembership, Hospital, UserAccount)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(*filters)
        )
        total = int(
            self.session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(*filters)
            ).scalar_one()
        )
        rows = self.session.execute(
            base_stmt.order_by(order_expr, UserAccount.display_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        items: list[PlatformHospitalAdminMembershipItem] = []
        for m, h, u in rows:
            inv_status, linked = _derive_membership_status(u, m)
            items.append(
                PlatformHospitalAdminMembershipItem(
                    membership_id=m.membership_id,
                    hospital_id=h.hospital_id,
                    hospital_code=h.hospital_code,
                    hospital_name=h.hospital_name,
                    user_id=u.user_id,
                    email=u.email or "",
                    display_name=u.display_name,
                    account_status=u.account_status,
                    invitation_status=inv_status,  # type: ignore[arg-type]
                    identity_linked=linked,
                    is_active=bool(m.is_active),
                    created_at=m.created_at,
                )
            )
        return items, total

    def list_global_specializations(
        self,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: str = "specialization_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Specialization, int]], int]:
        filters: list[ColumnElement[bool]] = []
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Specialization.specialization_name).contains(term, autoescape=True)
                )
        if is_active is not None:
            filters.append(Specialization.is_active == bool(is_active))

        sort_column_map: dict[str, Any] = {
            "specialization_name": Specialization.specialization_name,
            "is_active": Specialization.is_active,
            "specialization_id": Specialization.specialization_id,
        }
        sort_col = sort_column_map.get(sort_by, Specialization.specialization_name)
        order_expr = sort_col.desc() if sort_dir == "desc" else sort_col.asc()

        total = int(
            self.session.execute(
                select(func.count(Specialization.specialization_id)).where(*filters)
            ).scalar_one()
        )
        rows = list(
            self.session.execute(
                select(Specialization)
                .where(*filters)
                .order_by(order_expr, Specialization.specialization_id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        if not rows:
            return [], total
        spec_ids = [s.specialization_id for s in rows]
        usage_rows = self.session.execute(
            select(
                HospitalSpecialization.specialization_id,
                func.count(func.distinct(HospitalSpecialization.hospital_id)),
            )
            .where(HospitalSpecialization.specialization_id.in_(spec_ids))
            .group_by(HospitalSpecialization.specialization_id)
        ).all()
        usage_map = {int(sid): int(cnt) for sid, cnt in usage_rows}
        return [(s, usage_map.get(s.specialization_id, 0)) for s in rows], total

    def list_audit_logs(
        self,
        *,
        hospital_id: int | None = None,
        actor_user_id: int | None = None,
        event_type: str | None = None,
        entity_name: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_dir: SortDirection = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEvent], int]:
        filters: list[ColumnElement[bool]] = []
        if hospital_id is not None:
            filters.append(AuditEvent.hospital_id == hospital_id)
        if actor_user_id is not None:
            filters.append(AuditEvent.actor_user_id == actor_user_id)
        if event_type:
            filters.append(AuditEvent.event_type == event_type.strip())
        if entity_name:
            filters.append(AuditEvent.entity_name == entity_name.strip())
        if date_from is not None:
            filters.append(AuditEvent.occurred_at >= date_from)
        if date_to is not None:
            filters.append(AuditEvent.occurred_at <= date_to)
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
        order_expr = (
            AuditEvent.occurred_at.asc() if sort_dir == "asc" else AuditEvent.occurred_at.desc()
        )
        tie_expr = (
            AuditEvent.audit_event_id.asc()
            if sort_dir == "asc"
            else AuditEvent.audit_event_id.desc()
        )
        rows = list(
            self.session.execute(
                select(AuditEvent)
                .where(*filters)
                .order_by(order_expr, tie_expr)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return rows, total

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
            raise ConflictError("A conflicting platform record already exists.") from exc
        except Exception:
            self.session.rollback()
            raise


class PlatformService:
    """Application service for SuperAdmin platform operations."""

    def __init__(self, repository: PlatformRepository) -> None:
        self.repository = repository

    def get_dashboard(
        self, principal: AuthenticatedPrincipal, *, days: int = 30
    ) -> PlatformDashboardResponse:
        _require_super_admin(principal)
        return self.repository.get_dashboard_counts(days=days)

    def list_hospitals(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformHospitalListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_hospitals(
            search=search,
            status=status,
            sort_by=sort_by,
            sort_dir=sort_dir,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformHospitalListResponse(
            items=[_hospital_to_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_hospital_detail(
        self, principal: AuthenticatedPrincipal, hospital_id: int
    ) -> PlatformHospitalDetailResponse:
        _require_super_admin(principal)
        row = self.repository.get_hospital(hospital_id)
        admin_count, dept_count, spec_count, doctor_count = self.repository.get_hospital_counts(
            hospital_id
        )
        admins, _ = self.repository.list_hospital_admin_memberships(
            hospital_id=hospital_id, page=1, page_size=50
        )
        departments = self.repository.list_hospital_departments(hospital_id)
        specializations = self.repository.list_hospital_specializations(hospital_id)
        config_summary = self.repository.get_hospital_configuration_summary(hospital_id)
        audit_rows, _ = self.repository.list_audit_logs(
            hospital_id=hospital_id, page=1, page_size=20
        )
        return PlatformHospitalDetailResponse(
            hospital_id=row.hospital_id,
            hospital_code=row.hospital_code,
            hospital_name=row.hospital_name,
            registration_number=row.registration_number,
            hospital_status=row.hospital_status,
            created_at=row.created_at,
            updated_at=row.updated_at,
            active_admin_count=admin_count,
            department_count=dept_count,
            specialization_count=spec_count,
            doctor_count=doctor_count,
            configuration_summary=config_summary,
            administrators=admins,
            departments=departments,
            specializations=specializations,
            audit_history=[_audit_to_item(e) for e in audit_rows],
        )

    def create_hospital(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformHospitalCreateRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalSummary:
        _require_super_admin(principal)
        dup = self.repository.session.execute(
            select(Hospital).where(
                (func.lower(Hospital.hospital_code) == payload.hospital_code.lower())
                | (func.lower(Hospital.registration_number) == payload.registration_number.lower())
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError("A hospital with this code or registration number already exists.")
        row = Hospital(
            hospital_code=payload.hospital_code,
            hospital_name=payload.hospital_name,
            registration_number=payload.registration_number,
            hospital_status=payload.hospital_status,
        )
        self.repository.session.add(row)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformHospitalCreated",
            entity_name="Hospital",
            entity_id=str(row.hospital_id),
            summary=f"Created hospital '{row.hospital_name}' ({row.hospital_code}).",
            correlation_id=correlation_id,
            hospital_id=row.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return PlatformHospitalSummary(
            hospital_id=row.hospital_id,
            hospital_code=row.hospital_code,
            hospital_name=row.hospital_name,
            registration_number=row.registration_number,
            hospital_status=row.hospital_status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def update_hospital(
        self,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        payload: PlatformHospitalUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalSummary:
        _require_super_admin(principal)
        row = self.repository.get_hospital(hospital_id)
        changes = payload.model_dump(exclude_unset=True)
        for field, value in changes.items():
            setattr(row, field, value)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformHospitalUpdated",
            entity_name="Hospital",
            entity_id=str(hospital_id),
            summary=f"Updated hospital fields: {', '.join(sorted(changes))}.",
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return PlatformHospitalSummary(
            hospital_id=row.hospital_id,
            hospital_code=row.hospital_code,
            hospital_name=row.hospital_name,
            registration_number=row.registration_number,
            hospital_status=row.hospital_status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def set_hospital_status(
        self,
        principal: AuthenticatedPrincipal,
        hospital_id: int,
        status_value: str,
        correlation_id: str | None,
    ) -> PlatformHospitalSummary:
        _require_super_admin(principal)
        row = self.repository.get_hospital(hospital_id)
        row.hospital_status = status_value
        event_type = (
            "PlatformHospitalActivated"
            if status_value == "Active"
            else "PlatformHospitalSuspended"
            if status_value == "Suspended"
            else "PlatformHospitalDeactivated"
        )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="Hospital",
            entity_id=str(hospital_id),
            summary=f"Set hospital '{row.hospital_name}' status to {status_value}.",
            correlation_id=correlation_id,
            hospital_id=hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return _hospital_to_summary(row)

    def list_users(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        role: str | None = None,
        account_status: str | None = None,
        identity_provider: str | None = None,
        hospital_id: int | None = None,
        sort_by: str = "user_id",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformUserListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_users(
            search=search,
            role=role,
            account_status=account_status,
            identity_provider=identity_provider,
            hospital_id=hospital_id,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformUserListResponse(
            items=[
                PlatformUserSummary(
                    user_id=u.user_id,
                    email=u.email or "",
                    display_name=u.display_name,
                    identity_provider=u.identity_provider,
                    account_status=u.account_status,
                    identity_linked=not u.external_subject_id.startswith(PENDING_INVITE_PREFIX),
                    is_active=u.account_status == "Active",
                    roles=roles,
                    created_at=u.created_at,
                )
                for u, roles in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_user_detail(
        self, principal: AuthenticatedPrincipal, user_id: int
    ) -> PlatformUserDetailResponse:
        _require_super_admin(principal)
        user, roles = self.repository.get_user_with_roles(user_id)
        memberships, _ = self.repository.list_hospital_admin_memberships(
            user_id=user_id, page=1, page_size=50
        )
        audit_rows, _ = self.repository.list_audit_logs(actor_user_id=user_id, page=1, page_size=20)
        return PlatformUserDetailResponse(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=user.account_status == "Active",
            roles=roles,
            created_at=user.created_at,
            memberships=memberships,
            audit_history=[_audit_to_item(e) for e in audit_rows],
        )

    def set_user_account_status(
        self,
        principal: AuthenticatedPrincipal,
        user_id: int,
        target_status: str,
        correlation_id: str | None,
    ) -> PlatformUserSummary:
        _require_super_admin(principal)
        if user_id == principal.user_id and target_status != AccountStatus.ACTIVE.value:
            raise DomainValidationError("You cannot disable your own active SuperAdmin account.")
        user, roles = self.repository.get_user_with_roles(user_id)
        user.account_status = target_status
        event_type = (
            "PlatformUserActivated"
            if target_status == AccountStatus.ACTIVE.value
            else "PlatformUserDeactivated"
        )
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=event_type,
            entity_name="UserAccount",
            entity_id=str(user_id),
            summary=(
                f"Set user '{user.email or user.display_name}' account status to {target_status}."
            ),
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(user)
        return PlatformUserSummary(
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            identity_provider=user.identity_provider,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            is_active=user.account_status == "Active",
            roles=roles,
            created_at=user.created_at,
        )

    def list_hospital_admins(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        search: str | None = None,
        account_status: str | None = None,
        invitation_status: str | None = None,
        sort_by: str = "hospital_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformHospitalAdminListResponse:
        _require_super_admin(principal)
        items, total = self.repository.list_hospital_admin_memberships(
            hospital_id=hospital_id,
            search=search,
            account_status=account_status,
            invitation_status=invitation_status,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformHospitalAdminListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def assign_hospital_admin(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformAssignHospitalAdminRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        hospital = self.repository.get_hospital(payload.hospital_id)
        user = self.repository.session.execute(
            select(UserAccount).where(UserAccount.user_id == payload.user_id)
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError(f"UserAccount {payload.user_id} was not found.")
        if user.identity_provider != IdentityProvider.ENTRA_ID.value:
            raise DomainValidationError(
                "HospitalAdmin memberships require an EntraID workforce account."
            )

        role = self.repository.session.execute(
            select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError("HospitalAdmin role record was not found.")

        existing_user_role = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if existing_user_role is None:
            self.repository.session.add(
                UserRole(
                    user_id=user.user_id,
                    role_id=role.role_id,
                    is_active=True,
                )
            )
        elif not existing_user_role.is_active:
            existing_user_role.is_active = True

        existing_membership = self.repository.session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hospital.hospital_id,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        if existing_membership is not None:
            raise ConflictError(
                "This user already has a HospitalAdmin membership for the hospital."
            )

        membership = HospitalMembership(
            hospital_id=hospital.hospital_id,
            user_id=user.user_id,
            role_id=role.role_id,
            is_active=True,
        )
        self.repository.session.add(membership)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminMembershipAssigned",
            entity_name="HospitalMembership",
            entity_id=str(membership.membership_id),
            summary=(
                f"Assigned HospitalAdmin '{user.email}' to hospital '{hospital.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        inv_status, linked = _derive_membership_status(user, membership)
        return PlatformHospitalAdminMembershipItem(
            membership_id=membership.membership_id,
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            account_status=user.account_status,
            invitation_status=inv_status,  # type: ignore[arg-type]
            identity_linked=linked,
            is_active=bool(membership.is_active),
            created_at=membership.created_at,
        )

    def invite_hospital_admin(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformHospitalAdminInviteRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminInviteResponse:
        _require_super_admin(principal)
        hospital = self.repository.get_hospital(payload.hospital_id)
        role = self.repository.session.execute(
            select(Role).where(Role.role_name == RoleName.HOSPITAL_ADMIN.value)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError("HospitalAdmin role record was not found.")

        existing_user = self.repository.session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.email) == payload.work_email,
            )
        ).scalar_one_or_none()

        if existing_user is None:
            oid = (
                payload.external_subject_id.strip()
                if payload.external_subject_id
                else f"{PENDING_INVITE_PREFIX}{uuid.uuid4()}"
            )
            linked = not oid.startswith(PENDING_INVITE_PREFIX)
            user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=oid,
                email=payload.work_email,
                display_name=payload.full_name,
                account_status=(
                    AccountStatus.ACTIVE.value if linked else AccountStatus.PENDING.value
                ),
            )
            self.repository.session.add(user)
            self.repository.session.flush()
        else:
            user = existing_user
            linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
            if payload.external_subject_id and not linked:
                user.external_subject_id = payload.external_subject_id.strip()
                user.account_status = AccountStatus.ACTIVE.value
                linked = True

        existing_user_role = self.repository.session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if existing_user_role is None:
            self.repository.session.add(
                UserRole(
                    user_id=user.user_id,
                    role_id=role.role_id,
                    is_active=True,
                )
            )
        elif not existing_user_role.is_active:
            existing_user_role.is_active = True

        existing_membership = self.repository.session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hospital.hospital_id,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        if existing_membership is not None:
            raise ConflictError(
                "A HospitalAdmin membership or invitation already exists for this user "
                "and hospital."
            )

        membership_active = bool(linked and user.account_status == AccountStatus.ACTIVE.value)
        membership = HospitalMembership(
            hospital_id=hospital.hospital_id,
            user_id=user.user_id,
            role_id=role.role_id,
            is_active=membership_active,
        )
        self.repository.session.add(membership)
        self.repository.session.flush()

        inv_status, _ = _derive_membership_status(user, membership)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminInvited" if not linked else "HospitalAdminMembershipAssigned",
            entity_name="HospitalMembership",
            entity_id=str(membership.membership_id),
            summary=(
                f"Invited HospitalAdmin '{payload.work_email}' for '{hospital.hospital_code}' "
                f"(status={inv_status}, invited_by={principal.user_id})."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        return PlatformHospitalAdminInviteResponse(
            membership=PlatformHospitalAdminMembershipItem(
                membership_id=membership.membership_id,
                hospital_id=hospital.hospital_id,
                hospital_code=hospital.hospital_code,
                hospital_name=hospital.hospital_name,
                user_id=user.user_id,
                email=user.email or "",
                display_name=user.display_name,
                account_status=user.account_status,
                invitation_status=inv_status,  # type: ignore[arg-type]
                identity_linked=linked,
                is_active=bool(membership.is_active),
                created_at=membership.created_at,
            ),
            invitation_status="Active" if membership_active else "PendingInvitation",
            email_delivery_status="not_configured",
            email_delivery_note=(
                "Invitation recorded in database. Automated email delivery is not configured in "
                "this environment; share the Microsoft Entra ID sign-in link and link the verified "
                "Entra Object ID before activating hospital access."
            ),
        )

    def link_hospital_admin_identity(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        payload: PlatformLinkAdminIdentityRequest,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name == RoleName.HOSPITAL_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, _role = row
        dup = self.repository.session.execute(
            select(UserAccount.user_id).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                UserAccount.external_subject_id == payload.external_subject_id,
                UserAccount.user_id != user.user_id,
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError("This Entra Object ID is already linked to another user account.")
        user.external_subject_id = payload.external_subject_id
        user.account_status = AccountStatus.ACTIVE.value
        membership.is_active = True
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminIdentityLinked",
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"Linked verified Entra OID '{payload.external_subject_id}' and activated "
                f"HospitalAdmin '{user.email}' for '{hospital.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        return PlatformHospitalAdminMembershipItem(
            membership_id=membership.membership_id,
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            account_status=user.account_status,
            invitation_status="Active",
            identity_linked=True,
            is_active=True,
            created_at=membership.created_at,
        )

    def resend_hospital_admin_invitation(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminInviteResponse:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name == RoleName.HOSPITAL_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, _role = row
        inv_status, linked = _derive_membership_status(user, membership)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminInvitationResent",
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=f"Recorded invitation resend for '{user.email}' at '{hospital.hospital_code}'.",
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        return PlatformHospitalAdminInviteResponse(
            membership=PlatformHospitalAdminMembershipItem(
                membership_id=membership.membership_id,
                hospital_id=hospital.hospital_id,
                hospital_code=hospital.hospital_code,
                hospital_name=hospital.hospital_name,
                user_id=user.user_id,
                email=user.email or "",
                display_name=user.display_name,
                account_status=user.account_status,
                invitation_status=inv_status,  # type: ignore[arg-type]
                identity_linked=linked,
                is_active=bool(membership.is_active),
                created_at=membership.created_at,
            ),
            invitation_status="Active" if membership.is_active else "PendingInvitation",
            email_delivery_status="not_configured",
            email_delivery_note=(
                "Invitation resend audited. Automated email delivery is not configured in this "
                "environment."
            ),
        )

    def set_hospital_admin_membership_active(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        is_active: bool,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount, Role)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.membership_id == membership_id,
                Role.role_name == RoleName.HOSPITAL_ADMIN.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user, _role = row
        if is_active and user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise DomainValidationError(
                "Cannot activate membership before a verified Entra Object ID is linked."
            )
        membership.is_active = is_active
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=(
                "HospitalAdminMembershipActivated"
                if is_active
                else "HospitalAdminMembershipDeactivated"
            ),
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"{'Activated' if is_active else 'Deactivated'} HospitalAdmin membership "
                f"for '{user.email}' at '{hospital.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        inv_status, linked = _derive_membership_status(user, membership)
        return PlatformHospitalAdminMembershipItem(
            membership_id=membership.membership_id,
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            account_status=user.account_status,
            invitation_status=inv_status,  # type: ignore[arg-type]
            identity_linked=linked,
            is_active=bool(membership.is_active),
            created_at=membership.created_at,
        )

    def revoke_hospital_admin_membership(
        self,
        principal: AuthenticatedPrincipal,
        membership_id: int,
        correlation_id: str | None,
    ) -> PlatformHospitalAdminMembershipItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(HospitalMembership, Hospital, UserAccount)
            .join(Hospital, Hospital.hospital_id == HospitalMembership.hospital_id)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .where(HospitalMembership.membership_id == membership_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"HospitalAdmin membership {membership_id} was not found.")
        membership, hospital, user = row
        membership.is_active = False
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="HospitalAdminMembershipRevoked",
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=(
                f"Revoked HospitalAdmin membership for '{user.email}' "
                f"at '{hospital.hospital_code}'."
            ),
            correlation_id=correlation_id,
            hospital_id=hospital.hospital_id,
        )
        self.repository.commit()
        self.repository.session.refresh(membership)
        inv_status, linked = _derive_membership_status(user, membership)
        return PlatformHospitalAdminMembershipItem(
            membership_id=membership.membership_id,
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            account_status=user.account_status,
            invitation_status=inv_status,  # type: ignore[arg-type]
            identity_linked=linked,
            is_active=bool(membership.is_active),
            created_at=membership.created_at,
        )

    def list_global_specializations(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        sort_by: str = "specialization_name",
        sort_dir: SortDirection = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformSpecializationListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_global_specializations(
            search=search,
            is_active=is_active,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformSpecializationListResponse(
            items=[
                PlatformSpecializationItem(
                    specialization_id=s.specialization_id,
                    specialization_name=s.specialization_name,
                    is_active=bool(s.is_active),
                    hospital_count=usage_count,
                )
                for s, usage_count in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def create_global_specialization(
        self,
        principal: AuthenticatedPrincipal,
        payload: PlatformSpecializationCreateRequest,
        correlation_id: str | None,
    ) -> PlatformSpecializationItem:
        _require_super_admin(principal)
        existing = self.repository.session.execute(
            select(Specialization).where(
                func.lower(Specialization.specialization_name)
                == payload.specialization_name.lower()
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("This specialization already exists in the global catalog.")
        row = Specialization(specialization_name=payload.specialization_name, is_active=True)
        self.repository.session.add(row)
        self.repository.session.flush()
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformSpecializationCreated",
            entity_name="Specialization",
            entity_id=str(row.specialization_id),
            summary=f"Created global specialization '{row.specialization_name}'.",
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return PlatformSpecializationItem(
            specialization_id=row.specialization_id,
            specialization_name=row.specialization_name,
            is_active=bool(row.is_active),
        )

    def update_global_specialization(
        self,
        principal: AuthenticatedPrincipal,
        specialization_id: int,
        payload: PlatformSpecializationUpdateRequest,
        correlation_id: str | None,
    ) -> PlatformSpecializationItem:
        _require_super_admin(principal)
        row = self.repository.session.execute(
            select(Specialization).where(Specialization.specialization_id == specialization_id)
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(f"Specialization {specialization_id} was not found.")
        changes = payload.model_dump(exclude_unset=True)
        if (
            "specialization_name" in changes
            and changes["specialization_name"] is not None
            and self.repository.session.execute(
                select(Specialization.specialization_id).where(
                    func.lower(Specialization.specialization_name)
                    == str(changes["specialization_name"]).lower(),
                    Specialization.specialization_id != specialization_id,
                )
            ).scalar_one_or_none()
            is not None
        ):
            raise ConflictError("This specialization already exists in the global catalog.")
        for field, value in changes.items():
            setattr(row, field, value)
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type="PlatformSpecializationUpdated",
            entity_name="Specialization",
            entity_id=str(specialization_id),
            summary=f"Updated global specialization '{row.specialization_name}'.",
            correlation_id=correlation_id,
            hospital_id=None,
        )
        self.repository.commit()
        self.repository.session.refresh(row)
        return PlatformSpecializationItem(
            specialization_id=row.specialization_id,
            specialization_name=row.specialization_name,
            is_active=bool(row.is_active),
        )

    def list_audit_logs(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        actor_user_id: int | None = None,
        event_type: str | None = None,
        entity_name: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_dir: SortDirection = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> AuditLogListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_audit_logs(
            hospital_id=hospital_id,
            actor_user_id=actor_user_id,
            event_type=event_type,
            entity_name=entity_name,
            search=search,
            date_from=date_from,
            date_to=date_to,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return AuditLogListResponse(
            items=[_audit_to_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_roles_catalog(self, principal: AuthenticatedPrincipal) -> PlatformRolesResponse:
        _require_super_admin(principal)
        role_rows = list(
            self.repository.session.execute(select(Role).order_by(Role.role_id.asc())).scalars()
        )
        count_rows = self.repository.session.execute(
            select(UserRole.role_id, func.count(func.distinct(UserRole.user_id)))
            .where(UserRole.is_active == True)  # noqa: E712
            .group_by(UserRole.role_id)
        ).all()
        counts = {int(rid): int(cnt) for rid, cnt in count_rows}

        catalog: list[RoleCatalogItem] = []
        for r in role_rows:
            desc, perms = ROLE_CATALOG_METADATA.get(
                r.role_name,
                ("Platform RBAC role.", []),
            )
            catalog.append(
                RoleCatalogItem(
                    role_id=r.role_id,
                    role_name=r.role_name,
                    description=desc,
                    user_count=counts.get(r.role_id, 0),
                    permissions=perms,
                )
            )
        role_events = [
            _audit_to_item(e)
            for e in self.repository.session.execute(
                select(AuditEvent)
                .where(
                    AuditEvent.entity_name.in_(["HospitalMembership", "UserAccount", "UserRole"])
                )
                .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
                .limit(15)
            ).scalars()
        ]
        return PlatformRolesResponse(roles=catalog, recent_role_events=role_events)

    def get_reports(
        self, principal: AuthenticatedPrincipal, *, days: int = 30
    ) -> PlatformReportsResponse:
        _require_super_admin(principal)
        dashboard = self.repository.get_dashboard_counts(days=days)
        roles = self.get_roles_catalog(principal)
        memberships, _ = self.repository.list_hospital_admin_memberships(page=1, page_size=200)
        funnel_counts = Counter(m.invitation_status for m in memberships)
        return PlatformReportsResponse(
            generated_at_utc=datetime.now(UTC),
            hospital_status_breakdown=dashboard.hospital_status_distribution,
            role_distribution=[
                StatusBreakdownItem(status=r.role_name, count=r.user_count) for r in roles.roles
            ],
            onboarding_funnel=[
                StatusBreakdownItem(
                    status="PendingInvitation",
                    count=funnel_counts.get("PendingInvitation", 0),
                ),
                StatusBreakdownItem(status="Active", count=funnel_counts.get("Active", 0)),
                StatusBreakdownItem(status="Suspended", count=funnel_counts.get("Suspended", 0)),
            ],
            hospital_registrations=dashboard.hospital_growth,
            user_registrations=dashboard.user_registrations,
            recent_hospitals=dashboard.recent_hospitals,
            recent_memberships=memberships[:10],
        )

    def get_settings(self, principal: AuthenticatedPrincipal) -> PlatformSettingsResponse:
        _require_super_admin(principal)
        settings = get_settings()
        return PlatformSettingsResponse(
            app_name=settings.app_name,
            app_version=settings.app_version,
            environment=settings.environment,
            auth_mode=settings.auth_mode,
            db_auth_mode=settings.db_auth_mode,
            db_rls_enabled=settings.db_rls_enabled,
            mfa_required_for_admin_and_doctor=True,
            email_delivery_configured=False,
            self_assign_superadmin_allowed=False,
        )

    def get_notifications(self, principal: AuthenticatedPrincipal) -> PlatformNotificationsResponse:
        _require_super_admin(principal)
        items: list[PlatformNotificationItem] = []
        pending_hospitals = list(
            self.repository.session.execute(
                select(Hospital)
                .where(Hospital.hospital_status == "Pending")
                .order_by(Hospital.created_at.desc())
                .limit(10)
            ).scalars()
        )
        for h in pending_hospitals:
            items.append(
                PlatformNotificationItem(
                    notification_id=f"hospital-pending-{h.hospital_id}",
                    category="hospital",
                    severity="warning",
                    title=f"Hospital pending activation: {h.hospital_name}",
                    description=f"Code {h.hospital_code} is awaiting SuperAdmin activation.",
                    occurred_at=h.created_at,
                    target_path=f"/platform/hospitals/{h.hospital_id}",
                )
            )
        pending_admins, _ = self.repository.list_hospital_admin_memberships(
            invitation_status="PendingInvitation", page=1, page_size=10
        )
        for m in pending_admins:
            items.append(
                PlatformNotificationItem(
                    notification_id=f"admin-invite-{m.membership_id}",
                    category="onboarding",
                    severity="info",
                    title=f"Pending admin identity link: {m.display_name}",
                    description=(
                        f"{m.email} for {m.hospital_name} has not linked an Entra Object ID yet."
                    ),
                    occurred_at=m.created_at,
                    target_path="/platform/hospital-admins",
                )
            )
        recent_events, _ = self.repository.list_audit_logs(page=1, page_size=15)
        for ev in recent_events:
            if not ev.event_type.startswith(SECURITY_EVENT_PREFIXES):
                continue
            severity = (
                "critical" if "Denied" in ev.event_type or "Revoked" in ev.event_type else "info"
            )
            items.append(
                PlatformNotificationItem(
                    notification_id=f"audit-{ev.audit_event_id}",
                    category="security" if "Auth" in ev.event_type else "audit",
                    severity=severity,  # type: ignore[arg-type]
                    title=ev.event_type,
                    description=ev.event_summary,
                    occurred_at=ev.occurred_at,
                    target_path="/platform/audit-logs",
                )
            )
        items.sort(key=lambda item: item.occurred_at, reverse=True)
        return PlatformNotificationsResponse(items=items[:25], total=len(items[:25]))

    def get_system_health(self, principal: AuthenticatedPrincipal) -> PlatformSystemHealthResponse:
        _require_super_admin(principal)
        settings = get_settings()
        db_status: str = "connected"
        latency_ms: float | None = None
        started = time.perf_counter()
        try:
            self.repository.session.execute(text("SELECT 1"))
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        except Exception:
            db_status = "unavailable"
        return PlatformSystemHealthResponse(
            api_status="ok" if db_status == "connected" else "degraded",
            database_status=db_status,  # type: ignore[arg-type]
            database_latency_ms=latency_ms,
            app_version=settings.app_version,
            environment=settings.environment,
            auth_mode=settings.auth_mode,
            db_rls_enabled=settings.db_rls_enabled,
            email_delivery_status="not_configured",
            checked_at_utc=datetime.now(UTC),
        )
