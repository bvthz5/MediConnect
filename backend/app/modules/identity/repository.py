"""Repository interface and SQLAlchemy 2.x implementation for identity resolution and audit."""

import uuid
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401  # Register all 27 ORM mappers for cross-module relationships
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError, ServiceUnavailableError
from app.database.session import (
    bind_global_patient_session_context,
    clear_tenant_session_context,
)
from app.modules.audit.global_audit import record_global_audit_event
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.hospital.invitation_selector import (
    acquire_db_invitation_write_lock,
    acquire_identity_write_lock,
)
from app.modules.hospital.models import (
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
)
from app.modules.identity.models import Role, UserAccount, UserLocalCredential, UserRole
from app.modules.identity.schemas import (
    PRIVACY_NOTICE_POLICY_VERSION,
    AuthenticatedPrincipal,
    HospitalMembershipRecord,
)
from app.modules.patient.models import Patient, PatientConsent
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import (
    AccountStatus,
    DoctorStatus,
    HospitalStatus,
    IdentityProvider,
)


@dataclass(frozen=True, slots=True)
class UserAccountRecord:
    """Lightweight projection of UserAccount decoupled from ORM session state."""

    user_id: int
    identity_provider: str
    external_subject_id: str
    email: str | None
    display_name: str
    account_status: str


@dataclass(frozen=True, slots=True)
class ProvisionPatientResult:
    """Outcome of atomic, idempotent patient onboarding."""

    principal: AuthenticatedPrincipal
    already_registered: bool


class IdentityRepositoryProtocol(Protocol):
    """Port for resolving UserAccount, UserRole, Patient/Doctor linkage, and writing AuditEvent."""

    def get_user_by_external_identity(
        self, *, identity_provider: str, external_subject_id: str
    ) -> UserAccountRecord | None: ...

    def get_user_by_id(self, *, user_id: int) -> UserAccountRecord | None: ...

    def get_local_credential_state(self, *, user_id: int) -> tuple[bool, bool] | None: ...

    def get_active_roles_for_user(self, *, user_id: int) -> list[RoleName]: ...

    def get_patient_id_for_user(self, *, user_id: int) -> int | None: ...

    def get_doctor_id_for_user(self, *, user_id: int) -> int | None: ...

    def get_hospital_memberships_for_user(
        self,
        *,
        user_id: int,
        roles: frozenset[RoleName],
        patient_id: int | None,
        doctor_id: int | None,
    ) -> list[HospitalMembershipRecord]: ...

    def record_audit_event(
        self,
        *,
        actor_user_id: int | None,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        event_summary: str,
        correlation_id: str | None = None,
        hospital_id: int | None = None,
    ) -> None: ...

    def provision_patient_account(
        self,
        *,
        identity_provider: str,
        external_subject_id: str,
        email: str | None,
        display_name: str,
        first_name: str,
        last_name: str,
        sms_reminders_consent: bool,
        email_reminders_consent: bool,
        correlation_id: str | None = None,
    ) -> ProvisionPatientResult: ...


def _parse_correlation_uuid(correlation_id: str | None) -> uuid.UUID | None:
    if not correlation_id:
        return None
    try:
        return uuid.UUID(correlation_id)
    except ValueError:
        return None


