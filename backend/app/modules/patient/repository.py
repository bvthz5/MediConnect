"""Repository interface and SQLAlchemy 2.x implementation for Patient Profile & Consent."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import NotFoundError
from app.modules.audit.global_audit import record_global_audit_event
from app.modules.audit.models import PatientRecordAccessLog
from app.modules.patient.models import Patient, PatientConsent
from app.shared.utilities.datetime_utils import utc_now


@dataclass(frozen=True, slots=True)
class PatientProfileRecord:
    """Projection of Patient row excluding restricted NationalID."""

    patient_id: int
    user_id: int
    first_name: str
    last_name: str
    date_of_birth: date | None
    phone: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    gender: str | None = None
    preferred_language: str | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_relationship: str | None = None
    emergency_contact_phone: str | None = None
    blood_group: str | None = None
    known_allergies_note: str | None = None
    chronic_conditions_note: str | None = None
    current_medications_note: str | None = None
    onboarding_completed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PatientConsentRecord:
    """Projection of an immutable PatientConsent row."""

    consent_id: int
    patient_id: int
    consent_type: str
    policy_version: str
    is_granted: bool
    recorded_at: datetime


class PatientRepositoryProtocol(Protocol):
    """Port for Patient profile & append-only consent persistence with mandatory audit logs."""

    def get_profile_and_log_view(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
    ) -> PatientProfileRecord: ...

    def update_profile_and_log(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
        correlation_id: str | None,
        fields_to_update: dict[str, object],
    ) -> PatientProfileRecord: ...

    def get_consents_and_log_view(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
    ) -> list[PatientConsentRecord]: ...

    def append_consents_and_log(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
        correlation_id: str | None,
        policy_version: str,
        consent_updates: list[tuple[str, bool]],
    ) -> list[PatientConsentRecord]: ...


def _parse_correlation_uuid(correlation_id: str | None) -> uuid.UUID | None:
    if not correlation_id:
        return None
    try:
        return uuid.UUID(correlation_id)
    except ValueError:
        return None


def _to_profile_record(row: Patient) -> PatientProfileRecord:
    return PatientProfileRecord(
        patient_id=row.patient_id,
        user_id=row.user_id,
        first_name=row.first_name,
        last_name=row.last_name,
        date_of_birth=row.date_of_birth,
        phone=row.phone,
        is_active=bool(row.is_active),
        created_at=row.created_at,
        updated_at=row.updated_at,
        gender=row.gender,
        preferred_language=row.preferred_language,
        address_line1=row.address_line1,
        address_line2=row.address_line2,
        city=row.city,
        district=row.district,
        state=row.state,
        postal_code=row.postal_code,
        country=row.country,
        emergency_contact_name=row.emergency_contact_name,
        emergency_contact_relationship=row.emergency_contact_relationship,
        emergency_contact_phone=row.emergency_contact_phone,
        blood_group=row.blood_group,
        known_allergies_note=row.known_allergies_note,
        chronic_conditions_note=row.chronic_conditions_note,
        current_medications_note=row.current_medications_note,
        onboarding_completed_at=row.onboarding_completed_at,
    )


def _to_consent_record(row: PatientConsent) -> PatientConsentRecord:
    return PatientConsentRecord(
        consent_id=row.consent_id,
        patient_id=row.patient_id,
        consent_type=row.consent_type,
        policy_version=row.policy_version,
        is_granted=bool(row.is_granted),
        recorded_at=row.recorded_at,
    )


class SqlPatientRepository:
    """SQLAlchemy 2.x repository enforcing atomic profile/consent writes and audit logs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_active_patient(self, *, patient_id: int) -> Patient:
        row = self._session.execute(
            select(Patient).where(
                Patient.patient_id == patient_id,
                Patient.is_active == True,  # noqa: E712
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Active patient profile was not found.")
        return row

    def get_profile_and_log_view(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
    ) -> PatientProfileRecord:
        patient = self._get_active_patient(patient_id=patient_id)
        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient.patient_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role[:40],
                resource_type="PatientProfile",
                resource_id=str(patient.patient_id),
                access_action="View",
                source_ip_address=source_ip[:45] or "unknown",
            )
        )
        self._session.flush()
        return _to_profile_record(patient)

    def update_profile_and_log(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
        correlation_id: str | None,
        fields_to_update: dict[str, object],
    ) -> PatientProfileRecord:
        patient = self._get_active_patient(patient_id=patient_id)
        for field_name, value in fields_to_update.items():
            setattr(patient, field_name, value)
        patient.updated_at = utc_now()

        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient.patient_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role[:40],
                resource_type="PatientProfile",
                resource_id=str(patient.patient_id),
                access_action="Update",
                source_ip_address=source_ip[:45] or "unknown",
            )
        )
        updated_field_names = ", ".join(sorted(fields_to_update.keys()))
        record_global_audit_event(
            self._session,
            actor_user_id=actor_user_id,
            event_type="PatientProfileUpdated",
            entity_name="Patient",
            entity_id=str(patient.patient_id),
            event_summary=f"Patient updated profile fields: {updated_field_names}.",
            correlation_id=_parse_correlation_uuid(correlation_id),
        )
        self._session.flush()
        self._session.refresh(patient)
        return _to_profile_record(patient)

    def get_consents_and_log_view(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
    ) -> list[PatientConsentRecord]:
        patient = self._get_active_patient(patient_id=patient_id)
        rows = (
            self._session.execute(
                select(PatientConsent)
                .where(
                    PatientConsent.patient_id == patient.patient_id,
                    PatientConsent.hospital_id.is_(None),
                )
                .order_by(PatientConsent.consent_id.desc())
            )
            .scalars()
            .all()
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient.patient_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role[:40],
                resource_type="PatientConsent",
                resource_id=str(patient.patient_id),
                access_action="View",
                source_ip_address=source_ip[:45] or "unknown",
            )
        )
        self._session.flush()
        return [_to_consent_record(r) for r in rows]

    def append_consents_and_log(
        self,
        *,
        patient_id: int,
        actor_user_id: int,
        actor_role: str,
        source_ip: str,
        correlation_id: str | None,
        policy_version: str,
        consent_updates: list[tuple[str, bool]],
    ) -> list[PatientConsentRecord]:
        patient = self._get_active_patient(patient_id=patient_id)
        for consent_type, is_granted in consent_updates:
            self._session.add(
                PatientConsent(
                    patient_id=patient.patient_id,
                    consent_type=consent_type,
                    policy_version=policy_version[:30],
                    is_granted=is_granted,
                )
            )

        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient.patient_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role[:40],
                resource_type="PatientConsent",
                resource_id=str(patient.patient_id),
                access_action="Update",
                source_ip_address=source_ip[:45] or "unknown",
            )
        )
        summary_items = ", ".join(f"{ctype}={granted}" for ctype, granted in consent_updates)
        record_global_audit_event(
            self._session,
            actor_user_id=actor_user_id,
            event_type="PatientConsentUpdated",
            entity_name="PatientConsent",
            entity_id=str(patient.patient_id),
            event_summary=(f"Appended consent decision(s) ({summary_items}) v{policy_version}."),
            correlation_id=_parse_correlation_uuid(correlation_id),
        )
        self._session.flush()

        rows = (
            self._session.execute(
                select(PatientConsent)
                .where(
                    PatientConsent.patient_id == patient.patient_id,
                    PatientConsent.hospital_id.is_(None),
                )
                .order_by(PatientConsent.consent_id.desc())
            )
            .scalars()
            .all()
        )
        return [_to_consent_record(r) for r in rows]
