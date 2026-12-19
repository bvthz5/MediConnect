"""Repository and service layer for SuperAdmin platform governance endpoints."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass

from sqlalchemy import case, func, select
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
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalMembership,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.models import Role, UserAccount, UserRole
from app.modules.identity.schemas import AuthenticatedPrincipal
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
    PlatformHospitalDetailResponse,
    PlatformHospitalListResponse,
    PlatformHospitalSummary,
    PlatformHospitalUpdateRequest,
    PlatformLinkAdminIdentityRequest,
    PlatformSpecializationCreateRequest,
    PlatformSpecializationItem,
    PlatformSpecializationListResponse,
    PlatformSpecializationUpdateRequest,
    PlatformUserListResponse,
    PlatformUserSummary,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

PENDING_INVITE_PREFIX = "pending-invite:"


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

    def get_dashboard_counts(self) -> PlatformDashboardResponse:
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
                    func.sum(case((Hospital.hospital_status != "Active", 1), else_=0)), 0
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
        spec_count = int(
            self.session.execute(select(func.count(Specialization.specialization_id))).scalar_one()
        )
        audit_count = int(
            self.session.execute(select(func.count(AuditEvent.audit_event_id))).scalar_one()
        )
        return PlatformDashboardResponse(
            total_hospitals=int(h_row[0] or 0),
            active_hospitals=int(h_row[1] or 0),
            pending_hospitals=int(h_row[2] or 0),
            inactive_hospitals=int(h_row[3] or 0),
            total_users=int(u_row[0] or 0),
            active_users=int(u_row[1] or 0),
            hospital_admin_count=admin_count,
            active_hospital_memberships=active_memberships_count,
            global_specializations_count=spec_count,
            recent_audit_events_count=audit_count,
        )

    def list_hospitals(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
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

        total = int(
            self.session.execute(
                select(func.count(Hospital.hospital_id)).where(*filters)
            ).scalar_one()
        )
        rows = list(
            self.session.execute(
                select(Hospital)
                .where(*filters)
                .order_by(Hospital.hospital_name.asc(), Hospital.hospital_id.asc())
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

    def get_hospital_counts(self, hospital_id: int) -> tuple[int, int, int]:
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
        return admin_count, dept_count, spec_count

    def list_users(
        self,
        *,
        search: str | None = None,
        role: str | None = None,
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

        total = int(
            self.session.execute(
                select(func.count(UserAccount.user_id)).where(*filters)
            ).scalar_one()
        )
        users = list(
            self.session.execute(
                select(UserAccount)
                .where(*filters)
                .order_by(UserAccount.user_id.asc())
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

    def list_hospital_admin_memberships(
        self,
        *,
        hospital_id: int | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[PlatformHospitalAdminMembershipItem], int]:
        filters = [Role.role_name == RoleName.HOSPITAL_ADMIN.value]
        if hospital_id is not None:
            filters.append(HospitalMembership.hospital_id == hospital_id)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(UserAccount.email).contains(term, autoescape=True)
                    | func.lower(UserAccount.display_name).contains(term, autoescape=True)
                    | func.lower(Hospital.hospital_name).contains(term, autoescape=True)
                )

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
            base_stmt.order_by(Hospital.hospital_name.asc(), UserAccount.display_name.asc())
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
        self, *, search: str | None = None, page: int = 1, page_size: int = 20
    ) -> tuple[list[Specialization], int]:
        filters = []
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Specialization.specialization_name).contains(term, autoescape=True)
                )
        total = int(
            self.session.execute(
                select(func.count(Specialization.specialization_id)).where(*filters)
            ).scalar_one()
        )
        rows = list(
            self.session.execute(
                select(Specialization)
                .where(*filters)
                .order_by(Specialization.specialization_name.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return rows, total

    def list_audit_logs(
        self,
        *,
        hospital_id: int | None = None,
        event_type: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditEvent], int]:
        filters = []
        if hospital_id is not None:
            filters.append(AuditEvent.hospital_id == hospital_id)
        if event_type:
            filters.append(AuditEvent.event_type == event_type.strip())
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

    def get_dashboard(self, principal: AuthenticatedPrincipal) -> PlatformDashboardResponse:
        _require_super_admin(principal)
        return self.repository.get_dashboard_counts()

    def list_hospitals(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformHospitalListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_hospitals(
            search=search, status=status, page=page, page_size=page_size
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformHospitalListResponse(
            items=[
                PlatformHospitalSummary(
                    hospital_id=r.hospital_id,
                    hospital_code=r.hospital_code,
                    hospital_name=r.hospital_name,
                    registration_number=r.registration_number,
                    hospital_status=r.hospital_status,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
                for r in rows
            ],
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
        admin_count, dept_count, spec_count = self.repository.get_hospital_counts(hospital_id)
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
        self.repository.add_audit(
            actor_user_id=principal.user_id,
            event_type=(
                "PlatformHospitalActivated"
                if status_value == "Active"
                else "PlatformHospitalDeactivated"
            ),
            entity_name="Hospital",
            entity_id=str(hospital_id),
            summary=f"Set hospital '{row.hospital_name}' status to {status_value}.",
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

    def list_users(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        role: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformUserListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_users(
            search=search, role=role, page=page, page_size=page_size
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

    def list_hospital_admins(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformHospitalAdminListResponse:
        _require_super_admin(principal)
        items, total = self.repository.list_hospital_admin_memberships(
            hospital_id=hospital_id, search=search, page=page, page_size=page_size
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

    def list_global_specializations(
        self,
        principal: AuthenticatedPrincipal,
        *,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PlatformSpecializationListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_global_specializations(
            search=search, page=page, page_size=page_size
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PlatformSpecializationListResponse(
            items=[
                PlatformSpecializationItem(
                    specialization_id=s.specialization_id,
                    specialization_name=s.specialization_name,
                    is_active=bool(s.is_active),
                )
                for s in rows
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
        event_type: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> AuditLogListResponse:
        _require_super_admin(principal)
        rows, total = self.repository.list_audit_logs(
            hospital_id=hospital_id,
            event_type=event_type,
            search=search,
            page=page,
            page_size=page_size,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return AuditLogListResponse(
            items=[
                AuditLogItem(
                    audit_event_id=r.audit_event_id,
                    actor_user_id=r.actor_user_id,
                    event_type=r.event_type,
                    entity_name=r.entity_name,
                    entity_id=r.entity_id,
                    event_summary=r.event_summary,
                    occurred_at=r.occurred_at,
                    hospital_id=r.hospital_id,
                )
                for r in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