class SqlIdentityRepository:
    """SQLAlchemy 2.x repository for UserAccount, UserRole, Role, Patient, and AuditEvent."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_user_by_external_identity(
        self, *, identity_provider: str, external_subject_id: str
    ) -> UserAccountRecord | None:
        stmt = select(UserAccount).where(
            UserAccount.identity_provider == identity_provider,
            UserAccount.external_subject_id == external_subject_id,
        )
        row = self._session.execute(stmt).scalar_one_or_none()
        if row is None:
            return None
        return UserAccountRecord(
            user_id=row.user_id,
            identity_provider=row.identity_provider,
            external_subject_id=row.external_subject_id,
            email=row.email,
            display_name=row.display_name,
            account_status=row.account_status,
        )

    def get_user_by_id(self, *, user_id: int) -> UserAccountRecord | None:
        stmt = select(UserAccount).where(UserAccount.user_id == user_id)
        row = self._session.execute(stmt).scalar_one_or_none()
        if row is None:
            return None
        return UserAccountRecord(
            user_id=row.user_id,
            identity_provider=row.identity_provider,
            external_subject_id=row.external_subject_id,
            email=row.email,
            display_name=row.display_name,
            account_status=row.account_status,
        )

    def get_local_credential_state(self, *, user_id: int) -> tuple[bool, bool] | None:
        stmt = select(
            UserLocalCredential.is_enabled,
            UserLocalCredential.must_change_password,
        ).where(UserLocalCredential.user_id == user_id)
        row = self._session.execute(stmt).one_or_none()
        if row is None:
            return None
        return bool(row[0]), bool(row[1])

    def get_active_roles_for_user(self, *, user_id: int) -> list[RoleName]:
        stmt = (
            select(Role.role_name)
            .join(UserRole, UserRole.role_id == Role.role_id)
            .where(
                UserRole.user_id == user_id,
                UserRole.is_active == True,  # noqa: E712
            )
        )
        raw_roles = self._session.execute(stmt).scalars().all()
        role_lookup = {role.value: role for role in RoleName}
        return [role_lookup[name] for name in raw_roles if name in role_lookup]

    def get_patient_id_for_user(self, *, user_id: int) -> int | None:
        stmt = select(Patient.patient_id).where(
            Patient.user_id == user_id,
            Patient.is_active == True,  # noqa: E712
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_doctor_id_for_user(self, *, user_id: int) -> int | None:
        stmt = select(Doctor.doctor_id).where(Doctor.user_id == user_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_hospital_memberships_for_user(
        self,
        *,
        user_id: int,
        roles: frozenset[RoleName],
        patient_id: int | None,
        doctor_id: int | None,
    ) -> list[HospitalMembershipRecord]:
        if RoleName.SUPER_ADMIN in roles:
            return []

        memberships: list[HospitalMembershipRecord] = []

        if RoleName.HOSPITAL_ADMIN in roles:
            admin_stmt = (
                select(
                    Hospital.hospital_id,
                    Hospital.hospital_code,
                    Hospital.hospital_name,
                    Hospital.hospital_status,
                )
                .join(HospitalMembership, HospitalMembership.hospital_id == Hospital.hospital_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.user_id == user_id,
                    HospitalMembership.is_active == true(),
                    Role.role_name == RoleName.HOSPITAL_ADMIN.value,
                    Hospital.hospital_status == HospitalStatus.ACTIVE.value,
                )
                .order_by(Hospital.hospital_id.asc())
            )
            for row in self._session.execute(admin_stmt).all():
                memberships.append(
                    HospitalMembershipRecord(
                        hospital_id=int(row.hospital_id),
                        hospital_code=str(row.hospital_code),
                        hospital_name=str(row.hospital_name),
                        hospital_status=HospitalStatus(row.hospital_status),
                        role=RoleName.HOSPITAL_ADMIN,
                        is_active=True,
                    )
                )

        if RoleName.DOCTOR in roles and doctor_id is not None:
            doctor_stmt = (
                select(
                    Hospital.hospital_id,
                    Hospital.hospital_code,
                    Hospital.hospital_name,
                    Hospital.hospital_status,
                )
                .join(HospitalMembership, HospitalMembership.hospital_id == Hospital.hospital_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .join(HospitalDoctor, HospitalDoctor.hospital_id == Hospital.hospital_id)
                .where(
                    HospitalMembership.user_id == user_id,
                    HospitalMembership.is_active == true(),
                    Role.role_name == RoleName.DOCTOR.value,
                    HospitalDoctor.doctor_id == doctor_id,
                    HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
                    Hospital.hospital_status == HospitalStatus.ACTIVE.value,
                )
                .order_by(Hospital.hospital_id.asc())
            )
            for row in self._session.execute(doctor_stmt).all():
                memberships.append(
                    HospitalMembershipRecord(
                        hospital_id=int(row.hospital_id),
                        hospital_code=str(row.hospital_code),
                        hospital_name=str(row.hospital_name),
                        hospital_status=HospitalStatus(row.hospital_status),
                        role=RoleName.DOCTOR,
                        is_active=True,
                    )
                )

        if RoleName.PATIENT in roles and patient_id is not None:
            patient_stmt = (
                select(
                    Hospital.hospital_id,
                    Hospital.hospital_code,
                    Hospital.hospital_name,
                    Hospital.hospital_status,
                )
                .join(HospitalPatient, HospitalPatient.hospital_id == Hospital.hospital_id)
                .where(
                    HospitalPatient.patient_id == patient_id,
                    HospitalPatient.is_active == true(),
                    Hospital.hospital_status == HospitalStatus.ACTIVE.value,
                )
                .order_by(Hospital.hospital_id.asc())
            )
            for row in self._session.execute(patient_stmt).all():
                memberships.append(
                    HospitalMembershipRecord(
                        hospital_id=int(row.hospital_id),
                        hospital_code=str(row.hospital_code),
                        hospital_name=str(row.hospital_name),
                        hospital_status=HospitalStatus(row.hospital_status),
                        role=RoleName.PATIENT,
                        is_active=True,
                    )
                )

        return memberships

    def record_audit_event(
        self,
        *,
        actor_user_id: int | None,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        event_summary: str,
        correlation_id: str | None = None,
        hospital_id: int | None = None,
    ) -> None:
        if hospital_id is None:
            record_global_audit_event(
                self._session,
                actor_user_id=actor_user_id,
                event_type=event_type,
                entity_name=entity_name,
                entity_id=entity_id,
                event_summary=event_summary,
                correlation_id=correlation_id,
            )
            self._session.commit()
            return

        event = AuditEvent(
            hospital_id=hospital_id,
            actor_user_id=actor_user_id,
            event_type=event_type[:60],
            entity_name=entity_name[:128],
            entity_id=entity_id[:80] if entity_id else None,
            event_summary=event_summary[:500],
            correlation_id=_parse_correlation_uuid(correlation_id),
        )
        self._session.add(event)
        self._session.commit()

    def _load_existing_patient_principal(
        self, *, account: UserAccountRecord
    ) -> AuthenticatedPrincipal:
        if account.account_status != AccountStatus.ACTIVE.value:
            raise AuthorizationError("User account is not active.")
        roles = frozenset(self.get_active_roles_for_user(user_id=account.user_id))
        patient_id = self.get_patient_id_for_user(user_id=account.user_id)
        return AuthenticatedPrincipal(
            user_id=account.user_id,
            subject_id=account.external_subject_id,
            identity_provider=IdentityProvider(account.identity_provider),
            email=account.email,
            display_name=account.display_name,
            account_status=AccountStatus(account.account_status),
            roles=roles,
            mfa_verified=False,
            patient_id=patient_id,
            doctor_id=None,
        )

    def provision_patient_account(
        self,
        *,
        identity_provider: str,
        external_subject_id: str,
        email: str | None,
        display_name: str,
        first_name: str,
        last_name: str,
        sms_reminders_consent: bool,
        email_reminders_consent: bool,
        correlation_id: str | None = None,
    ) -> ProvisionPatientResult:
        bind = self._session.get_bind()
        if bind is not None and bind.dialect.name in ("mssql", "sqlite"):
            if email and email.strip():
                acquire_identity_write_lock(
                    self._session,
                    identity_provider=identity_provider,
                    email=email,
                )
            else:
                acquire_db_invitation_write_lock(
                    self._session,
                    f"identity:{identity_provider.strip().lower()}:sub:{external_subject_id}",
                )

        existing = self.get_user_by_external_identity(
            identity_provider=identity_provider,
            external_subject_id=external_subject_id,
        )
        if existing is not None:
            return ProvisionPatientResult(
                principal=self._load_existing_patient_principal(account=existing),
                already_registered=True,
            )

        patient_role = self._session.execute(
            select(Role).where(Role.role_name == RoleName.PATIENT.value)
        ).scalar_one_or_none()
        if patient_role is None:
            raise ServiceUnavailableError("Canonical Patient role is not seeded in the database.")

        try:
            user = UserAccount(
                identity_provider=identity_provider,
                external_subject_id=external_subject_id,
                email=email[:254] if email else None,
                display_name=display_name[:150],
                account_status=AccountStatus.ACTIVE.value,
            )
            self._session.add(user)
            self._session.flush()

            user_role = UserRole(
                user_id=user.user_id,
                role_id=patient_role.role_id,
                is_active=True,
            )
            self._session.add(user_role)

            patient = Patient(
                user_id=user.user_id,
                first_name=first_name[:100],
                last_name=last_name[:100],
                is_active=True,
            )
            self._session.add(patient)
            self._session.flush()

            rls_enabled = get_settings().db_rls_enabled
            if rls_enabled:
                registration_principal = AuthenticatedPrincipal(
                    user_id=user.user_id,
                    subject_id=external_subject_id,
                    identity_provider=IdentityProvider(identity_provider),
                    email=user.email,
                    display_name=user.display_name,
                    account_status=AccountStatus.ACTIVE,
                    roles=frozenset({RoleName.PATIENT}),
                    mfa_verified=False,
                    patient_id=patient.patient_id,
                    doctor_id=None,
                )
                bind_global_patient_session_context(self._session, registration_principal)

            self._session.add(
                PatientConsent(
                    patient_id=patient.patient_id,
                    consent_type="PrivacyNotice",
                    policy_version=PRIVACY_NOTICE_POLICY_VERSION,
                    is_granted=True,
                )
            )
            if sms_reminders_consent:
                self._session.add(
                    PatientConsent(
                        patient_id=patient.patient_id,
                        consent_type="SmsReminders",
                        policy_version=PRIVACY_NOTICE_POLICY_VERSION,
                        is_granted=True,
                    )
                )
            if email_reminders_consent:
                self._session.add(
                    PatientConsent(
                        patient_id=patient.patient_id,
                        consent_type="EmailReminders",
                        policy_version=PRIVACY_NOTICE_POLICY_VERSION,
                        is_granted=True,
                    )
                )

            if rls_enabled:
                # Flush PatientConsent while patient self-context is active, then clear
                # before PatientRegistered global audit (which disallows patient-self mode).
                self._session.flush()
                clear_tenant_session_context(self._session)

            record_global_audit_event(
                self._session,
                actor_user_id=user.user_id,
                event_type="PatientRegistered",
                entity_name="Patient",
                entity_id=str(patient.patient_id),
                event_summary=(
                    f"Provisioned Patient account via {identity_provider} "
                    f"(PrivacyNotice v{PRIVACY_NOTICE_POLICY_VERSION})."
                ),
                correlation_id=_parse_correlation_uuid(correlation_id),
            )
            self._session.flush()
        except IntegrityError:
            self._session.rollback()
            concurrent_existing = self.get_user_by_external_identity(
                identity_provider=identity_provider,
                external_subject_id=external_subject_id,
            )
            if concurrent_existing is not None:
                return ProvisionPatientResult(
                    principal=self._load_existing_patient_principal(account=concurrent_existing),
                    already_registered=True,
                )
            raise

        principal = AuthenticatedPrincipal(
            user_id=user.user_id,
            subject_id=user.external_subject_id,
            identity_provider=IdentityProvider(user.identity_provider),
            email=user.email,
            display_name=user.display_name,
            account_status=AccountStatus.ACTIVE,
            roles=frozenset({RoleName.PATIENT}),
            mfa_verified=False,
            patient_id=patient.patient_id,
            doctor_id=None,
        )
        return ProvisionPatientResult(principal=principal, already_registered=False)
